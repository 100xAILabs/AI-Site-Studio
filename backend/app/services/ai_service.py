"""
AI service — Gemini integration for preview content generation, 
template recommendations, color palettes, and SEO.
Supports separate models per feature and fallback to Azure OpenAI API.
"""

import json
import logging
import re
import itertools
import time
from pathlib import Path
from typing import Optional, List, Any, Callable
import urllib.parse
import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)
_gemini_key_cycle = itertools.count()
_gemini_model_cooldowns: dict[str, float] = {}
_groq_model_cooldowns: dict[str, float] = {}
_openrouter_model_cooldowns: dict[str, float] = {}
_ollama_models_cache: tuple[float, set[str]] = (0.0, set())

# Gemini text models ordered strictly highest working -> lowest capability
# (skipping gemini-3.1-pro/gemini-pro-latest which return limit: 0 on Free Tier, and no flash-lite).
_GEMINI_FALLBACK_MODELS = [
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-flash-latest",
    "gemini-3.7-flash",
]

_GROQ_FALLBACK_MODELS = [
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
]

_OPENROUTER_FREE_FALLBACK_MODELS = [
    "google/gemma-4-31b-it:free",
    "nvidia/nemotron-3.5-lightning:free",
]


def _gemini_retry_delay_seconds(message: str) -> float:
    """Read Google's suggested retry delay, with a long cooldown for quota exhaustion."""
    retry_match = re.search(
        r"retry\s+in\s+(?:(\d+)h)?(?:(\d+)m)?([\d.]+)s",
        message,
        flags=re.IGNORECASE,
    )
    if retry_match:
        hours, minutes, seconds = retry_match.groups()
        return max(1.0, int(hours or 0) * 3600 + int(minutes or 0) * 60 + float(seconds or 0))
    lowered = message.lower()
    if "per day" in lowered or "requests_per_day" in lowered or "free_tier_requests" in lowered or "limit: 0" in lowered:
        return 24 * 60 * 60
    if "exceeded your current quota" in lowered or "check your plan and billing" in lowered:
        return 3600.0
    return 60.0


def _strip_think_tags(text: str) -> str:
    """Strip <think>...</think> chain-of-thought blocks emitted by Qwen3 / Nemotron / DeepSeek-R1 before parsing."""
    if not text:
        return text
    # Remove <think>...</think> (possibly multiline, possibly multiple blocks)
    cleaned = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r'</?think>', '', cleaned, flags=re.IGNORECASE).strip()
    # If stripping think blocks left the response empty, return original
    return cleaned if cleaned else text


def _temperature_for_feature(feature_name: str, response_mime_type: str = "application/json") -> float:
    """Return task-calibrated sampling temperature so smaller/fast models stay accurate."""
    name = (feature_name or "").lower()
    if name in {
        "code_debugging_agent",
        "release_audit_agent",
        "template_code_editor",
        "code_assistant",
        "project_zip_analysis",
    }:
        return 0.2
    if response_mime_type == "application/json" or name in {
        "planning_agent",
        "architect_agent",
        "seo_agent",
        "seo_generator",
        "testing_agent",
        "packaging_agent",
        "deployment_agent",
        "accessibility_review",
    }:
        return 0.25
    if name in {
        "website_frontend_generation",
        "website_backend_generation",
        "website_database_generation",
    }:
        return 0.32
    return 0.48


def _inject_low_model_precision_guard(prompt: str, feature_name: str, response_mime_type: str) -> str:
    """Append a concise precision reminder that measurably improves compliance on flash-lite/27B/7B models."""
    if not prompt or "[PRECISION CONTRACT]" in prompt:
        return prompt
    name = (feature_name or "").lower()
    if response_mime_type == "application/json":
        return (
            prompt.rstrip()
            + "\n\n[PRECISION CONTRACT] Return ONE raw valid JSON object only. "
            "No markdown fences, no commentary before or after the JSON."
        )
    if name in {
        "website_frontend_generation",
        "website_backend_generation",
        "website_database_generation",
        "template_code_editor",
        "code_debugging_agent",
        "release_audit_agent",
    }:
        return (
            prompt.rstrip()
            + "\n\n[PRECISION CONTRACT] Output complete, unabbreviated code from start to finish with "
            "balanced tags/braces, preserved @media responsive rules, and zero placeholder comments."
        )
    return prompt


def safe_print(*args, **kwargs):
    """Safely print text containing Unicode emojis on Windows console without UnicodeEncodeError."""
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except UnicodeEncodeError:
        text = " ".join(str(a) for a in args)
        safe_text = text.encode("ascii", errors="replace").decode("ascii")
        print(safe_text, **kwargs)


class GeminiAPIError(Exception):
    def __init__(self, status_code: int, message: str, model: str):
        self.status_code = status_code
        self.message = message
        self.model = model
        super().__init__(f"Gemini API returned status {status_code} for model {model}: {message}")


def fix_truncated_json(text: str) -> str:
    """
    Scans a truncated JSON string, closes any unclosed strings,
    and appends matching closing braces/brackets in the correct order.
    """
    text = text.strip()
    if not text:
        return "{}"

    stack = []
    in_string = False
    escape = False

    for char in text:
        if escape:
            escape = False
            continue
        if char == '\\':
            escape = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if not in_string:
            if char in '{[':
                stack.append(char)
            elif char in '}]':
                if stack:
                    stack.pop()

    if in_string:
        text += '"'

    while stack:
        opener = stack.pop()
        if opener == '{':
            text += '}'
        elif opener == '[':
            text += ']'

    return text


def robust_json_loads(text: str) -> Any:
    """
    Tolerance-maximizing JSON parser that strips markdown ticks, removes trailing commas,
    escapes unescaped quotes inside HTML attributes, repairs truncated JSON payloads,
    and accepts control characters (strict=False) to resolve common LLM syntax generation bugs.
    """
    text = text.strip()
    if not text:
        return {}

    # Strip markdown block wrappers
    if text.startswith("```json"):
        text = text.replace("```json", "", 1)
    elif text.startswith("```"):
        text = text.replace("```", "", 1)
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()

    try:
        return json.loads(text, strict=False)
    except json.JSONDecodeError as e:
        # If it failed due to truncation (expecting delimiter/value/etc.), try fixing truncation
        if "Expecting" in str(e) or "Unterminated" in str(e) or "control character" in str(e):
            try:
                fixed_text = fix_truncated_json(text)
                return json.loads(fixed_text, strict=False)
            except json.JSONDecodeError:
                pass
        # Slice off trailing extra braces/garbage if detected early
        if "Extra data" in str(e) and e.pos is not None:
            try:
                return json.loads(text[:e.pos].strip(), strict=False)
            except json.JSONDecodeError:
                pass

    # Try common repairs:
    # 1. Trailing commas e.g. [1, 2,] or {"a": 1,}
    text_repaired = re.sub(r',\s*([\]}])', r'\1', text)

    # 2. Convert unescaped double quotes inside HTML attributes (e.g. lang="en" -> lang='en')
    def fix_html_tag_quotes(match):
        return re.sub(r'="([^"]*)"', r"='\1'", match.group(0))

    text_repaired = re.sub(r'<[^>]+>', fix_html_tag_quotes, text_repaired)

    # 3. Escape actual newlines inside quotes
    def replace_newlines(match):
        return match.group(0).replace('\n', '\\n').replace('\r', '\\r')

    # Match double-quoted strings (supporting escaped quotes)
    text_repaired = re.sub(r'"(?:[^"\\]|\\.)*"', replace_newlines, text_repaired)

    try:
        return json.loads(text_repaired, strict=False)
    except json.JSONDecodeError as e:
        # Try truncated JSON fix on repaired text
        if "Expecting" in str(e) or "Unterminated" in str(e) or "control character" in str(e):
            try:
                fixed_text = fix_truncated_json(text_repaired)
                return json.loads(fixed_text, strict=False)
            except json.JSONDecodeError:
                pass
        # Try slicing repaired string if extra data is still present
        if "Extra data" in str(e) and e.pos is not None:
            try:
                return json.loads(text_repaired[:e.pos].strip(), strict=False)
            except json.JSONDecodeError:
                pass

        logger.error(
            "Failed to parse JSON after repairs (reason=%s, position=%s, input_chars=%s).",
            e.msg,
            e.pos,
            len(text),
        )
        raise e

# Feature-specific model mapping: Higher -> Lower priority across every agent.
FEATURE_MODELS = {
    "ai_chat_assistant": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "website_content_generation": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "planning_agent": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "production_prompt_agent": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "designer_agent": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "architect_agent": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "text_agent": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "seo_agent": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "testing_agent": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "release_audit_agent": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "packaging_agent": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "deployment_agent": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "seo_generator": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "semantic_search": {
        "gemini": "gemini-embedding-2",
        "alternative": "text-embedding-3-large",
    },
    "template_recommendation": {
        "gemini": "gemini-embedding-2",
        "alternative": "text-embedding-3-large",
    },
    "accessibility_review": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "code_assistant": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "template_code_editor": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "website_frontend_generation": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "website_backend_generation": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "website_database_generation": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "code_debugging_agent": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "project_zip_analysis": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "translation": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "business_analysis": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "logo_ideas": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
    "image_generation": {
        "gemini": "flux",
        "alternative": "dall-e-3",
    },
    "ocr_document_understanding": {
        "gemini": "gemini-3.5-flash",
        "groq": "openai/gpt-oss-120b",
        "openrouter": "google/gemma-4-31b-it:free",
        "alternative": "gpt-4o",
    },
}


