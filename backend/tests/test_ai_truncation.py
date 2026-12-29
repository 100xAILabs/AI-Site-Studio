import pytest

from app.services.ai_service import AIService
from app.services.studio_service import _enforce_single_page_navigation, _site_reference_issues


class _Response:
    status_code = 200

    def json(self):
        return {
            "candidates": [{
                "content": {"parts": [{"text": '{"partial":'}]},
                "finishReason": "MAX_TOKENS",
            }]
        }


class _Client:
    def __init__(self, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, *args, **kwargs):
        return _Response()


@pytest.mark.asyncio
async def test_gemini_max_tokens_is_not_returned_as_success(monkeypatch):
    import sys
    import httpx

    ai_mod = sys.modules.get("app.services.ai_service")
    if not ai_mod or not hasattr(ai_mod, "_GEMINI_FALLBACK_MODELS"):
        import importlib
        ai_mod = importlib.import_module("app.services.ai_service")

    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    monkeypatch.setattr(AIService, "_gemini_api_keys", staticmethod(lambda: ["test-key"]))
    if hasattr(ai_mod, "_GEMINI_FALLBACK_MODELS"):
        monkeypatch.setattr(ai_mod, "_GEMINI_FALLBACK_MODELS", [])
    if hasattr(ai_mod, "_gemini_model_cooldowns"):
        monkeypatch.setattr(ai_mod, "_gemini_model_cooldowns", {})

    result = await AIService()._call_gemini_api("prompt", "test-model", "application/json")

    assert result is None


@pytest.mark.asyncio
async def test_gemini_fallbacks_share_one_timeout_budget(monkeypatch):
    import asyncio
    import importlib
    from types import SimpleNamespace
    import httpx

    ai_mod = importlib.import_module("app.services.ai_service")
    clock = [0.0]
    budgets = []
    requests = []

    class SlowClient(_Client):
        async def post(self, url, **kwargs):
            requests.append(url)
            clock[0] += 9.0
            raise httpx.ReadTimeout("Simulated provider timeout")

    async def record_budget(awaitable, timeout):
        budgets.append(timeout)
        return await awaitable

    monkeypatch.setattr(httpx, "AsyncClient", SlowClient)
    monkeypatch.setattr(asyncio, "wait_for", record_budget)
    monkeypatch.setattr(ai_mod, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(AIService, "_gemini_api_keys", staticmethod(lambda: ["test-key"]))
    monkeypatch.setattr(ai_mod, "_GEMINI_FALLBACK_MODELS", ["fallback-one", "fallback-two"])
    monkeypatch.setattr(ai_mod, "_gemini_model_cooldowns", {})
    result = await AIService()._call_gemini_api(
        "prompt", "test-model", "application/json", request_timeout_seconds=10,
    )
    assert result is None
    assert len(budgets) == 2
    assert 5.0 <= budgets[0] < 10.0  # Sliced so the first hung model cannot starve fallbacks.
    assert budgets[1] == 1.0  # Shared 10s deadline still respected (no fresh budget reset).
    assert len(requests) == 2  # No fresh ten-second timeout for a third model.


def test_single_page_links_become_matching_section_anchors():
    pages = {
        "index.html": '''<html><body><nav><a href="about.html">About</a>
        <a href="projects.html">Selected Projects</a><a href="contact.html">Contact</a></nav>
        <main><section><h2>About Me</h2></section><section><h2>Selected Projects</h2></section>
        <section><h2>Contact</h2></section></main></body></html>'''
    }

    result = _enforce_single_page_navigation(pages)

    assert 'href="#about"' in result["index.html"]
    assert 'href="#projects"' in result["index.html"]
    assert 'href="#contact"' in result["index.html"]
    assert not _site_reference_issues(result, set())


@pytest.mark.asyncio
async def test_groq_429_without_retry_after_and_413_tpm_rotate_cleanly(monkeypatch):
    import importlib
    import httpx

    ai_mod = importlib.import_module("app.services.ai_service")
    calls = []

    class FakeResp:
        def __init__(self, status_code, body, headers=None):
            self.status_code = status_code
            self._body = body
            self.headers = headers or {}
            self.text = str(body)

        def json(self):
            return self._body

    class FakeGroqClient(_Client):
        async def post(self, url, json=None, **kwargs):
            calls.append((json["model"], json.get("max_tokens")))
            if len(calls) == 1:
                # 429 WITHOUT retry-after or "try again in Xs" must rotate immediately!
                return FakeResp(429, {"error": {"message": "Rate limit exceeded"}})
            if len(calls) == 2:
                # 413 TPM limit must shrink max_tokens on next model!
                return FakeResp(413, {"error": {"message": "Request too large for TPM"}})
            return FakeResp(200, {"choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}]})

    monkeypatch.setattr(httpx, "AsyncClient", FakeGroqClient)
    monkeypatch.setattr(ai_mod, "_groq_model_cooldowns", {})
    monkeypatch.setattr(ai_mod, "_GROQ_FALLBACK_MODELS", ["m1", "m2", "m3"])

    used = {}
    out = await AIService()._call_openai_compatible_api(
        prompt="hello",
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key",
        model_name="m1",
        response_mime_type="application/json",
        provider_label="Groq",
        max_tokens=24576,
        on_model_used=lambda m: used.update(model=m),
    )
    assert out == '{"ok": true}'
    assert used["model"] == "m3"
    assert [c[0] for c in calls] == ["m1", "m2", "m3"]
    assert calls[2][1] <= 8192  # Shrunk cleanly after 413 TPM error


@pytest.mark.asyncio
async def test_openrouter_400_switches_model_without_wasting_retry(monkeypatch):
    import importlib
    import httpx

    ai_mod = importlib.import_module("app.services.ai_service")
    calls = []

    class FakeResp:
        def __init__(self, status_code, body):
            self.status_code = status_code
            self._body = body
            self.headers = {}
            self.text = str(body)

        def json(self):
            return self._body

    class FakeORClient(_Client):
        async def post(self, url, json=None, **kwargs):
            calls.append((json["model"], "response_format" in json))
            if json["model"] == "or-bad":
                return FakeResp(400, {"error": {"message": "Model unsupported"}})
            return FakeResp(200, {"choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}]})

    monkeypatch.setattr(httpx, "AsyncClient", FakeORClient)
    monkeypatch.setattr(ai_mod, "_openrouter_model_cooldowns", {})
    monkeypatch.setattr(ai_mod, "_OPENROUTER_FREE_FALLBACK_MODELS", ["or-bad", "or-good"])

    out = await AIService()._call_openai_compatible_api(
        prompt="hello",
        base_url="https://openrouter.ai/api/v1",
        api_key="test-key",
        model_name="or-bad",
        response_mime_type="application/json",
        provider_label="OpenRouter",
    )
    assert out == '{"ok": true}'
    assert calls[-1][0] == "or-good"
    assert ai_mod._openrouter_model_cooldowns.get("or-bad", 0) > 0

