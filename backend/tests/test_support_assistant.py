"""
Tests for the redesigned context-aware Support AI Assistant backend (/api/v1/ai/chat).
"""

from unittest.mock import AsyncMock, patch
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_support_chat_works_for_anonymous_visitors_with_fallback(client: AsyncClient):
    """Visitors without auth should receive fast structured support even if LLM fails."""
    with patch(
        "app.services.ai_service.ai_service._generate_content",
        new=AsyncMock(side_effect=RuntimeError("LLM quota exceeded")),
    ):
        res = await client.post(
            "/api/v1/ai/chat",
            json={
                "message": "How do I connect my custom domain DNS records?",
                "current_path": "/dashboard",
                "page_title": "Dashboard | AI Site Studio",
                "include_audio": False,
            },
        )

    assert res.status_code == 200
    data = res.json()
    assert "reply" in data and len(data["reply"]) > 20
    assert data["category"] == "domains"
    assert data["audio"] is None
    assert any(a["href"].startswith("/dashboard") for a in data["actions"])
    assert len(data["follow_ups"]) >= 1


@pytest.mark.asyncio
async def test_support_chat_uses_llm_structured_json_and_sanitizes_routes(admin_client: AsyncClient):
    """LLM responses are returned with safe internal routes and conversation memory."""
    llm_payload = """{
      "reply": "Updating your storefront slug in Creator Setup immediately replaces and deactivates the previous link.",
      "spoken_summary": "Changing your storefront slug automatically deactivates your old link.",
      "category": "storefront",
      "actions": [
        {"label": "Open Creator Setup", "href": "/creator/setup"},
        {"label": "Unsafe Link", "href": "https://evil.example.com"}
      ],
      "follow_ups": ["Connect Razorpay payouts", "Preview my storefront"]
    }"""

    with patch(
        "app.services.ai_service.ai_service._generate_content",
        new=AsyncMock(return_value=llm_payload),
    ) as mock_gen:
        res = await admin_client.post(
            "/api/v1/ai/chat",
            json={
                "message": "What happens when I rename my storefront link?",
                "history": [
                    {"role": "user", "content": "Hi"},
                    {"role": "assistant", "content": "How can I help?"},
                ],
                "current_path": "/creator/setup",
                "include_audio": False,
            },
        )

    assert res.status_code == 200
    mock_gen.assert_awaited_once()
    data = res.json()
    assert "deactivates" in data["reply"]
    assert data["category"] == "storefront"
    assert [a["href"] for a in data["actions"]] == ["/creator/setup"]
    assert data["follow_ups"] == ["Connect Razorpay payouts", "Preview my storefront"]
    assert data["audio"] is None


@pytest.mark.asyncio
async def test_support_chat_handles_malformed_follow_ups_and_list_payload(client: AsyncClient):
    """Non-list follow_ups or single-item JSON arrays returned by Gemini must never raise 500."""
    llm_payload = """[{
      "reply": "Here are top marketplace templates tailored for your site.",
      "spoken_summary": "Here are top marketplace templates for your site.",
      "category": "marketplace",
      "actions": [{"label": "Browse Marketplace", "href": "/marketplace"}],
      "follow_ups": 123
    }]"""

    with patch(
        "app.services.ai_service.ai_service._generate_content",
        new=AsyncMock(return_value=llm_payload),
    ) as mock_gen:
        res = await client.post(
            "/api/v1/ai/chat",
            json={
                "message": "Recommend a template for me",
                "current_path": "/",
                "include_audio": False,
            },
        )

    assert res.status_code == 200, res.text
    assert mock_gen.call_args.kwargs.get("request_timeout_seconds") == 18.0
    data = res.json()
    assert "marketplace templates" in data["reply"]
    assert data["follow_ups"] == []
    assert data["actions"] == [{"label": "Browse Marketplace", "href": "/marketplace"}]
