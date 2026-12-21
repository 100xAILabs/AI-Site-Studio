"""Exercise planning through authenticated HTTP requests and persisted archives."""

import io
import json
import uuid
import zipfile
from unittest.mock import AsyncMock

import pytest

from app.core.security import create_access_token
from app.models.category import Category
from app.models.stored_file import StoredFile
from app.models.template import Template, TemplateFramework, TemplateStatus
from app.models.user import User
from app.services.ai_service import AIService


@pytest.fixture
async def planning_project(db):
    owner = User(
        email="planner@example.com", username="planner", role="seller",
        subscription_tier="extreme", ai_credits=50,
        is_active=True, is_email_verified=True,
    )
    category = Category(name="Planning", slug=f"planning-{uuid.uuid4().hex[:8]}")
    db.add_all([owner, category])
    await db.flush()
    files = {
        "index.html": '<html><head><title>Home</title></head><body><h1>Original heading</h1></body></html>',
        "other/index.html": '<html><head><title>Other</title></head><body><h1>Other heading</h1></body></html>',
    }
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as output:
        for name, source in files.items():
            output.writestr(name, source)
    original = archive.getvalue()
    blob = StoredFile(
        storage_key=f"studio-projects/{uuid.uuid4().hex}.zip",
        original_filename="planning.zip", data=original,
        content_type="application/zip", size=len(original),
    )
    db.add(blob)
    await db.flush()
    template = Template(
        title="Planning test", slug=f"planning-{uuid.uuid4().hex[:8]}",
        short_description="Planning test", description="Planning test", price=0,
        category_id=category.id, seller_id=owner.id, framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/test.png", status=TemplateStatus.DRAFT,
        template_origin="custom_draft", is_marketplace=False,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(template)
    await db.commit()
    headers = {"Authorization": f"Bearer {create_access_token(subject=str(owner.id))}"}
    return template, owner, blob, original, headers


def plan_for(filename="index.html"):
    return {
        "summary": "Update the heading copy",
        "design_audit": [],
        "steps": [{"file": filename, "action": "edit", "description": "Replace the heading with Welcome"}],
    }


async def request_plan(client, project):
    template, _, _, _, headers = project
    return await client.post(
        f"/api/v1/preview/live/{template.id}/plan-ai", headers=headers,
        json={"prompt": "Replace the heading with Welcome", "scope": "current_page", "active_page": "index.html"},
    )


async def assert_unchanged(db, project):
    _, owner, blob, original, _ = project
    await db.refresh(owner)
    await db.refresh(blob)
    assert owner.ai_credits == 50
    assert blob.data == original


@pytest.mark.parametrize("invalid", [[], {"summary": "No steps"}, plan_for("missing.html")])
async def test_invalid_plan_retries_with_feedback(client, db, planning_project, monkeypatch, invalid):
    generate = AsyncMock(side_effect=[json.dumps(invalid), json.dumps(plan_for())])
    monkeypatch.setattr(AIService, "_generate_content", generate)
    response = await request_plan(client, planning_project)
    assert response.status_code == 200, response.text
    assert response.json()["plan"]["target_pages"] == ["index.html"]
    assert generate.await_count == 2
    assert "previous plan was invalid" in generate.await_args_list[1].args[0]
    assert all(call.kwargs["feature_name"] == "planning_agent" for call in generate.await_args_list)
    await assert_unchanged(db, planning_project)


@pytest.mark.parametrize("failure", ["invalid", "provider", "timeout"])
async def test_failed_planning_returns_error_without_generic_plan(client, db, planning_project, monkeypatch, failure):
    generate = AsyncMock(return_value=json.dumps({"summary": "Invalid", "steps": []}))
    if failure == "provider":
        generate.side_effect = RuntimeError("Provider unavailable")
    elif failure == "timeout":
        generate.side_effect = TimeoutError("Provider timed out")
    monkeypatch.setattr(AIService, "_generate_content", generate)
    response = await request_plan(client, planning_project)
    assert response.status_code == 502, response.text
    assert "plan" not in response.json()
    assert "No edits were made or credits deducted" in response.json()["detail"]
    assert generate.await_count == 2
    await assert_unchanged(db, planning_project)


async def test_current_page_excludes_identical_sibling_filename(client, db, planning_project, monkeypatch):
    plan = plan_for()
    plan["summary"] = "Update index.html and other/index.html"
    plan["steps"] += plan_for("other/index.html")["steps"]
    generate = AsyncMock(return_value=json.dumps(plan))
    monkeypatch.setattr(AIService, "_generate_content", generate)
    response = await request_plan(client, planning_project)
    assert response.status_code == 200, response.text
    actual = response.json()["plan"]
    assert actual["target_pages"] == ["index.html"]
    assert [s["file"] for s in actual["steps"]] == ["index.html"]
    assert "other/index.html" not in actual["summary"]
    await assert_unchanged(db, planning_project)


async def test_planning_is_free_when_no_edit_credits_remain(client, db, planning_project, monkeypatch):
    _, owner, blob, original, _ = planning_project
    owner.ai_credits = 0
    await db.commit()
    monkeypatch.setattr(AIService, "_generate_content", AsyncMock(return_value=json.dumps(plan_for())))
    response = await request_plan(client, planning_project)
    assert response.status_code == 200, response.text
    assert response.json()["ai_credits"] == 0
    await db.refresh(owner)
    await db.refresh(blob)
    assert owner.ai_credits == 0
    assert blob.data == original


async def test_private_plan_rejects_other_users_before_calling_ai(client, db, planning_project, monkeypatch):
    template, _, _, _, _ = planning_project
    stranger = User(
        email="stranger@example.com", username="stranger", role="seller",
        is_active=True, is_email_verified=True,
    )
    db.add(stranger)
    await db.commit()
    generate = AsyncMock(return_value=json.dumps(plan_for()))
    monkeypatch.setattr(AIService, "_generate_content", generate)
    response = await client.post(
        f"/api/v1/preview/live/{template.id}/plan-ai",
        headers={"Authorization": f"Bearer {create_access_token(subject=str(stranger.id))}"},
        json={"prompt": "Replace the heading with Welcome"},
    )
    assert response.status_code == 403, response.text
    generate.assert_not_awaited()
    await assert_unchanged(db, planning_project)


async def test_spa_planning_uses_component_source(client, db, planning_project, monkeypatch):
    _, _, blob, _, _ = planning_project
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("index.html", '<html><head></head><body><div id="root"></div><script type="module" src="/src/main.jsx"></script></body></html>')
        output.writestr("src/main.jsx", "import App from './App';")
        output.writestr("src/App.jsx", 'export default function App() { return <h1 className="welcome-title">Original heading</h1>; }')
    blob.data = archive.getvalue()
    blob.size = len(blob.data)
    await db.commit()
    generate = AsyncMock(return_value=json.dumps(plan_for("src/App.jsx")))
    monkeypatch.setattr(AIService, "_generate_content", generate)
    response = await request_plan(client, planning_project)
    assert response.status_code == 200, response.text
    actual = response.json()["plan"]
    assert actual["steps"][0]["file"] == "src/App.jsx"
    assert "welcome-title" in generate.await_args.args[0]
    assert "COMPONENT / SCRIPT SOURCE: src/App.jsx" in generate.await_args.args[0]
    await assert_unchanged(db, (*planning_project[:3], archive.getvalue(), planning_project[4]))
