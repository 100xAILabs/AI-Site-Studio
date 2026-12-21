import types
from unittest.mock import AsyncMock

import httpx
import pytest

from app.core.config import Settings
from app.services.ai_service import (
    FEATURE_MODELS,
    _GEMINI_FALLBACK_MODELS,
    _GROQ_FALLBACK_MODELS,
    _OPENROUTER_FREE_FALLBACK_MODELS,
    _gemini_retry_delay_seconds,
    _groq_model_cooldowns,
    _temperature_for_feature,
    ai_service,
)
from app.services.studio_service import AGENTS, ANALYSIS_PROVIDER_ORDER, CODE_PROVIDER_ORDER


def test_all_studio_agents_preserved():
    expected = {
        "planning",
        "production_prompt",
        "design",
        "architect",
        "database",
        "backend",
        "frontend",
        "seo",
        "testing",
        "release_audit",
        "packaging",
    }
    assert expected.issubset(set(AGENTS.keys()))


def test_active_models_and_dead_models_removed():
    fresh = Settings(_env_file=None)
    assert fresh.GEMINI_MODEL == "gemini-3.1-pro-preview"
    assert fresh.OPENROUTER_MODEL == "openrouter/free"
    assert fresh.GROQ_MODEL == "openai/gpt-oss-120b"
    assert fresh.GROQ_FAST_MODEL == "qwen/qwen3.8-27b"
    assert fresh.OLLAMA_MODEL_CODE.startswith("qwen2.5-coder:latest")
    assert fresh.OLLAMA_MODEL_PLANNING == "qwen2.5-coder:latest"
    assert "qwen2.5:7b" in fresh.OLLAMA_MODEL_FALLBACK
    assert "deepseek/deepseek-chat:free" not in fresh.OPENROUTER_MODEL
    assert "llama-3.1-8b-instant" not in _GROQ_FALLBACK_MODELS
    assert _GROQ_FALLBACK_MODELS == ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]
    assert "gemini-3.6-flash" not in _GEMINI_FALLBACK_MODELS
    assert "gemini-3.8-flash" not in _GEMINI_FALLBACK_MODELS
    assert _GEMINI_FALLBACK_MODELS[0] == "gemini-3.1-pro-preview"
    assert _GEMINI_FALLBACK_MODELS.index("gemini-3-flash-preview") < _GEMINI_FALLBACK_MODELS.index("gemini-3.1-flash-lite-preview")
    assert _gemini_retry_delay_seconds("You exceeded your current quota, please check your plan and billing details.") == 3600.0
    assert "openrouter/free" in _OPENROUTER_FREE_FALLBACK_MODELS
    assert "openrouter" in ANALYSIS_PROVIDER_ORDER
    assert "openrouter" in CODE_PROVIDER_ORDER


def test_feature_models_cover_every_agent_and_low_temps():
    for feat in (
        "planning_agent",
        "production_prompt_agent",
        "designer_agent",
        "architect_agent",
        "text_agent",
        "seo_agent",
        "testing_agent",
        "release_audit_agent",
        "packaging_agent",
        "website_frontend_generation",
        "website_backend_generation",
        "website_database_generation",
        "code_debugging_agent",
        "template_code_editor",
    ):
        assert feat in FEATURE_MODELS
        assert FEATURE_MODELS[feat]["gemini"]
        assert FEATURE_MODELS[feat]["groq"]
        assert FEATURE_MODELS[feat]["openrouter"]

    assert _temperature_for_feature("code_debugging_agent", "text/plain") <= 0.25
    assert _temperature_for_feature("planning_agent", "application/json") <= 0.3
    assert _temperature_for_feature("website_frontend_generation", "text/plain") <= 0.35


@pytest.mark.asyncio
async def test_groq_think_strip_and_400_fallback_to_qwen38(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, json=None, headers=None, timeout=None):
            calls.append((json["model"], json.get("temperature"), "response_format" in json))
            if len(calls) == 1:
                return httpx.Response(
                    400,
                    json={"error": {"message": "Failed to validate JSON"}},
                    request=httpx.Request("POST", url),
                )
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {"content": '<think>reasoning trace</think>\n{"ok": true}'},
                            "finish_reason": "stop",
                        }
                    ]
                },
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    used = {}
    out = await ai_service._call_openai_compatible_api(
        prompt="Return JSON",
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key",
        model_name="openai/gpt-oss-120b",
        response_mime_type="application/json",
        provider_label="Groq",
        temperature=0.25,
        on_model_used=lambda m: used.update(model=m),
    )
    assert out == '{"ok": true}'
    assert calls[0][0] == "openai/gpt-oss-120b"
    assert calls[1][0] == "qwen/qwen3.8-27b"
    assert calls[1][1] == 0.25
    assert used["model"] == "qwen/qwen3.8-27b"