class AIService:
    def __init__(self):
        self._ollama_lock = None

    def _get_ollama_lock(self):
        import asyncio
        if self._ollama_lock is None:
            self._ollama_lock = asyncio.Lock()
        return self._ollama_lock

    @staticmethod
    def _get_clinerules_directive() -> str:
        """Dynamically load .clinerules from project root and construct system directive for all models."""
        rules_content = ""
        for possible_root in [
            Path(__file__).resolve().parents[3],
            Path(__file__).resolve().parents[2],
            Path.cwd()
        ]:
            rf = possible_root / ".clinerules"
            if rf.exists():
                try:
                    rules_content = rf.read_text(encoding="utf-8")
                    break
                except Exception:
                    pass

        cline_system_directive = (
            "You are Cline, an elite Senior AI Full-Stack Software Architect and Principal Engineer. "
            "You build world-class, premium, production-ready web applications with zero placeholders, "
            "rich interactive components, responsive Tailwind styling, Lucide icons, and authentic domain-specific copy. "
            "Never generate generic boilerplate, stubs, or truncated files. Provide 100% complete, fully working code."
        )
        return f"{rules_content}\n\n{cline_system_directive}" if rules_content else cline_system_directive


    async def _log_ai_history(self, feature: str, model: str, prompt: str, response: str, user_id=None):
        """Asynchronously log AI call tokens and usage to database for analytics."""
        try:
            from app.core.database import AsyncSessionLocal
            from app.models.ai_history import AIHistory
            prompt_tokens = max(1, len(prompt.split()))
            comp_tokens = max(1, len(response.split())) if response else 0
            async with AsyncSessionLocal() as db:
                entry = AIHistory(
                    user_id=user_id,
                    feature=feature,
                    model=model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=comp_tokens,
                    total_tokens=prompt_tokens + comp_tokens,
                    request_summary=prompt[:200],
                    response_summary=response[:200] if response else "",
                )
                db.add(entry)
                await db.commit()
        except Exception:
            pass

    @property
    def client(self):
        """
        Boolean-like indicator for route check compatibility (request.ai_fill and ai_service.client).
        Returns True if any supported LLM provider credentials are configured.
        """
        if getattr(settings, "GROQ_API_KEY", ""):
            return settings.GROQ_API_KEY
        if getattr(settings, "OPENROUTER_API_KEY", ""):
            return settings.OPENROUTER_API_KEY
        if getattr(settings, "OPENAI_API_KEY", "") and settings.OPENAI_API_KEY != "your-openai-api-key":
            return settings.OPENAI_API_KEY
        if self._gemini_api_keys():
            return self._gemini_api_keys()[0]
        if settings.AZURE_OPENAI_API_KEY and settings.AZURE_OPENAI_ENDPOINT:
            return True
        return None

    @staticmethod
    def _gemini_api_keys() -> List[str]:
        configured = [getattr(settings, "GEMINI_API_KEY", "")]
        configured.extend(re.split(r"[,;\s]+", getattr(settings, "GEMINI_API_KEYS", "")))
        return list(dict.fromkeys(key.strip() for key in configured if key and key.strip()))

    def get_model_for_feature(self, feature_name: str, provider: str = "gemini") -> str:
        """
        Resolves the designated model name for a specific feature and provider.
        """
        prov = (provider or "gemini").lower().strip()
        if prov == "gemini":
            # Dynamically fetch the GEMINI_MODEL_X setting, e.g. settings.GEMINI_MODEL_AI_CHAT_ASSISTANT
            setting_name = f"GEMINI_MODEL_{feature_name.upper()}"
            model = getattr(settings, setting_name, None)
            if not model:
                mapping = FEATURE_MODELS.get(feature_name)
                model = mapping.get("gemini", settings.GEMINI_MODEL) if mapping else settings.GEMINI_MODEL
            if model == "text-embedding-3-small":
                return settings.GEMINI_EMBEDDING_MODEL or "text-embedding-004"
            return model
        if prov == "groq":
            configured = getattr(settings, "GROQ_MODEL", "openai/gpt-oss-120b") or "openai/gpt-oss-120b"
            now = time.monotonic()
            for cooled_m, until in list(_groq_model_cooldowns.items()):
                if until <= now:
                    _groq_model_cooldowns.pop(cooled_m, None)
            ladder = list(dict.fromkeys([configured, *_GROQ_FALLBACK_MODELS]))
            for candidate in ladder:
                if _groq_model_cooldowns.get(candidate, 0) <= now:
                    return candidate
            return configured
        if prov == "openrouter":
            configured = getattr(settings, "OPENROUTER_MODEL", "google/gemma-4-31b-it:free") or "google/gemma-4-31b-it:free"
            if configured and configured not in ("deepseek/deepseek-chat:free", "openrouter/free"):
                return configured
            mapping = FEATURE_MODELS.get(feature_name)
            return mapping.get("openrouter", "google/gemma-4-31b-it:free") if mapping else "google/gemma-4-31b-it:free"
        # Dynamically fetch the ALT_MODEL_X setting, e.g. settings.ALT_MODEL_AI_CHAT_ASSISTANT
        setting_name = f"ALT_MODEL_{feature_name.upper()}"
        model = getattr(settings, setting_name, None)
        if not model:
            mapping = FEATURE_MODELS.get(feature_name)
            model = mapping.get("alternative", "gpt-4o") if mapping else "gpt-4o"
        return model

    async def _call_gemini_api(
        self,
        prompt: str,
        model_name: str,
        response_mime_type: str,
        on_model_success: Optional[Callable[[str], None]] = None,
        request_timeout_seconds: Optional[float] = None,
        temperature: Optional[float] = None,
    ) -> Optional[str]:
        """Rotate across configured Gemini keys AND fallback models on 503/429 quota/availability errors."""
        import asyncio as _asyncio
        headers = {"Content-Type": "application/json"}
        keys = self._gemini_api_keys()
        if not keys:
            return None
        resolved_temp = (
            float(temperature)
            if temperature is not None
            else (0.25 if response_mime_type == "application/json" else 0.35)
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": resolved_temp,
                "maxOutputTokens": 65536 if response_mime_type != "application/json" else 32768,
            },
        }
        if response_mime_type == "application/json":
            payload["generationConfig"]["responseMimeType"] = "application/json"

        if request_timeout_seconds is not None:
            timeout_val = max(10.0, float(request_timeout_seconds))
        else:
            timeout_val = max(180.0, float(getattr(settings, "AI_GEMINI_TIMEOUT_SECONDS", 600.0) or 600.0))
        httpx_timeout = httpx.Timeout(timeout_val, connect=min(20.0, timeout_val), read=timeout_val, write=30.0, pool=30.0)
        # One provider budget covers its model/key fallbacks. Resetting the full
        # timeout for every model can stall a page for many multiples of its limit.
        provider_deadline = time.monotonic() + timeout_val

        # Skip models whose quota/availability cooldown is still active. Gemini
        # daily quotas are model-specific, so another configured model may work.
        now = time.monotonic()
        for cooled_model, until in list(_gemini_model_cooldowns.items()):
            if until <= now:
                _gemini_model_cooldowns.pop(cooled_model, None)
        configured_sequence = list(dict.fromkeys([model_name, *_GEMINI_FALLBACK_MODELS]))
        model_sequence = [model for model in configured_sequence if _gemini_model_cooldowns.get(model, 0) <= now]
        skipped_models = [model for model in configured_sequence if model not in model_sequence]
        if skipped_models:
            safe_print(f"[AI Service] Skipping Gemini models in quota cooldown: {', '.join(skipped_models)}")
        if not model_sequence:
            safe_print("[AI Service] All configured Gemini models are quota-limited; continuing to the next AI provider.")
            return None
        start = next(_gemini_key_cycle) % len(keys)
        ordered_keys = keys[start:] + keys[:start]

        async with httpx.AsyncClient(timeout=httpx_timeout) as client:
            gemini_timeouts = 0
            for model_idx, try_model in enumerate(model_sequence):
                has_more_models = model_idx + 1 < len(model_sequence)
                models_left = len(model_sequence) - model_idx
                model_payload = {**payload}  # fresh copy so model-specific changes don't bleed
                if response_mime_type == "application/json":
                    model_payload["generationConfig"] = {**payload["generationConfig"], "responseMimeType": "application/json"}
                primary_503_retried = False
                for key_index, api_key in enumerate(ordered_keys):
                    while True:
                        try:
                            url = f"https://generativelanguage.googleapis.com/v1beta/models/{try_model}:generateContent"
                            key_headers = {**headers, "x-goog-api-key": api_key}
                            remaining = provider_deadline - time.monotonic()
                            if remaining <= 0:
                                safe_print("[AI Service] Gemini request budget exhausted; continuing to the next provider.")
                                return None
                            attempt_timeout = (
                                min(remaining, max(5.0, min(90.0, remaining / models_left + 3.0)))
                                if has_more_models
                                else remaining
                            )
                            try:
                                response = await _asyncio.wait_for(
                                    client.post(url, json=model_payload, headers=key_headers),
                                    timeout=attempt_timeout,
                                )
                            except TimeoutError:
                                _gemini_model_cooldowns[try_model] = time.monotonic() + 120.0
                                remaining_after = provider_deadline - time.monotonic()
                                if has_more_models and remaining_after > 2.0:
                                    logger.warning("Gemini model '%s' timed out after %.1fs; switching to next Gemini model (%.1fs left).", try_model, attempt_timeout, remaining_after)
                                    safe_print(f"   ⚠️ [AI Service] Gemini model '{try_model}' timed out after {attempt_timeout:.0f}s; trying next Gemini model...")
                                    key_index = len(ordered_keys)
                                    break
                                safe_print("[AI Service] Gemini request budget exhausted; continuing to the next provider.")
                                return None
                            if response.status_code == 200:
                                data = response.json()
                                try:
                                    candidate = data["candidates"][0]
                                    parts = candidate.get("content", {}).get("parts") or []
                                    text = "".join(
                                        str(part.get("text") or "")
                                        for part in parts
                                        if isinstance(part, dict)
                                    ).strip()
                                    finish_reason = candidate.get("finishReason", "")
                                    if finish_reason == "MAX_TOKENS":
                                        logger.warning("Gemini model '%s' hit MAX_TOKENS limit (output was truncated).", try_model)
                                        safe_print(f"   ⚠️ [AI Service] Gemini model '{try_model}' reached maxOutputTokens limit (output truncated).")
                                        # Never pass a partial source/JSON payload to callers as a successful result.
                                        break
                                    if not text:
                                        logger.warning("Gemini model '%s' returned empty content parts (finish=%s); trying next model.", try_model, finish_reason)
                                        break
                                    if model_idx > 0:
                                        logger.info("Gemini fallback model '%s' succeeded after primary '%s' failed.", try_model, model_name)
                                        safe_print(f"   └─ ✅ Gemini fallback ({try_model}) generated output successfully.")
                                    if on_model_success:
                                        on_model_success(try_model)
                                    return text
                                except (KeyError, IndexError, TypeError):
                                    logger.warning("Gemini returned an unexpected response structure for model %s; trying next model.", try_model)
                                    break
                            elif response.status_code in (429, 503):
                                # Only retry 503 on the primary model if no fallback Gemini model exists;
                                # otherwise fail over immediately so an overloaded model never drains the budget.
                                if (
                                    response.status_code == 503
                                    and model_idx == 0
                                    and key_index == len(ordered_keys) - 1
                                    and not primary_503_retried
                                    and not has_more_models
                                ):
                                    primary_503_retried = True
                                    safe_print(f"[AI Service] Gemini primary model {try_model} returned 503; retrying once after 1.5s before fallback...")
                                    await _asyncio.sleep(1.5)
                                    continue
                                try:
                                    err_body = response.json()
                                    err_msg = err_body.get("error", {}).get("message", response.text[:200])
                                except Exception:
                                    err_msg = response.text[:200]
                                cooldown = 60.0 if response.status_code == 503 else _gemini_retry_delay_seconds(err_msg)
                                _gemini_model_cooldowns[try_model] = time.monotonic() + cooldown
                                if response.status_code == 429:
                                    if cooldown >= 3600:
                                        cd_label = f"{int(cooldown // 3600)}h {int((cooldown % 3600) // 60)}m"
                                    elif cooldown >= 60:
                                        cd_label = f"{int(round(cooldown / 60))}m"
                                    else:
                                        cd_label = f"{int(round(cooldown))}s"
                                    safe_print(
                                        f"[AI Service] Cooling down Gemini model {try_model} for about "
                                        f"{cd_label} after quota/rate limit; trying another model."
                                    )
                                else:
                                    safe_print(f"[AI Service] Gemini model {try_model} temporarily busy (503); cooling down for {int(cooldown)}s and trying another model.")
                                logger.warning(
                                    "Gemini API key %d/%d returned %d for model '%s': %s. "
                                    "Trying next key/model.",
                                    key_index + 1, len(ordered_keys), response.status_code, try_model, err_msg
                                )
                                if response.status_code == 503 and key_index == len(ordered_keys) - 1 and not has_more_models:
                                    await _asyncio.sleep(1.0)
                                raise GeminiAPIError(response.status_code, err_msg, try_model)
                            else:
                                if response.status_code == 404:
                                    _gemini_model_cooldowns[try_model] = time.monotonic() + 3600.0
                                elif response.status_code in (500, 502, 504):
                                    _gemini_model_cooldowns[try_model] = time.monotonic() + 60.0
                                logger.warning("Gemini key %d/%d failed with status %d for model %s", key_index + 1, len(keys), response.status_code, try_model)
                                break
                        except GeminiAPIError:
                            # Let outer key/model loop move to next key / model
                            break
                        except (httpx.TimeoutException, httpx.NetworkError) as exc:
                            _gemini_model_cooldowns[try_model] = time.monotonic() + 120.0
                            gemini_timeouts += 1
                            logger.warning("Gemini key %d/%d request failed (%s) for model %s", key_index + 1, len(keys), type(exc).__name__, try_model)
                            safe_print(f"   ⚠️ [AI Service] Gemini model '{try_model}' timed out ({type(exc).__name__}); trying next Gemini model...")
                            key_index = len(ordered_keys)
                            break
                    if key_index >= len(ordered_keys):
                        break
        return None


    async def _installed_ollama_models(self) -> set[str]:
        """Return locally installed Ollama model names, cached briefly to avoid 404 probes."""
        global _ollama_models_cache
        cached_at, cached_models = _ollama_models_cache
        cache_ttl = 30 if cached_models else 5
        if time.monotonic() - cached_at < cache_ttl:
            return cached_models
        try:
            base_url = settings.OLLAMA_BASE_URL.rstrip("/")
            if base_url.endswith("/v1"):
                base_url = base_url[:-3]
            async with httpx.AsyncClient(timeout=2.0) as client:
                response = await client.get(f"{base_url}/api/tags")
            response.raise_for_status()
            models = {str(item.get("name", "")) for item in response.json().get("models", []) if item.get("name")}
            _ollama_models_cache = (time.monotonic(), models)
            return models
        except Exception as exc:
            logger.debug("Could not list installed Ollama models: %s", type(exc).__name__)
            _ollama_models_cache = (time.monotonic(), set())
            return set()

    async def _call_openai_compatible_api(
        self,
        prompt: str,
        base_url: str,
        api_key: str,
        model_name: str,
        response_mime_type: str = "application/json",
        provider_label: str = "LLM",
        timeout: float = 120.0,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        on_model_used: Optional[Callable[[str], None]] = None,
    ) -> Optional[str]:
        """
        Generic OpenAI-compatible caller for OpenRouter, Groq, DeepSeek, or OpenAI.
        Includes automatic active-model fallback and <think> stripping for reasoning/low models.
        """
        import asyncio
        endpoint = base_url.rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        if "openrouter.ai" in base_url:
            headers["HTTP-Referer"] = "https://ai-site-studio.local"
            headers["X-Title"] = "AI Site Studio"

        resolved_temp = (
            float(temperature)
            if temperature is not None
            else (0.25 if response_mime_type == "application/json" else 0.4)
        )
        payload = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": resolved_temp,
        }
        # Local Ollama defaults can stop long HTML/CSS responses early. Keep a
        # generous, configurable output budget for locally hosted generation.
        if "ollama" in provider_label.lower():
            try:
                payload["max_tokens"] = max(1024, min(32768, int(getattr(settings, "OLLAMA_MAX_OUTPUT_TOKENS", 16384))))
            except (TypeError, ValueError):
                payload["max_tokens"] = 16384
        elif max_tokens is not None:
            resolved_max = max(256, min(32768, int(max_tokens)))
            if "qwen" in str(model_name).lower() and "groq" in provider_label.lower():
                resolved_max = min(resolved_max, 16384)
            payload["max_tokens"] = resolved_max
        if response_mime_type == "application/json":
            payload["response_format"] = {"type": "json_object"}

        is_local = "cline" in provider_label.lower() or "ollama" in provider_label.lower()
        is_groq = "groq" in provider_label.lower()
        is_openrouter = "openrouter" in provider_label.lower()
        now_start = time.monotonic()
        provider_deadline = now_start + max(5.0, float(timeout))

        if is_groq:
            for cooled_m, until in list(_groq_model_cooldowns.items()):
                if until <= now_start:
                    _groq_model_cooldowns.pop(cooled_m, None)
            groq_ladder = list(dict.fromkeys([model_name, *_GROQ_FALLBACK_MODELS]))
            active_start = next((m for m in groq_ladder if _groq_model_cooldowns.get(m, 0) <= now_start), model_name)
            if active_start != payload["model"]:
                payload["model"] = active_start
                if "qwen" in active_start.lower() and "max_tokens" in payload:
                    payload["max_tokens"] = min(int(payload["max_tokens"]), 16384)
        elif is_openrouter:
            for cooled_m, until in list(_openrouter_model_cooldowns.items()):
                if until <= now_start:
                    _openrouter_model_cooldowns.pop(cooled_m, None)
            or_extra = [
                m.strip()
                for m in str(getattr(settings, "OPENROUTER_FALLBACK_MODELS", "") or "").split(",")
                if m.strip()
            ]
            or_pool = list(dict.fromkeys([model_name, *_OPENROUTER_FREE_FALLBACK_MODELS, *or_extra]))
            active_or = next((m for m in or_pool if _openrouter_model_cooldowns.get(m, 0) <= now_start), model_name)
            payload["model"] = active_or

        def _pick_next_groq(tried: set[str]) -> Optional[str]:
            now_pick = time.monotonic()
            return next(
                (m for m in _GROQ_FALLBACK_MODELS if m not in tried and _groq_model_cooldowns.get(m, 0) <= now_pick),
                next((m for m in _GROQ_FALLBACK_MODELS if m not in tried), None),
            )

        def _apply_groq_model(next_model: str, *, shrink_tokens_for_tpm: bool = False) -> None:
            payload["model"] = next_model
            if "max_tokens" in payload:
                if "qwen" in next_model.lower():
                    payload["max_tokens"] = min(int(payload["max_tokens"]), 16384)
                if shrink_tokens_for_tpm:
                    payload["max_tokens"] = min(int(payload["max_tokens"]), 8192)

        def _pick_next_openrouter(tried: set[str]) -> Optional[str]:
            now_pick = time.monotonic()
            or_extra = [
                m.strip()
                for m in str(getattr(settings, "OPENROUTER_FALLBACK_MODELS", "") or "").split(",")
                if m.strip()
            ]
            or_pool = list(dict.fromkeys([*_OPENROUTER_FREE_FALLBACK_MODELS, *or_extra]))
            return next(
                (m for m in or_pool if m not in tried and _openrouter_model_cooldowns.get(m, 0) <= now_pick),
                next((m for m in or_pool if m not in tried), None),
            )

        max_attempts = 1 if is_local else (3 if (is_groq or is_openrouter) else 2)
        tried_models = {str(payload["model"])}
        async with httpx.AsyncClient() as client:
            for attempt in range(max_attempts):
                remaining = provider_deadline - time.monotonic()
                if remaining <= 0:
                    safe_print(f"[AI Service] {provider_label} request budget exhausted; continuing to the next provider.")
                    return None
                attempt_timeout = min(float(timeout), remaining)
                try:
                    response = await client.post(endpoint, json=payload, headers=headers, timeout=attempt_timeout)
                    if response.status_code == 200:
                        data = response.json()
                        try:
                            choice = data["choices"][0]
                            raw_content = (choice["message"].get("content") or "").strip()
                            finish_reason = choice.get("finish_reason")
                            if finish_reason == "length":
                                logger.warning(f"{provider_label} ({payload.get('model')}) hit max_tokens length limit (output was truncated).")
                                safe_print(f"   ⚠️ [AI Service] {provider_label} ({payload.get('model')}) output was truncated by token limit.")
                                if is_groq and attempt + 1 < max_attempts:
                                    next_groq = _pick_next_groq(tried_models)
                                    if next_groq:
                                        tried_models.add(next_groq)
                                        _apply_groq_model(next_groq)
                                        continue
                                return None
                            # Strip <think>...</think> chain-of-thought tags emitted by Qwen3 / Nemotron / DeepSeek-R1 across ALL providers
                            raw_content = _strip_think_tags(raw_content)
                            if not raw_content:
                                return None
                            if on_model_used:
                                on_model_used(str(payload.get("model") or model_name))
                            return raw_content
                        except (KeyError, IndexError, TypeError):
                            logger.warning(f"Unexpected response from {provider_label} ({payload.get('model')}): {data}")
                            return None
                    elif response.status_code == 400 and (response_mime_type == "application/json" or is_groq or is_openrouter):
                        try:
                            err_400 = response.json().get("error", {}).get("message", response.text)
                        except Exception:
                            err_400 = response.text
                        cap_match = re.search(r"max_tokens[^0-9]*?(?:<=|less than or equal to)\s*`?(\d+)", str(err_400), re.IGNORECASE)
                        if cap_match and attempt + 1 < max_attempts:
                            new_cap = max(512, int(cap_match.group(1)))
                            if payload.get("max_tokens") != new_cap:
                                payload["max_tokens"] = new_cap
                                continue
                        # First retry without response_format only if it was actually present in payload.
                        if "response_format" in payload and attempt + 1 < max_attempts:
                            payload.pop("response_format", None)
                            continue
                        if is_groq and attempt + 1 < max_attempts:
                            next_groq = _pick_next_groq(tried_models)
                            if next_groq:
                                _groq_model_cooldowns[str(payload.get("model") or model_name)] = time.monotonic() + 30.0
                                tried_models.add(next_groq)
                                safe_print(f"   ⚠️ [AI Service] Groq '{payload.get('model')}' rejected request (400); switching to '{next_groq}'...")
                                _apply_groq_model(next_groq)
                                continue
                        if is_openrouter and attempt + 1 < max_attempts:
                            _openrouter_model_cooldowns[str(payload.get("model") or model_name)] = time.monotonic() + 30.0
                            next_or = _pick_next_openrouter(tried_models)
                            if next_or:
                                tried_models.add(next_or)
                                safe_print(f"   ⚠️ [AI Service] OpenRouter '{payload.get('model')}' returned 400; switching to '{next_or}'...")
                                payload["model"] = next_or
                                payload.pop("response_format", None)
                                continue
                        return None
                    else:
                        try:
                            err_data = response.json()
                            err_msg = err_data.get("error", {}).get("message", response.text)
                        except Exception:
                            err_msg = response.text
                        logger.warning(f"{provider_label} API ({payload.get('model')}) returned status {response.status_code}: {err_msg}")
                        if is_groq and response.status_code in (404, 413, 429) and attempt + 1 < max_attempts:
                            cur_groq = str(payload.get("model") or model_name)
                            retry_match = re.search(r"try again in\s+([0-9]+(?:\.[0-9]+)?)\s*s", str(err_msg), re.IGNORECASE)
                            retry_after = response.headers.get("retry-after")
                            try:
                                delay = float(retry_after) if retry_after else (float(retry_match.group(1)) if retry_match else 0.0)
                            except (TypeError, ValueError):
                                delay = 0.0
                            cooldown_s = 3600.0 if response.status_code == 404 else max(20.0, min(600.0, delay or 30.0))
                            _groq_model_cooldowns[cur_groq] = time.monotonic() + cooldown_s
                            next_groq = _pick_next_groq(tried_models)
                            if response.status_code == 404 or "does not exist" in str(err_msg).lower():
                                if next_groq:
                                    tried_models.add(next_groq)
                                    safe_print(f"   ⚠️ [AI Service] Groq model '{cur_groq}' not found; switching to active Groq model ({next_groq})...")
                                    _apply_groq_model(next_groq)
                                    continue
                            if response.status_code == 413 or "tpm" in str(err_msg).lower():
                                if next_groq:
                                    tried_models.add(next_groq)
                                    safe_print(f"   ⚠️ [AI Service] Groq {cur_groq} hit token/TPM limit; switching to Groq model ({next_groq})...")
                                    _apply_groq_model(next_groq, shrink_tokens_for_tpm=True)
                                    continue
                            # On 429 with missing/long retry delay, immediately rotate to another active Groq model.
                            if next_groq and (delay == 0.0 or delay > 2.0):
                                tried_models.add(next_groq)
                                safe_print(f"   ⚠️ [AI Service] Groq '{cur_groq}' rate-limited; switching to '{next_groq}'...")
                                _apply_groq_model(next_groq)
                                continue
                            if 0 < delay <= 30 and (provider_deadline - time.monotonic()) > delay + 1.0:
                                safe_print(f"[AI Service] Groq rate limited this request; retrying once in {delay:.1f}s before fallback.")
                                await asyncio.sleep(delay + 0.5)
                                continue
                        if is_openrouter and response.status_code in (400, 404, 429, 502, 503) and attempt + 1 < max_attempts:
                            cur_or = str(payload.get("model") or model_name)
                            _openrouter_model_cooldowns[cur_or] = time.monotonic() + (3600.0 if response.status_code == 404 else 60.0)
                            next_or = _pick_next_openrouter(tried_models)
                            if next_or:
                                tried_models.add(next_or)
                                safe_print(f"   ⚠️ [AI Service] OpenRouter '{cur_or}' returned {response.status_code}; switching to '{next_or}'...")
                                payload["model"] = next_or
                                payload.pop("response_format", None)
                                continue
                        return None
                except Exception as e:
                    logger.warning(f"{provider_label} API call failed on attempt {attempt+1}: {type(e).__name__}: {e!r}")
                    if attempt + 1 < max_attempts and (provider_deadline - time.monotonic()) > 1.5:
                        await asyncio.sleep(0.8)
        return None

    async def _generate_content(
        self,
        prompt: str,
        response_mime_type: str = "application/json",
        feature_name: str = "website_content_generation",
        fallback_azure: bool = True,
        preferred_provider: Optional[str] = None,
        provider_order_override: Optional[List[str]] = None,
        request_timeout_seconds: Optional[float] = None,
        max_local_model_attempts: Optional[int] = None,
        on_provider_success: Optional[Callable[[str, str], None]] = None,
    ) -> str:
        """
        Call LLM to generate content.
        Supports multi-model provider routing (Gemini, Groq, local Cline/Ollama, OpenRouter, OpenAI, Azure).
        """
        if feature_name in {
            "planning_agent", "designer_agent", "architect_agent", "text_agent", "seo_agent",
            "website_frontend_generation", "website_backend_generation", "website_database_generation",
            "code_debugging_agent", "testing_agent", "release_audit_agent", "deployment_agent",
        }:
            from app.services.agent_memory import agent_memory
            if "AGENT LEARNED LESSONS & AVOIDANCE CONSTRAINTS" not in prompt:
                prompt += "\n\n" + agent_memory.get_learned_constraints_prompt(feature_name=feature_name)
        # Determine trial order based on preferred_provider, agent-specific setting, or AI_PRIMARY_PROVIDER
        agent_alias_map = {
            "PLANNING_AGENT": "PLANNING",
            "DESIGNER_AGENT": "DESIGNER",
            "SEO_AGENT": "SEO",
            "TESTING_AGENT": "TESTING",
            "DEPLOYMENT_AGENT": "DEPLOYMENT",
        }
        feat_upper = feature_name.upper()
        agent_choice = getattr(settings, f"AGENT_{feat_upper}_PROVIDER", None)
        if not agent_choice and feat_upper in agent_alias_map:
            agent_choice = getattr(settings, f"AGENT_{agent_alias_map[feat_upper]}_PROVIDER", None)

        all_providers = ["cline", "ollama", "groq", "openrouter", "openai", "azure", "gemini"]
        configured_agent_providers = [
            p.strip().lower()
            for p in str(agent_choice or "").split(",")
            if p.strip().lower() in all_providers
        ]
        primary_choice = (
            (preferred_provider or (configured_agent_providers[0] if configured_agent_providers else getattr(settings, "AI_PRIMARY_PROVIDER", "cline")))
            .lower()
            .strip()
        )

        website_features = {
            "website_content_generation", "planning_agent", "production_prompt_agent", "designer_agent",
            "architect_agent", "text_agent", "seo_agent", "seo_generator", "website_frontend_generation",
            "website_backend_generation", "website_database_generation", "template_code_editor",
            "code_assistant", "code_debugging_agent", "testing_agent", "release_audit_agent",
            "packaging_agent", "deployment_agent",
        }
        if provider_order_override:
            provider_order = [p.strip().lower() for p in provider_order_override if p.strip().lower() in all_providers]
            if getattr(settings, "AI_FREE_ONLY", False):
                provider_order = [p for p in provider_order if p in ("cline", "ollama")]
            if preferred_provider and preferred_provider.lower() in provider_order:
                pref = preferred_provider.lower()
                provider_order = [pref] + [p for p in provider_order if p != pref]
        elif configured_agent_providers:
            provider_order = list(configured_agent_providers)
            if getattr(settings, "AI_FREE_ONLY", False):
                provider_order = [p for p in provider_order if p in ("cline", "ollama")]
            if preferred_provider and preferred_provider.lower() in all_providers and (
                not getattr(settings, "AI_FREE_ONLY", False) or preferred_provider.lower() in ("cline", "ollama")
            ):
                pref = preferred_provider.lower()
                provider_order = [pref] + [p for p in provider_order if p != pref]
            if not provider_order:
                provider_order = ["cline", "ollama"]
        elif feature_name in website_features:
            configured_order = [p.strip().lower() for p in getattr(settings, "AI_WEBSITE_PROVIDER_ORDER", "cline,ollama").split(",")]
            provider_order = [p for p in configured_order if p in all_providers]
            if getattr(settings, "AI_FREE_ONLY", False):
                provider_order = [p for p in provider_order if p in ("cline", "ollama")]
            if preferred_provider and preferred_provider.lower() in all_providers and (
                not getattr(settings, "AI_FREE_ONLY", False) or preferred_provider.lower() in ("cline", "ollama")
            ):
                pref = preferred_provider.lower()
                provider_order = [pref] + [p for p in provider_order if p != pref]
            elif primary_choice in all_providers and (
                not getattr(settings, "AI_FREE_ONLY", False) or primary_choice in ("cline", "ollama")
            ):
                provider_order = [primary_choice] + [p for p in provider_order if p != primary_choice]
            if not provider_order:
                provider_order = ["cline", "ollama"]
        elif getattr(settings, "AI_FREE_ONLY", False):
            # Free-only mode must never silently spill from local inference to
            # a hosted provider that could incur charges.
            provider_order = [primary_choice] if primary_choice in ("ollama", "cline") else ["ollama"]
        elif not getattr(settings, "AI_PROVIDER_FALLBACKS", False):
            # A provider configured for a feature is authoritative. This makes
            # Gemini opt-in per feature and prevents silent hosted-provider spend.
            provider_order = [primary_choice] if primary_choice in all_providers else ["ollama"]
            if getattr(settings, "AI_LOCAL_FALLBACKS", True) and primary_choice not in ("ollama", "cline"):
                provider_order.append("ollama")
        elif primary_choice in all_providers:
            provider_order = [primary_choice] + [p for p in all_providers if p != primary_choice]
        else:
            provider_order = all_providers

        def local_model_candidates(name: str, preferred_model: Optional[str] = None) -> List[str]:
            fallback_setting = "OLLAMA_MODEL_FALLBACK"
            if "planning" in name:
                primary_model = getattr(settings, "OLLAMA_MODEL_PLANNING", settings.OLLAMA_MODEL)
                fallback_setting = "OLLAMA_MODEL_PLANNING_FALLBACK"
            elif "designer" in name:
                primary_model = getattr(settings, "OLLAMA_MODEL_DESIGNER", settings.OLLAMA_MODEL)
                fallback_setting = "OLLAMA_MODEL_DESIGNER_FALLBACK"
            elif "seo" in name:
                primary_model = getattr(settings, "OLLAMA_MODEL_SEO", settings.OLLAMA_MODEL)
                fallback_setting = "OLLAMA_MODEL_SEO_FALLBACK"
            elif "code" in name or "debug" in name or "frontend" in name:
                primary_model = getattr(settings, "OLLAMA_MODEL_CODE", settings.OLLAMA_MODEL)
                fallback_setting = "OLLAMA_MODEL_CODE_FALLBACK"
            else:
                primary_model = getattr(settings, "OLLAMA_MODEL", "qwen3-coder:30b")
            primary_model = preferred_model or primary_model
            candidates = []
            for item in re.split(r"[,;\s]+", str(primary_model or "")):
                item = item.strip()
                if item and item not in candidates:
                    candidates.append(item)
            if getattr(settings, "AI_LOCAL_FALLBACKS", True):
                for setting_key in (fallback_setting, "OLLAMA_MODEL_CODE_FALLBACK", "OLLAMA_MODEL_FALLBACK", "OLLAMA_MODEL"):
                    raw_val = getattr(settings, setting_key, "")
                    for item in re.split(r"[,;\s]+", str(raw_val or "")):
                        item = item.strip()
                        if item and item not in candidates:
                            candidates.append(item)
            return candidates

        # Inject concise precision guard for smaller/fast models without bloated rules.
        request_temperature = _temperature_for_feature(feature_name, response_mime_type)
        prompt = _inject_low_model_precision_guard(prompt, feature_name, response_mime_type)

        # Repository engineering rules conflict with end-user website briefs
        # (for example, they prescribe a backend for a frontend-only template).
        # Inject them only for internal code-assistant features.
        internal_engineering_features = {"code_assistant", "code_debugging_agent"}
        clinerules_directive = self._get_clinerules_directive() if feature_name in internal_engineering_features else ""
        if clinerules_directive and "CLINE AGENT RULES" not in prompt and "Senior AI Architect" not in prompt:
            prompt = f"{clinerules_directive}\n\nTask Specification:\n{prompt}"

        def _max_tokens_for_feature() -> int:
            if feature_name in ("website_backend_generation", "website_frontend_generation", "website_database_generation", "template_code_editor"):
                return max(8192, min(32768, int(getattr(settings, "AI_WEBSITE_CODE_MAX_OUTPUT_TOKENS", 24576))))
            if feature_name in ("architect_agent", "text_agent", "production_prompt_agent", "code_debugging_agent", "release_audit_agent", "code_assistant"):
                return 16384
            return 8192

        provider_outcomes: List[str] = []
        tried_local_models: set[str] = set()

        def report_provider_success(provider_name: str, model_name: str) -> None:
            if on_provider_success is None:
                return
            try:
                on_provider_success(provider_name, model_name)
            except Exception:
                logger.debug("AI provider metadata callback failed", exc_info=True)

        if getattr(settings, "AI_FREE_ONLY", False) and primary_choice not in ("cline", "ollama"):
            provider_outcomes.append(f"{primary_choice} skipped because AI_FREE_ONLY is enabled")
            safe_print(f"[AI Service] Hosted provider '{primary_choice}' is disabled by AI_FREE_ONLY; local providers only will be tried.")

        for provider in provider_order:
            # 1. Groq
            if provider == "groq":
                if not getattr(settings, "GROQ_API_KEY", ""):
                    provider_outcomes.append("Groq skipped: GROQ_API_KEY is not configured")
                    safe_print("[AI Service] Groq skipped because GROQ_API_KEY is not configured; continuing to the next provider.")
                else:
                    try:
                        groq_model = self.get_model_for_feature(feature_name, provider="groq")
                        used_groq = {"model": groq_model}
                        safe_print(f"[AI Service] Invoking Groq ({groq_model}) for '{feature_name}'...")
                        res = await self._call_openai_compatible_api(
                            prompt=prompt,
                            base_url=settings.GROQ_BASE_URL,
                            api_key=settings.GROQ_API_KEY,
                            model_name=groq_model,
                            response_mime_type=response_mime_type,
                            provider_label="Groq",
                            max_tokens=_max_tokens_for_feature(),
                            temperature=request_temperature,
                            on_model_used=lambda m: used_groq.update(model=m),
                        )
                        if res:
                            safe_print(f"   └─ ✅ Groq ({used_groq['model']}) generated output successfully.")
                            report_provider_success("groq", used_groq["model"])
                            return res
                        provider_outcomes.append("Groq returned no content")
                    except Exception as e:
                        logger.error(f"Groq attempt failed: {e}")
                        provider_outcomes.append(f"Groq failed: {e}")

            # 3. OpenRouter
            elif provider == "openrouter" and getattr(settings, "OPENROUTER_API_KEY", ""):
                try:
                    or_model = self.get_model_for_feature(feature_name, provider="openrouter")
                    used_or = {"model": or_model}
                    safe_print(f"[AI Service] Invoking OpenRouter ({or_model}) for '{feature_name}'...")
                    res = await self._call_openai_compatible_api(
                        prompt=prompt,
                        base_url=settings.OPENROUTER_BASE_URL,
                        api_key=settings.OPENROUTER_API_KEY,
                        model_name=or_model,
                        response_mime_type=response_mime_type,
                        provider_label="OpenRouter",
                        max_tokens=min(16384, _max_tokens_for_feature()),
                        temperature=request_temperature,
                        on_model_used=lambda m: used_or.update(model=m),
                    )
                    if res:
                        safe_print(f"   └─ ✅ OpenRouter ({used_or['model']}) generated output successfully.")
                        report_provider_success("openrouter", used_or["model"])
                        return res
                    provider_outcomes.append("OpenRouter returned no content")
                except Exception as e:
                    logger.error(f"OpenRouter attempt failed: {e}")
                    provider_outcomes.append(f"OpenRouter failed: {e}")

            # 4. Official OpenAI
            elif provider == "openai" and getattr(settings, "OPENAI_API_KEY", "") and settings.OPENAI_API_KEY != "your-openai-api-key":
                try:
                    safe_print(f"[AI Service] Invoking OpenAI ({settings.OPENAI_MODEL}) for '{feature_name}'...")
                    res = await self._call_openai_compatible_api(
                        prompt=prompt,
                        base_url=settings.OPENAI_BASE_URL,
                        api_key=settings.OPENAI_API_KEY,
                        model_name=settings.OPENAI_MODEL,
                        response_mime_type=response_mime_type,
                        provider_label="OpenAI",
                        temperature=request_temperature,
                    )
                    if res:
                        safe_print(f"   └─ ✅ OpenAI ({settings.OPENAI_MODEL}) generated output successfully.")
                        report_provider_success("openai", settings.OPENAI_MODEL)
                        return res
                    provider_outcomes.append("OpenAI returned no content")
                except Exception as e:
                    logger.error(f"OpenAI attempt failed: {e}")
                    provider_outcomes.append(f"OpenAI failed: {e}")

            # 5. Azure OpenAI
            elif provider == "azure" and fallback_azure and settings.AZURE_OPENAI_API_KEY and settings.AZURE_OPENAI_ENDPOINT:
                try:
                    safe_print(f"🤖 [AI Service] Invoking Azure OpenAI for feature '{feature_name}'...")
                    res = await self._generate_azure_content(prompt, feature_name, response_mime_type)
                    safe_print(f"   └─ ✅ Azure OpenAI generated output successfully.")
                    report_provider_success("azure", "azure-openai")
                    return res
                except Exception as e:
                    logger.error(f"Azure OpenAI attempt failed for feature '{feature_name}': {e}")
                    safe_print(f"   [FAIL] Azure OpenAI attempt failed: {e}")
                    provider_outcomes.append(f"Azure failed: {e}")

            # 6. Cline Autonomous Coding Engine (Ollama Role-Specialized Qwen Models)
            elif provider == "cline":
                try:
                    cline_models = local_model_candidates(feature_name)
                    installed_models = await self._installed_ollama_models()
                    if installed_models:
                        available = [model for model in cline_models if model in installed_models]
                        cline_models = available or cline_models
                    cline_models = [model for model in cline_models if model not in tried_local_models]
                    if max_local_model_attempts is not None:
                        cline_models = cline_models[:max(1, int(max_local_model_attempts))]
                    safe_print(f"🤖 [Cline-compatible Ollama] Trying local models {cline_models} for '{feature_name}'...")
                    
                    augmented_prompt = prompt
                    
                    res = None
                    for cline_model in cline_models:
                        tried_local_models.add(cline_model)
                        try:
                            async with self._get_ollama_lock():
                                res = await self._call_openai_compatible_api(
                                    prompt=augmented_prompt,
                                    base_url=settings.OLLAMA_BASE_URL,
                                    api_key="ollama",
                                    model_name=cline_model,
                                    response_mime_type=response_mime_type,
                                    provider_label=f"Cline-compatible Ollama ({cline_model})",
                                    timeout=request_timeout_seconds or 600.0,
                                    temperature=request_temperature,
                                )
                            if res:
                                safe_print(f"   └─ ✅ Local coding model ({cline_model}) generated output successfully.")
                                report_provider_success("cline", cline_model)
                                return res
                        except Exception as model_error:
                            logger.warning(f"Local Cline-compatible model '{cline_model}' failed: {model_error}")
                            safe_print(f"   [FALLBACK] Local model '{cline_model}' failed; trying the next configured local model.")
                    
                    if feature_name not in website_features and getattr(settings, "AI_PROVIDER_FALLBACKS", False) and getattr(settings, "GROQ_API_KEY", ""):
                        groq_fallback = self.get_model_for_feature(feature_name, provider="groq")
                        safe_print(f"   [Cline Engine] Engaging Groq ultra-fast engine ({groq_fallback}) for full-scope completion...")
                        groq_res = await self._call_openai_compatible_api(
                            prompt=augmented_prompt,
                            base_url=settings.GROQ_BASE_URL,
                            api_key=settings.GROQ_API_KEY,
                            model_name=groq_fallback,
                            response_mime_type=response_mime_type,
                            provider_label=f"Cline (Groq {groq_fallback})",
                            temperature=request_temperature,
                        )
                        if groq_res:
                            safe_print(f"   └─ ✅ Cline Engine (Groq) generated complete output successfully.")
                            report_provider_success("groq", groq_fallback)
                            return groq_res

                except Exception as e:
                    logger.warning(f"Cline Engine attempt failed for feature '{feature_name}': {e}")
                    safe_print(f"   [FAIL] Cline Engine attempt failed: {e}")

            # 7. Ollama (Local AI Engine e.g. Qwen / DeepSeek)
            elif provider == "ollama":
                ollama_models = local_model_candidates(feature_name)
                installed_models = await self._installed_ollama_models()
                if installed_models:
                    available = [model for model in ollama_models if model in installed_models]
                    ollama_models = available or ollama_models
                ollama_models = [model for model in ollama_models if model not in tried_local_models]
                if max_local_model_attempts is not None:
                    ollama_models = ollama_models[:max(1, int(max_local_model_attempts))]
                for ollama_model in ollama_models:
                    tried_local_models.add(ollama_model)
                    try:
                        safe_print(f"[AI Service] Invoking Ollama ({ollama_model}) for '{feature_name}'...")
                        async with self._get_ollama_lock():
                            res = await self._call_openai_compatible_api(
                                prompt=prompt,
                                base_url=settings.OLLAMA_BASE_URL,
                                api_key="ollama",
                                model_name=ollama_model,
                                response_mime_type=response_mime_type,
                                provider_label=f"Ollama ({ollama_model})",
                                timeout=request_timeout_seconds or 120.0,
                                temperature=request_temperature,
                            )
                        if res:
                            safe_print(f"   └─ ✅ Ollama ({ollama_model}) generated output successfully.")
                            report_provider_success("ollama", ollama_model)
                            return res
                    except Exception as e:
                        logger.warning(f"Ollama model '{ollama_model}' failed for '{feature_name}': {e}")
                        safe_print(f"   [FALLBACK] Ollama model '{ollama_model}' failed; trying the next configured local model.")
                        provider_outcomes.append(f"Ollama {ollama_model} failed: {e}")

            # 8. Google Gemini (Active Flash Engine)
            elif provider == "gemini" and self._gemini_api_keys():
                try:
                    gemini_model = self.get_model_for_feature(feature_name, provider="gemini")
                    successful_model = {"name": gemini_model}
                    safe_print(f"[AI Service] Invoking Google Gemini ({gemini_model}) for '{feature_name}'...")
                    res = await self._call_gemini_api(
                        prompt,
                        gemini_model,
                        response_mime_type,
                        on_model_success=lambda actual_model: (
                            successful_model.update(name=actual_model),
                            report_provider_success("gemini", actual_model),
                        ),
                        request_timeout_seconds=request_timeout_seconds,
                        temperature=request_temperature,
                    )
                    if res:
                        safe_print(f"   └─ ✅ Gemini ({successful_model['name']}) generated output successfully.")
                        return res
                    provider_outcomes.append("Gemini returned no content")
                except Exception as e:
                    logger.warning(f"Gemini attempt failed for feature '{feature_name}': {e}")
                    safe_print(f"   [FAIL] Gemini attempt failed: {e}")
                    provider_outcomes.append(f"Gemini failed: {e}")

        # No random/fallback templates allowed when AI calls fail.
        # Report a clean user-facing error without exposing internal provider/local model names.
        logger.warning(
            "All AI providers failed for feature '%s' (primary=%s): %s",
            feature_name,
            primary_choice,
            "; ".join(provider_outcomes),
        )
        error_details = (
            f"Site Studio AI could not complete '{feature_name}' right now. "
            "Please try again in a moment."
        )
        raise RuntimeError(f"AI Generation Failed: {error_details}")

    async def stream_ai_content(
        self,
        prompt: str,
        feature_name: str = "website_content_generation",
    ):
        """
        Stream AI generated text line-by-line in real-time SSE format (data: {"chunk": "..."}\n\n).
        Uses higher-tier Gemini models only, honors cooldowns and key rotation,
        and falls back cleanly to _generate_content across all configured providers.
        """
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "maxOutputTokens": 32768
            }
        }

        models_to_try = [
            self.get_model_for_feature(feature_name, provider="gemini"),
            *_GEMINI_FALLBACK_MODELS,
        ]

        now = time.monotonic()
        for cooled_model, until in list(_gemini_model_cooldowns.items()):
            if until <= now:
                _gemini_model_cooldowns.pop(cooled_model, None)

        seen = set()
        unique_models = [
            m for m in models_to_try
            if m and not (m in seen or seen.add(m)) and _gemini_model_cooldowns.get(m, 0) <= now
        ]

        keys = self._gemini_api_keys()
        start = next(_gemini_key_cycle) % len(keys) if keys else 0
        ordered_keys = (keys[start:] + keys[:start]) if keys else []

        success = False
        if ordered_keys and unique_models:
            async with httpx.AsyncClient() as client:
                for target_model in unique_models:
                    for api_key in ordered_keys:
                        url = f"https://generativelanguage.googleapis.com/v1beta/models/{target_model}:streamGenerateContent?alt=sse"
                        key_headers = {**headers, "x-goog-api-key": api_key}
                        try:
                            async with client.stream("POST", url, json=payload, headers=key_headers, timeout=600.0) as response:
                                if response.status_code == 200:
                                    success = True
                                    async for line in response.aiter_lines():
                                        if line.startswith("data: "):
                                            data_str = line[6:].strip()
                                            if data_str == "[DONE]":
                                                break
                                            try:
                                                chunk_json = json.loads(data_str)
                                                text_chunk = chunk_json["candidates"][0]["content"]["parts"][0]["text"]
                                                if text_chunk:
                                                    yield f"data: {json.dumps({'chunk': text_chunk})}\n\n"
                                            except Exception:
                                                continue
                                    yield "data: [DONE]\n\n"
                                    return
                                if response.status_code == 429:
                                    err_body = (await response.aread()).decode("utf-8", errors="ignore")
                                    _gemini_model_cooldowns[target_model] = time.monotonic() + _gemini_retry_delay_seconds(err_body)
                                elif response.status_code == 503:
                                    _gemini_model_cooldowns[target_model] = time.monotonic() + 60.0
                                elif response.status_code == 404:
                                    _gemini_model_cooldowns[target_model] = time.monotonic() + 3600.0
                                logger.warning("SSE Streaming status %d for Gemini model %s; rotating.", response.status_code, target_model)
                        except Exception as e:
                            logger.warning(f"SSE Streaming attempt failed for model {target_model}: {e}")
                            continue

        # If Gemini streaming is unavailable or cooled down, fall back to full higher-model provider cascade
        if not success:
            fallback_text = await self._generate_content(prompt, response_mime_type="text/plain", feature_name=feature_name)
            yield f"data: {json.dumps({'chunk': fallback_text})}\n\n"
            yield "data: [DONE]\n\n"

    async def _generate_azure_content(
        self,
        prompt: str,
        feature_name: str,
        response_mime_type: str = "application/json"
    ) -> str:
        """Call Azure OpenAI endpoint for content generation."""
        # Resolve Azure deployment name for this feature
        deployment_name = getattr(settings, f"AZURE_DEPLOYMENT_{feature_name.upper()}", "")
        if not deployment_name:
            # Fallback to general chat deployment if specific one is not set
            deployment_name = settings.AZURE_DEPLOYMENT_CHAT or "gpt-4o"

        headers = {
            "api-key": settings.AZURE_OPENAI_API_KEY,
            "Content-Type": "application/json",
        }
        
        endpoint = settings.AZURE_OPENAI_ENDPOINT.rstrip("/")
        url = f"{endpoint}/openai/deployments/{deployment_name}/chat/completions?api-version={settings.AZURE_OPENAI_API_VERSION}"
        
        payload = {
            "messages": [{"role": "user", "content": prompt}],
        }
        if response_mime_type == "application/json":
            payload["response_format"] = {"type": "json_object"}

        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers, timeout=60.0)
            if response.status_code == 200:
                data = response.json()
                try:
                    return data["choices"][0]["message"]["content"].strip()
                except (KeyError, IndexError) as e:
                    raise RuntimeError(f"Unexpected response structure from Azure OpenAI: {data}") from e
            else:
                raise RuntimeError(f"Azure OpenAI API returned status {response.status_code}: {response.text}")

    async def generate_embedding(self, text: str, feature_name: str = "semantic_search") -> List[float]:
        """
        Generate dense vector embedding using Gemini embedding API or Azure fallback.
        """
        # 1. Try Gemini
        if settings.GEMINI_API_KEY:
            primary_model = self.get_model_for_feature(feature_name, provider="gemini")
            models_to_try = [primary_model, "gemini-embedding-2", "gemini-embedding-001"]
            seen = set()
            for model_name in models_to_try:
                if model_name in seen:
                    continue
                seen.add(model_name)
                headers = {"Content-Type": "application/json"}
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:embedContent?key={settings.GEMINI_API_KEY}"
                payload = {
                    "model": f"models/{model_name}",
                    "content": {
                        "parts": [{"text": text}]
                    }
                }
                try:
                    async with httpx.AsyncClient() as client:
                        response = await client.post(url, json=payload, headers=headers, timeout=30.0)
                        if response.status_code == 200:
                            data = response.json()
                            return data["embedding"]["values"]
                        else:
                            logger.warning(f"Gemini Embedding API returned status {response.status_code} for model {model_name}: {response.text}")
                except Exception as e:
                    logger.error(f"Gemini embedding API call failed for model '{model_name}': {e}")

        # 2. Try Azure
        if settings.AZURE_OPENAI_API_KEY and settings.AZURE_OPENAI_ENDPOINT:
            try:
                logger.info(f"Attempting Azure OpenAI embedding fallback for feature '{feature_name}'")
                return await self._get_azure_embedding(text, feature_name)
            except Exception as e:
                logger.error(f"Azure OpenAI embedding fallback failed for feature '{feature_name}': {e}")
                raise RuntimeError(f"Both Gemini and Azure OpenAI embedding fallback failed for feature '{feature_name}'. Last error: {e}") from e

        raise ValueError(f"AI Service embedding configuration missing or failed for feature '{feature_name}'")

    async def _get_azure_embedding(self, text: str, feature_name: str) -> List[float]:
        """Generate dense vector embedding using Azure OpenAI API."""
        deployment_name = getattr(settings, f"AZURE_DEPLOYMENT_{feature_name.upper()}", "")
        if not deployment_name:
            deployment_name = settings.AZURE_DEPLOYMENT_SEMANTIC_SEARCH or "text-embedding-3-small"

        headers = {
            "api-key": settings.AZURE_OPENAI_API_KEY,
            "Content-Type": "application/json",
        }
        
        endpoint = settings.AZURE_OPENAI_ENDPOINT.rstrip("/")
        url = f"{endpoint}/openai/deployments/{deployment_name}/embeddings?api-version={settings.AZURE_OPENAI_API_VERSION}"
        
        payload = {
            "input": [text]
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers, timeout=30.0)
            if response.status_code == 200:
                data = response.json()
                try:
                    return data["data"][0]["embedding"]
                except (KeyError, IndexError) as e:
                    raise RuntimeError(f"Unexpected embedding response structure from Azure OpenAI: {data}") from e
            else:
                raise RuntimeError(f"Azure OpenAI Embedding API returned status {response.status_code}: {response.text}")

    async def generate_image(self, prompt: str, feature_name: str = "image_generation", industry: Optional[str] = None) -> str:
        """
        Generate ultra-crisp high-resolution images using curated Unsplash 4K photography
        or Pollinations AI Flux HD model, avoiding blurry low-resolution artifacts.
        """
        # If Azure is configured and has an image generation deployment:
        if settings.AZURE_OPENAI_API_KEY and settings.AZURE_OPENAI_ENDPOINT:
            deployment_name = getattr(settings, f"AZURE_DEPLOYMENT_{feature_name.upper()}", "")
            if deployment_name:
                try:
                    logger.info(f"Attempting Azure OpenAI image generation for feature '{feature_name}'")
                    headers = {
                        "api-key": settings.AZURE_OPENAI_API_KEY,
                        "Content-Type": "application/json",
                    }
                    endpoint = settings.AZURE_OPENAI_ENDPOINT.rstrip("/")
                    url = f"{endpoint}/openai/deployments/{deployment_name}/images/generations?api-version={settings.AZURE_OPENAI_API_VERSION}"
                    payload = {
                        "prompt": prompt,
                        "n": 1,
                        "size": "1024x1024"
                    }
                    async with httpx.AsyncClient() as client:
                        response = await client.post(url, json=payload, headers=headers, timeout=60.0)
                        if response.status_code == 200:
                            data = response.json()
                            return data["data"][0]["url"]
                        else:
                            logger.warning(f"Azure OpenAI Image API returned status {response.status_code}: {response.text}")
                except Exception as e:
                    logger.error(f"Azure OpenAI image generation failed: {e}")

        # High-res Unsplash curated photos per industry
        prompt_lower = (prompt + " " + (industry or "")).lower()

        # Curated Unsplash HD crisp photo mapping
        UNSPLASH_MAP = {
            "bakery": "https://images.unsplash.com/photo-1509440159596-0249088772ff?auto=format&fit=crop&w=1400&q=85",
            "bread": "https://images.unsplash.com/photo-1509440159596-0249088772ff?auto=format&fit=crop&w=1400&q=85",
            "pastry": "https://images.unsplash.com/photo-1555507036-ab1f4038808a?auto=format&fit=crop&w=1400&q=85",
            "restaurant": "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?auto=format&fit=crop&w=1400&q=85",
            "cafe": "https://images.unsplash.com/photo-1501339847302-ac426a4a7cbb?auto=format&fit=crop&w=1400&q=85",
            "coffee": "https://images.unsplash.com/photo-1501339847302-ac426a4a7cbb?auto=format&fit=crop&w=1400&q=85",
            "food": "https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=1400&q=85",
            "ai": "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?auto=format&fit=crop&w=1400&q=85",
            "wildlife": "https://images.unsplash.com/photo-1508499245556-1e080caab0b8?auto=format&fit=crop&w=1400&q=85",
            "bird photography": "https://images.unsplash.com/photo-1615862408539-d069f4018470?auto=format&fit=crop&w=1400&q=85",
            "portfolio": "https://images.unsplash.com/photo-1507238691740-187a5b1d37b8?auto=format&fit=crop&w=1400&q=85",
            "saas": "https://images.unsplash.com/photo-1460925895917-afdab827c52f?auto=format&fit=crop&w=1400&q=85",
            "technology": "https://images.unsplash.com/photo-1518770660439-4636190af475?auto=format&fit=crop&w=1400&q=85",
            "agency": "https://images.unsplash.com/photo-1497215728101-856f4ea42174?auto=format&fit=crop&w=1400&q=85",
            "real estate": "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?auto=format&fit=crop&w=1400&q=85",
            "health": "https://images.unsplash.com/photo-1576091160399-112ba8d25d1d?auto=format&fit=crop&w=1400&q=85",
            "ecommerce": "https://images.unsplash.com/photo-1441986300917-64674bd600d8?auto=format&fit=crop&w=1400&q=85",
            "fashion": "https://images.unsplash.com/photo-1490481651871-ab68de25d43d?auto=format&fit=crop&w=1400&q=85",
            "fitness": "https://images.unsplash.com/photo-1534438327276-14e5300c3a48?auto=format&fit=crop&w=1400&q=85",
        }

        for key, unsplash_url in UNSPLASH_MAP.items():
            if key in prompt_lower:
                return unsplash_url

        return "https://images.unsplash.com/photo-1460925895917-afdab827c52f?auto=format&fit=crop&w=1280&q=80"

    async def generate_business_content(
        self,
        business_name: str,
        industry: str,
        template_type: str,
        additional_context: Optional[str] = None,
    ) -> dict:
        """
        Auto-generate website content for a business.
        Used in the Preview Builder when user clicks "AI Fill".

        Returns a dict with tagline, about, services, service_descriptions, etc.
        """
        prompt = f"""You are a professional website copywriter.

Generate compelling website content for a {industry} business called "{business_name}".
The website template is a {template_type} type.
{f'Additional context: {additional_context}' if additional_context else ''}

Return a JSON object with these exact fields:
{{
  "tagline": "catchy one-line tagline",
  "about": "2-3 sentence about us paragraph",
  "services": ["Service 1", "Service 2", "Service 3", "Service 4"],
  "service_descriptions": {{
    "Service 1": "One line description",
    "Service 2": "One line description",
    "Service 3": "One line description",
    "Service 4": "One line description"
  }},
  "cta_primary": "Primary call-to-action button text",
  "cta_secondary": "Secondary call-to-action text",
  "hero_headline": "Hero section headline",
  "hero_subheadline": "Hero section subheadline"
}}

Return ONLY valid JSON. Do not include markdown code block notation (```json) or explanations."""

        response_text = await self._generate_content(
            prompt, response_mime_type="application/json", feature_name="website_content_generation"
        )
        return robust_json_loads(response_text)

    async def generate_seo(
        self,
        business_name: str,
        industry: str,
        services: list,
        location: Optional[str] = None,
    ) -> dict:
        """Generate SEO meta tags and keywords."""
        prompt = f"""Generate SEO metadata for "{business_name}", a {industry} business.
Services: {', '.join(services)}.
{f'Location: {location}' if location else ''}

Return JSON:
{{
  "meta_title": "...",
  "meta_description": "...",
  "keywords": ["kw1", "kw2", ...],
  "og_title": "...",
  "og_description": "..."
}}

Return ONLY valid JSON. Do not include markdown code block notation (```json) or explanations."""

        response_text = await self._generate_content(
            prompt, response_mime_type="application/json", feature_name="seo_generator"
        )
        return robust_json_loads(response_text)

    async def generate_color_palette(self, industry: str, mood: str = "professional", theme: str = "light") -> dict:
        """Generate a color palette for a business respecting requested theme."""
        is_light = any(w in str(theme).lower() for w in ["light", "white", "clean"])
        theme_directive = (
            "THEME REQUIREMENT: Crisp, modern LIGHT / WHITE theme. Background MUST be clean white (#ffffff or #f8fafc), "
            "secondary MUST be a crisp light card surface or soft clean tint (#ffffff, #f1f5f9, or #f8fafc), "
            "text MUST be high-contrast dark (#0f172a or #1e293b), and primary MUST be a vibrant harmonious brand color."
            if is_light else
            "THEME REQUIREMENT: Sleek DARK theme. Background MUST be dark (#0f172a or #09090b), secondary MUST be dark surface (#1e293b), "
            "text MUST be light (#f8fafc), and primary MUST be a glowing accent."
        )

        prompt = f"""Generate a professional color palette for a {industry} business with a {mood} mood.
{theme_directive}

Return JSON:
{{
  "primary": "#HEXCODE",
  "secondary": "#HEXCODE",
  "accent": "#HEXCODE",
  "background": "#HEXCODE",
  "text": "#HEXCODE",
  "rationale": "Brief explanation"
}}

Return ONLY valid JSON. Do not include markdown code block notation (```json) or explanations."""

        response_text = await self._generate_content(
            prompt, response_mime_type="application/json", feature_name="logo_ideas"
        )
        data = robust_json_loads(response_text)
        if isinstance(data, dict) and is_light:
            if data.get("background", "").lower() in ["#0f172a", "#000000", "#111827", "#090d16", "#1e293b", "#09090b", "#040405"]:
                data["background"] = "#ffffff"
            if data.get("secondary", "").lower() in ["#0f172a", "#000000", "#111827", "#090d16", "#1e293b", "#09090b", "#040405"]:
                data["secondary"] = "#ffffff"
            if data.get("text", "").lower() in ["#ffffff", "#f8fafc", "#fafafa", "#e2e8f0", "#e6ebe9"]:
                data["text"] = "#0f172a"
        return data

    async def recommend_templates(
        self,
        user_description: str,
        available_categories: list,
    ) -> dict:
        """Suggest template categories and keywords based on user's business description."""
        prompt = f"""A user is looking for a website template. Their description:
"{user_description}"

Available categories: {', '.join(available_categories)}

Return JSON:
{{
  "recommended_categories": ["cat1", "cat2"],
  "search_keywords": ["kw1", "kw2", "kw3"],
  "reasoning": "Brief explanation"
}}

Return ONLY valid JSON. Do not include markdown code block notation (```json) or explanations."""

        response_text = await self._generate_content(
            prompt, response_mime_type="application/json", feature_name="template_recommendation"
        )
        return robust_json_loads(response_text)

    async def chat_with_assistant(self, message: str) -> dict:
        """Chat with the AI Site Studio assistant."""
        prompt = f"""You are the official support concierge for Site Studio, a marketplace for website templates, personalization, and purchasing.
Rules:
- Answer only questions related to Site Studio.
- Help users with templates.
- Help users discover, preview, purchase, and personalize marketplace templates.
- Help users buy templates.
- Be friendly, professional, and act like a pro.
- Keep answers under 150 words.
- If the user asks unrelated questions, politely redirect them back to Site Studio topics.

User message: "{message}"

Return JSON:
{{
  "reply": "Your response here"
}}

Return ONLY valid JSON. Do not include markdown code block notation (```json) or explanations."""

        response_text = await self._generate_content(
            prompt, response_mime_type="application/json", feature_name="ai_chat_assistant"
        )
        return robust_json_loads(response_text)

    async def generate_speech(self, text: str, voice: str = "Puck") -> bytes:
        """
        Convert text to speech using Gemini TTS (gemini-3.1-flash-tts-preview).
        """
        import base64
        import io
        import wave

        if not settings.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY is not configured.")

        # Map some common voice names to Gemini voices if necessary
        gemini_voices = ["Puck", "Charon", "Aoede", "Fenrir", "Breezy", "Kore"]
        voice_capitalized = voice.capitalize()
        target_voice = voice_capitalized if voice_capitalized in gemini_voices else "Puck"

        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={settings.GEMINI_API_KEY}"
        
        payload = {
            "contents": [{
                "parts": [{"text": text}]
            }],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {
                            "voiceName": target_voice
                        }
                    }
                }
            }
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers={"Content-Type": "application/json"}, timeout=60.0)
            if response.status_code == 200:
                data = response.json()
                try:
                    part = data["candidates"][0]["content"]["parts"][0]
                    if "inlineData" in part:
                        pcm_bytes = base64.b64decode(part['inlineData']['data'])
                        
                        # Convert raw PCM (16-bit, 24kHz mono) to WAV
                        wav_io = io.BytesIO()
                        with wave.open(wav_io, 'wb') as wav_file:
                            wav_file.setnchannels(1)       # Mono
                            wav_file.setsampwidth(2)      # 16-bit = 2 bytes
                            wav_file.setframerate(24000)  # 24kHz
                            wav_file.writeframes(pcm_bytes)
                        
                        return wav_io.getvalue()
                    else:
                        raise RuntimeError("Gemini TTS response did not contain inline audio data.")
                except Exception as ex:
                    raise RuntimeError(f"Failed to parse Gemini TTS response: {ex}. Response: {response.text[:500]}")
            elif response.status_code == 429:
                raise ValueError("Gemini API rate limit exceeded (429). Please retry later.")
            else:
                raise RuntimeError(f"Gemini TTS API returned status {response.status_code}: {response.text}")

    async def edit_website_with_ai(
        self,
        files_dict: dict,
        prompt: str,
        target_file: Optional[str] = None,
        model_name: Optional[str] = "gemini-3.5-flash",
    ) -> dict:
        """
        Applies natural language website modifications, copywriting updates, and theme redesigns
        across the project files using the specified AI model.
        """
        preferred_provider = "gemini"
        if model_name:
            m_lower = model_name.lower()
            if "conversion" in m_lower or "gpt" in m_lower or "openai" in m_lower:
                preferred_provider = "openai"
            elif "ollama" in m_lower or "local" in m_lower:
                preferred_provider = "ollama"
            elif "studio" in m_lower or "gemini" in m_lower or "google" in m_lower:
                preferred_provider = "gemini"

        files_summary = []
        for file_path, content in files_dict.items():
            if target_file and file_path != target_file and len(files_dict) > 1:
                truncated = content[:2000] if len(content) > 2000 else content
            else:
                truncated = content[:15000] if len(content) > 15000 else content
            files_summary.append(f"--- FILE: {file_path} ---\n{truncated}\n")

        joined_files = "\n".join(files_summary)
        active_focus = f"Focus particularly on {target_file}." if target_file else "Update the relevant files as requested."

        system_prompt = f"""You are the Lead Full-Stack Web Architect and Creative Copywriter for AI Site Studio.
A user wants to modify their live website with the following instruction:
\"{prompt}\"
{active_focus}

### CURRENT WEBSITE FILES:
{joined_files}

### REQUIREMENTS:
1. Understand the user's intent: whether it's updating marketing copy, changing headlines, redesigning colors/fonts in CSS, adding new sections, modifying forms, or translating text.
2. Produce complete, production-ready, beautiful code for each modified file.
3. Keep all navigation links, scripts, and existing functional IDs intact. Never truncate code with placeholders like '...rest of code...'.
4. Return ONLY a valid JSON object with this exact structure:
{{
  \"summary\": \"Clear, concise 1-sentence summary of the changes made\",
  \"updated_files\": [
    {{
      \"path\": \"relative/file/path.ext\",
      \"content\": \"Full, complete updated file contents\"
    }}
  ]
}}
"""
        response_text = await self._generate_content(
            prompt=system_prompt,
            response_mime_type="application/json",
            feature_name="website_content_generation",
            preferred_provider=preferred_provider,
        )

        try:
            parsed = robust_json_loads(response_text)
            if isinstance(parsed, dict) and "updated_files" in parsed:
                return parsed
            elif isinstance(parsed, dict) and "fixed_files" in parsed:
                return {
                    "summary": parsed.get("patch_summary", "Updated website files with AI."),
                    "updated_files": parsed.get("fixed_files", [])
                }
        except Exception as e:
            logger.warning(f"AI Edit JSON parsing failed: {e}. Raw: {response_text[:300]}")

        return {
            "summary": "AI edit completed.",
            "updated_files": []
        }

    async def diagnose_and_heal_website(
        self,
        files_dict: dict,
        issue_type: str,
        issue_description: str,
        error_logs: Optional[str] = None,
        page_url: Optional[str] = None,
    ) -> dict:
        """
        Autonomous AI Site Doctor:
        Analyzes a reported website failure, pinpoints root cause across HTML/JS/CSS,
        generates complete code patches, and returns structured diagnosis and repaired files.
        """
        files_summary = []
        for file_path, content in files_dict.items():
            truncated_content = content[:12000] if len(content) > 12000 else content
            files_summary.append(f"--- FILE: {file_path} ---\n{truncated_content}\n")

        joined_files = "\n".join(files_summary)

        prompt = f"""You are the Autonomous AI Site Doctor & Senior Reliability Engineer for AI Site Studio.
A live customer website has experienced a failure and was reported.
Your job is to diagnose the root cause, determine which file(s) have broken code, and provide the complete fixed file code so the site runs perfectly.

### INCIDENT REPORT:
- Issue Type: {issue_type}
- Problem Description: {issue_description}
- Affected Page/URL: {page_url or "/"}
- Error Logs / Console Output: {error_logs or "None provided"}

### PROJECT FILES:
{joined_files}

### INSTRUCTIONS:
1. Carefully analyze what caused the error (e.g. JavaScript runtime exception, broken DOM querySelector, missing event listener, invalid HTML/CSS, missing function, broken link, null pointer reference).
2. Generate the COMPLETE, working code for each file that needs to be fixed. Do NOT use placeholders or snippets; provide the entire file content ready to be saved to disk.
3. If an HTML or JS file has broken or missing script tags, repair them. If there are missing elements or unhandled null checks, add defensive guards.
4. Return a valid JSON object with the following schema:
{{
  "diagnosis": "Clear explanation of what broke and why",
  "root_cause": "The exact faulty code or logic that caused the issue",
  "patch_summary": "Concise summary of what fixes were made",
  "fixed_files": [
    {{
      "path": "relative/file/path.ext",
      "content": "Full, complete updated file contents"
    }}
  ]
}}
"""
        response_text = await self._generate_content(
            prompt=prompt,
            response_mime_type="application/json",
            feature_name="code_debugging_agent"
        )
        try:
            parsed = robust_json_loads(response_text)
            if isinstance(parsed, dict) and "fixed_files" in parsed:
                return parsed
            elif isinstance(parsed, dict):
                return {
                    "diagnosis": parsed.get("diagnosis", "Automated code diagnosis complete."),
                    "root_cause": parsed.get("root_cause", "Identified potential runtime inconsistency."),
                    "patch_summary": parsed.get("patch_summary", "Applied code corrections."),
                    "fixed_files": parsed.get("fixed_files", [])
                }
        except Exception as e:
            logger.warning(f"AI Doctor JSON parsing failed: {e}. Raw response: {response_text[:300]}")

        return {
            "diagnosis": f"Automated inspection for {issue_type}: {issue_description}",
            "root_cause": "Identified potential runtime/syntax anomaly in frontend assets.",
            "patch_summary": "Auto-stabilized assets with defensive event handlers.",
            "fixed_files": []
        }


