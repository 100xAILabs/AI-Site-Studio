import asyncio

from app.services import production_prompt_agent as prompt_module


def test_production_prompt_keeps_visual_identity_guidance(monkeypatch):
    captured = {}

    async def generate(self, request, **kwargs):
        captured["request"] = request
        return "A complete website specification. " * 30

    monkeypatch.setattr(type(prompt_module.ai_service), "_generate_content", generate)
    result = asyncio.run(prompt_module.production_prompt_agent.generate_production_prompt(
        prompt="Company website", category="Business", genre="Company",
        page_structure="multi_page", stack="html-css-js", stack_guidance="HTML",
        profile_guidance="", identity_note="", plan={}, answers={},
        image_urls=[], image_assets=[], provider_order=[],
    ))
    assert "prefers-reduced-motion" in captured["request"]
    assert "editable SVG" in result
    assert "favicon" in result
    assert len(result) <= 60000