@pytest.mark.asyncio
async def test_cline_uses_role_specific_local_model_candidates(monkeypatch):
    from app.core.config import settings as app_settings

    monkeypatch.setattr(app_settings, "OLLAMA_MODEL_PLANNING", "qwen2.5-coder:latest")
    monkeypatch.setattr(app_settings, "OLLAMA_MODEL_CODE", "qwen2.5-coder:7b")
    monkeypatch.setattr(app_settings, "AI_FREE_ONLY", False)

    seen_models = []
    monkeypatch.setattr(ai_service, "_installed_ollama_models", AsyncMock(return_value={"qwen2.5-coder:latest", "qwen2.5-coder:7b"}))

    async def fake_openai_call(**kwargs):
        seen_models.append(kwargs["model_name"])
        return '{"title": "Test"}'

    monkeypatch.setattr(ai_service, "_call_openai_compatible_api", fake_openai_call)

    res = await ai_service._generate_content(
        "Plan a website",
        response_mime_type="application/json",
        feature_name="planning_agent",
        provider_order_override=["cline"],
        max_local_model_attempts=1,
    )
    assert res == '{"title": "Test"}'
    assert seen_models == ["qwen2.5-coder:latest"]


@pytest.mark.asyncio
async def test_groq_higher_to_lower_cooldown_fallback(monkeypatch):
    _groq_model_cooldowns.clear()
    seen_models = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, json=None, headers=None, timeout=None):
            seen_models.append(json["model"])
            if json["model"] == "openai/gpt-oss-120b":
                return httpx.Response(
                    429,
                    headers={"retry-after": "5"},
                    json={"error": {"message": "Rate limit reached"}},
                    request=httpx.Request("POST", url),
                )
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}]},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    out = await ai_service._call_openai_compatible_api(
        prompt="Return JSON",
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key",
        model_name="openai/gpt-oss-120b",
        response_mime_type="application/json",
        provider_label="Groq",
    )
    assert out == '{"ok": true}'
    assert seen_models == ["openai/gpt-oss-120b", "qwen/qwen3.8-27b"]
    # Second request should jump straight to qwen/qwen3.8-27b while 120b cools down.
    assert ai_service.get_model_for_feature("planning_agent", provider="groq") == "qwen/qwen3.8-27b"
    _groq_model_cooldowns.clear()


def test_preview_plan_agent_builds_rich_outline_and_code_context():
    from app.api.v1.routes.preview import (
        _build_compact_project_outline,
        _build_plan_target_code_context,
    )

    files = {
        "index.html": (
            '<!DOCTYPE html><html><head><title>Home</title>'
            '<link rel="stylesheet" href="assets/css/site.css"></head>'
            '<body><header class="header"><nav><a href="index.html">Home</a>'
            '<a href="careers.html">Careers</a></nav></header>'
            '<main><h1>Welcome</h1></main>'
            '<footer class="footer"><div class="footer-grid">Footer</div></footer></body></html>'
        ),
        "careers.html": (
            '<!DOCTYPE html><html><head><title>Careers</title>'
            '<link rel="stylesheet" href="assets/css/careers.css"></head>'
            '<body><header class="header"><nav><a href="index.html">Home</a></nav></header>'
            '<main><h1>Open Roles</h1><button class="btn-primary">Apply Now</button></main></body></html>'
        ),
        "assets/css/careers.css": ":root { --primary: #f94406; } .nav-cta { color: #fff; } .btn-primary { padding: 12px; }",
    }

    outline = _build_compact_project_outline(files)
    assert "css=['assets/css/careers.css']" in outline
    assert "unlinked_buttons=1" in outline
    assert "no_<footer>" in outline
    assert "selectors=['.nav-cta', '.btn-primary']" in outline

    code_ctx, diagnostics = _build_plan_target_code_context(
        prompt_files=files,
        scoped_target_pages=["careers.html"],
        scoped_css=["assets/css/careers.css"],
        html_pages=["careers.html", "index.html"],
    )
    assert "TARGET HTML SNAPSHOT: careers.html" in code_ctx
    assert "CANONICAL REFERENCE CHROME: index.html" in code_ctx
    assert "LINKED CSS: assets/css/careers.css" in code_ctx
    assert any("missing <footer>" in d for d in diagnostics)
    assert any("Apply Now" in d for d in diagnostics)
    assert any("no @media" in d for d in diagnostics)