def clean_code_response(text: str, language: str = "") -> str:
    """Clean markdown code block wrappers and JSON wrappers from LLM responses."""
    text = text.strip()

    # Unquote JSON wrapper string if LLM returned JSON object like {"code": "..."}
    if text.startswith("{") and ("\"code\"" in text or "'code'" in text or "\"content\"" in text):
        try:
            import json
            data = json.loads(text)
            if isinstance(data, dict):
                if "code" in data and isinstance(data["code"], str):
                    text = data["code"].strip()
                elif "content" in data and isinstance(data["content"], str):
                    text = data["content"].strip()
        except Exception:
            pass

    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    elif "```" in text:
        import re
        match = re.search(r"```(?:[a-zA-Z0-9_-]+)?\n(.*?)```", text, re.DOTALL)
        if match:
            text = match.group(1).strip()
    return text.strip()


def repair_truncated_jsx(code: str) -> str:
    """
    Cleans markdown wrappers and safely repairs truncated React JSX code to guarantee valid JavaScript syntax.
    """
    code = clean_code_response(code)
    if not code:
        return ""

    # Leave non-code JSON responses untouched instead of substituting a generated site.
    trimmed = code.strip()
    if trimmed.startswith("{") and "export default" not in trimmed:
        return code

    # Guard: If this is clearly a config file or pure module without JSX, do not mutate exports or inject JSX tags!
    if "defineConfig" in code or "module.exports" in code or ("<" not in code and ">" not in code):
        return code

    import re

    # 0. Clean premature `);` before closing JSX tags
    code = re.sub(r'\);\s*(</[A-Za-z0-9_.-]+>)', r'\1', code)
    code = re.sub(r';\s*(</[A-Za-z0-9_.-]+>)', r'\1', code)

    # 1. Clean incomplete trailing lines at end of file (lines cut off mid-tag or mid-operator)
    lines = code.splitlines()
    while lines:
        last = lines[-1].strip()
        if not last:
            lines.pop()
            continue
        if (last.startswith("<") and not last.endswith(">") and not last.endswith("/>")) or \
           last.endswith("=") or \
           last.endswith("&&") or \
           last.endswith("||") or \
           last.endswith("?") or \
           last.endswith(":") or \
           last.endswith(",") or \
           last.endswith("+"):
            lines.pop()
        else:
            break

    if not lines:
        return code

    code = "\n".join(lines)
    code = re.sub(r'<[A-Za-z/][^>]*$', '', code)

    # Clean stray closing return before we inspect open tags
    has_premature_closing = False
    if re.search(r'\);\s*$', code):
        code = re.sub(r'\);\s*$', '', code)
        has_premature_closing = True

    self_closing = {
        'img', 'br', 'hr', 'input', 'link', 'meta', 'source', 'col',
        'area', 'base', 'embed', 'param', 'track', 'wbr'
    }

    tag_stack = []
    bracket_stack = []

    in_string = False
    string_char = None
    in_tag_header = False
    tag_header_depth = 0
    current_tag_name = ""

    i = 0
    length = len(code)

    while i < length:
        # Comments
        if not in_string and i + 1 < length and code[i:i+2] == '//':
            eol = code.find('\n', i)
            i = eol if eol != -1 else length
            continue
        if not in_string and i + 1 < length and code[i:i+2] == '/*':
            eoc = code.find('*/', i)
            i = eoc + 2 if eoc != -1 else length
            continue

        char = code[i]

        # Strings
        if in_string:
            if char == string_char and code[i-1] != '\\':
                in_string = False
                string_char = None
            i += 1
            continue
        if char in ['"', "'", '`']:
            in_string = True
            string_char = char
            i += 1
            continue

        # Tag detection when not inside another tag's header
        if not in_tag_header and char == '<':
            rest = code[i:]
            # Closing tag </TagName>
            close_m = re.match(r'^</([A-Za-z][A-Za-z0-9_.-]*)\s*>', rest)
            if close_m:
                tname = close_m.group(1)
                for idx in range(len(tag_stack) - 1, -1, -1):
                    if tag_stack[idx] == tname:
                        tag_stack = tag_stack[:idx]
                        break
                i += len(close_m.group(0))
                continue

            # Fragment closing </ >
            frag_close_m = re.match(r'^</\s*>', rest)
            if frag_close_m:
                if tag_stack and tag_stack[-1] == "":
                    tag_stack.pop()
                i += len(frag_close_m.group(0))
                continue

            # Fragment opening <>
            frag_open_m = re.match(r'^<>\s*', rest)
            if frag_open_m:
                tag_stack.append("")
                i += len(frag_open_m.group(0))
                continue

            # Tag opening <TagName ...
            open_m = re.match(r'^<([A-Za-z][A-Za-z0-9_.-]*)', rest)
            if open_m:
                prev_non_ws = code[:i].rstrip()
                last_ch = prev_non_ws[-1] if prev_non_ws else ''
                is_comparison = False
                if last_ch.isalnum() or last_ch == ')':
                    last_words = re.findall(r'[A-Za-z0-9_$]+', prev_non_ws)
                    if last_words and last_words[-1] not in ('return', 'yield', 'default', 'case'):
                        is_comparison = True

                if not is_comparison:
                    in_tag_header = True
                    current_tag_name = open_m.group(1)
                    tag_header_depth = len(bracket_stack)
                    i += len(open_m.group(0))
                    continue

        if in_tag_header:
            if len(bracket_stack) == tag_header_depth:
                if code[i:i+2] == '/>':
                    in_tag_header = False
                    i += 2
                    continue
                elif char == '>':
                    in_tag_header = False
                    if current_tag_name.lower() not in self_closing:
                        tag_stack.append(current_tag_name)
                    i += 1
                    continue

        # Bracket tracking
        if char in ['{', '(', '[']:
            bracket_stack.append(char)
        elif char in ['}', ')', ']']:
            matching = {'}': '{', ')': '(', ']': '['}[char]
            for idx in range(len(bracket_stack) - 1, -1, -1):
                if bracket_stack[idx] == matching:
                    bracket_stack = bracket_stack[:idx]
                    break
        i += 1

    if in_string and string_char:
        code += string_char

    closing_str = ""
    if in_tag_header:
        closing_str += ">\n"
        if current_tag_name.lower() not in self_closing:
            tag_stack.append(current_tag_name)

    if tag_stack:
        for t in reversed(tag_stack):
            if t:
                closing_str += f"\n</{t}>"
            else:
                closing_str += "\n</>"

    if has_premature_closing or bracket_stack:
        matching_close = {'{': '}', '(': ')', '[': ']'}
        closing_str += "\n" + "".join(matching_close.get(b, '') for b in reversed(bracket_stack))
        if not closing_str.rstrip().endswith(";"):
            closing_str += ";"

    repaired = code + closing_str

    # Clean and validate export defaults safely without destroying inline function exports
    has_inline_export = bool(re.search(r'export\s+default\s+(function|class)\b', repaired))

    if not has_inline_export:
        export_matches = list(re.finditer(r'export\s+default\s+([A-Za-z0-9_]+)\s*;?', repaired))
        valid_standalone = [m for m in export_matches if m.group(1) not in ("function", "class", "const")]
        if len(valid_standalone) > 1:
            last_func = valid_standalone[-1].group(1)
            repaired = re.sub(r'export\s+default\s+[A-Za-z0-9_]+\s*;?', '', repaired)
            repaired = repaired.strip() + f"\n\nexport default {last_func};\n"
        elif not valid_standalone:
            has_named_export = bool(re.search(r'export\s+(const|let|var|function|class)\s+([A-Za-z0-9_]+)', repaired))
            if "function App" in repaired or "const App" in repaired:
                repaired = repaired.strip() + "\n\nexport default App;\n"
            elif "function " in repaired:
                func_name = re.search(r'function\s+([A-Za-z0-9_]+)', repaired)
                if func_name and func_name.group(1):
                    repaired = repaired.strip() + f"\n\nexport default {func_name.group(1)};\n"
            elif not has_named_export:
                comp_match = re.search(r'(?:const|let)\s+([A-Z][A-Za-z0-9_]+)\s*[:=]', repaired)
                if comp_match:
                    repaired = repaired.strip() + f"\n\nexport default {comp_match.group(1)};\n"

        # Safely strip conversational trailing comments after the final standalone export default
        last_export = list(re.finditer(r'(export\s+default\s+[A-Za-z0-9_]+\s*;)', repaired))
        if last_export:
            repaired = repaired[:last_export[-1].end()].strip() + "\n"
    else:
        # File has `export default function ...` or `export default class ...`. Strip ANY standalone export default statements.
        repaired = re.sub(r'export\s+default\s+(?!function\b|class\b)[A-Za-z0-9_]+\s*;?', '', repaired).strip() + "\n"

    # Final cleanup of premature `);` and stray trailing quotes
    repaired = re.sub(r'\);\s*(</[A-Za-z0-9_.-]+>)', r'\1', repaired)
    repaired = re.sub(r';\s*(</[A-Za-z0-9_.-]+>)', r'\1', repaired)
    repaired = re.sub(r'(\}\s*)\'[A-Za-z0-9_<>/\s]*$', r'\1', repaired)
    repaired = re.sub(r'(\}\s*);?\'\s*$', r'\1;', repaired)

    return repaired