@pytest.mark.asyncio
async def test_studio_planning_extracts_clean_entities_explicit_pages_and_primary_action(monkeypatch):
    import json
    from app.services.studio_service import (
        _extract_explicit_requested_pages,
        _extract_prompt_details,
        studio_service,
    )
    from app.services.ai_service import AIService

    p1 = "Build a dark cyber portfolio website for Arjun in Bengaluru, email arjun@dev.io, mobile +91 9876543210 with Home, About, Projects, Contact pages"
    f1 = _extract_prompt_details(p1)
    assert f1["name"] == "Arjun"
    assert f1["address"] == "Bengaluru"
    assert f1["contact_email"] == "arjun@dev.io"
    exp1 = [p["filename"] for p in _extract_explicit_requested_pages(p1)]
    assert exp1 == ["index.html", "about.html", "projects.html", "contact.html"]

    p2 = "Build an AI consulting and software company site for Fynbosys in Sacramento CA with About, Services, Products, Clients, Careers, and Contact."
    f2 = _extract_prompt_details(p2)
    assert f2["name"] == "Fynbosys"
    assert f2["address"] == "Sacramento CA"
    exp2 = [p["filename"] for p in _extract_explicit_requested_pages(p2)]
    assert exp2 == ["index.html", "about.html", "services.html", "products.html", "clients.html", "careers.html", "contact.html"]

    async def fake_generate(self, prompt_text, feature_name="planning_agent", **kwargs):
        if feature_name == "designer_agent":
            return json.dumps({"aesthetic_direction": "clean_saas", "primary": "#0A3D62", "accent": "#00A896"})
        # Simulate LLM returning dict primary_action AND dropping products.html + inventing extra pricing.html
        return json.dumps({
            "title": "Fynbosys",
            "summary": "AI consulting & software firm",
            "architecture_type": "multi_page",
            "pages": [
                {"name": "Home", "filename": "index.html", "purpose": "Home", "sections": ["Hero"], "primary_action": {"label": "Read Our Story", "link": "about.html"}},
                {"name": "About", "filename": "about.html", "purpose": "About", "sections": ["Overview"], "primary_action": "Contact Us"},
                {"name": "Services", "filename": "services.html", "purpose": "Services", "sections": ["AI Consulting"], "primary_action": "Explore"},
                {"name": "Clients", "filename": "clients.html", "purpose": "Clients", "sections": ["Industries"], "primary_action": "Talk to Us"},
                {"name": "Careers", "filename": "careers.html", "purpose": "Careers", "sections": ["Roles"], "primary_action": "Apply"},
                {"name": "Contact", "filename": "contact.html", "purpose": "Contact", "sections": ["Form"], "primary_action": "Send"},
                {"name": "Pricing", "filename": "pricing.html", "purpose": "Unasked", "sections": ["Tiers"], "primary_action": "Buy"},
            ],
            "questions": [],
        })

    monkeypatch.setattr(AIService, "_generate_content", fake_generate)
    res = await studio_service.plan(p2, category="Business", genre="consulting", page_structure="multi_page")
    planned_files = [p["filename"] for p in res["pages"]]
    assert planned_files == exp2
    assert res["pages"][0]["primary_action"] == "Read Our Story"


@pytest.mark.asyncio
async def test_groq_qwen_clamps_max_tokens_to_model_limit(monkeypatch):
    seen_payloads = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, json=None, headers=None, timeout=None):
            seen_payloads.append(json)
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "<html></html>"}, "finish_reason": "stop"}]},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    out = await ai_service._call_openai_compatible_api(
        prompt="Generate HTML",
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key",
        model_name="qwen/qwen3.8-27b",
        response_mime_type="text/plain",
        provider_label="Groq",
        max_tokens=24576,
    )
    assert out == "<html></html>"
    assert seen_payloads[0]["max_tokens"] == 16384