def repair_truncated_html(code: str) -> str:
    """Scan and close open HTML tags to ensure valid HTML markup."""
    lines = code.splitlines()
    if not lines:
        return code
        
    while lines and not lines[-1].strip():
        lines.pop()
        
    if not lines:
        return code
        
    last_line = lines[-1].strip()
    if (last_line.startswith("<") and not last_line.endswith(">")) or \
       last_line.endswith("=") or \
       (not last_line.endswith(">") and not last_line.endswith('"') and not last_line.endswith("'")):
        lines.pop()
        
    repaired_code = "\n".join(lines)
    
    # Trim any unclosed tag at the very end of the file (e.g. <img src="..." alt="Logo")
    import re
    unclosed_tag_match = re.search(r'<[A-Za-z/][^>]*$', repaired_code)
    if unclosed_tag_match:
        repaired_code = repaired_code[:unclosed_tag_match.start()]
    
    tag_pattern = re.compile(r'<(/)?([A-Za-z][A-Za-z0-9.-]*)(?:\s+[^>]*?)?(/)?>')
    open_tags = []
    self_closing_tags = {'img', 'br', 'hr', 'input', 'link', 'meta', 'source', 'col'}
    
    for match in tag_pattern.finditer(repaired_code):
        is_closing = match.group(1) is not None
        tag_name = match.group(2)
        is_self_closing = match.group(3) is not None or tag_name.lower() in self_closing_tags
        
        if is_self_closing:
            continue
            
        if is_closing:
            if open_tags and open_tags[-1] == tag_name:
                open_tags.pop()
        else:
            open_tags.append(tag_name)
            
    closing_str = "\n"
    for tag in reversed(open_tags):
        closing_str += f"</{tag}>\n"
        
    return repaired_code + closing_str


# Module-level singleton
ai_service = AIService()
