"""Regression coverage for targeted edits, private copies and dashboard demo capabilities."""
import io
import tempfile
import uuid
import zipfile

import pytest
from sqlalchemy import select

from app.core.local_project_manager import local_project_manager
from app.core.security import create_access_token
from app.models.category import Category
from app.models.stored_file import StoredFile
from app.models.template import Template, TemplateStatus, TemplateFramework
from app.models.user import User
from app.services.preview_styles import edit_styles, preview_styles


HTML = '<html><head><title>Tea House</title></head><body><button>Explore Menu</button></body></html>'
PROMPT = "change all pages button color to black and make this as a dark theme"


def test_scoped_color_does_not_change_other_content():
    files = {"index.html": HTML, "menu.html": HTML, "watermark-license.html": HTML}
    paths, _ = edit_styles(files, "change this page button color to balck", "menu.html")
    assert paths == {"menu.html"}
    assert "background:#000000" in files["menu.html"]
    assert "color-scheme" not in files["menu.html"]
    assert files["index.html"] == HTML
    paths, _ = edit_styles(files, PROMPT, "index.html")
    assert paths == {"index.html", "menu.html"}
    for path in paths:
        assert "Explore Menu" in files[path]
        assert "color-scheme: dark" in files[path]
        assert files[path].count('id="studio-edit-buttons"') == 1
    assert not edit_styles(files, PROMPT, None)[0]
    assert files["watermark-license.html"] == HTML
    background = {"index.html": HTML}
    assert edit_styles(background, "please change the background color to black", None)[0]
    assert "background-color:#000000" in background["index.html"]
    assert "studio-edit-buttons" not in background["index.html"]
    assert edit_styles(files, "make the header button black and change the title to Dawn", None) is None


@pytest.mark.parametrize("status", [TemplateStatus.DRAFT, TemplateStatus.PUBLISHED])
async def test_private_edits_and_demo(client, db, tmp_path, monkeypatch, status):
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    from app.services.ai_service import AIService

    async def no_ai(*a, **kw):
        pytest.fail("Style commands should not invoke a model")

    monkeypatch.setattr(AIService, "_generate_content", no_ai)
    seller = User(email="editor@example.com", username="editor", role="seller",
                  subscription_tier="extreme", ai_credits=100, is_active=True, is_email_verified=True)
    buyer = User(email="other@example.com", username="other", role="buyer",
                 is_active=True, is_email_verified=True)
    category = Category(name="Studio", slug="studio-editor")
    buf = io.BytesIO()
    jsx = "export default function App(){return <button>Explore Menu</button>}"
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("frontend/index.html", HTML)
        z.writestr("frontend/src/App.jsx", jsx)
        z.writestr("frontend/src/index.css", "button {background:maroon}")
    blob = StoredFile(storage_key="studio-projects/demo.zip", original_filename="demo.zip",
                      data=buf.getvalue(), content_type="application/zip", size=len(buf.getvalue()))
    db.add_all([seller, buyer, category, blob])
    await db.flush()
    url = f"/api/v1/files/{blob.id}"
    root = Template(title="Tea House", slug="tea-house", description="Demo", short_description="Demo",
                    category_id=category.id, seller_id=seller.id, framework=TemplateFramework.REACT,
                    thumbnail_url="https://example.com/test.png", status=status, price=10,
                    template_origin="studio" if status == TemplateStatus.DRAFT else "marketplace",
                    is_marketplace=status == TemplateStatus.PUBLISHED, tags=["ai-generated", "studio-project"],
                    download_assets={"zip": url})
    db.add(root)
    await db.commit()
    headers = {"Authorization": "Bearer " + create_access_token(subject=str(seller.id))}
    other = {"Authorization": "Bearer " + create_access_token(subject=str(buyer.id))}
    endpoint = f"/api/v1/preview/live/{root.id}/edit-ai"
    ambiguous = await client.post(endpoint, headers=headers, json={"prompt": "hey change its color to black"})
    assert ambiguous.status_code == 200, ambiguous.text
    assert ambiguous.json()["status"] == "warning"
    assert seller.ai_credits == 100
    edit = await client.post(endpoint, headers=headers, json={"prompt": PROMPT, "active_page": "App.jsx"})
    assert edit.status_code == 200, edit.text
    result = edit.json()
    assert result["changed_files"] == ["frontend/index.html"]
    draft = await db.get(Template, uuid.UUID(result["template_id"]))
    assert draft.forked_from_template_id == root.id and draft.seller_id == seller.id
    assert draft.template_origin == "custom_draft" and not draft.is_marketplace
    assert draft.status == TemplateStatus.DRAFT
    assert draft.download_assets["zip"] != url
    assert root.download_assets["zip"] == url and blob.data == buf.getvalue()
    new_blob = await db.get(StoredFile, uuid.UUID(draft.download_assets["zip"].split("/")[-1]))
    with zipfile.ZipFile(io.BytesIO(new_blob.data)) as z:
        assert z.read("frontend/src/App.jsx").decode() == jsx
        css = preview_styles(z.read("frontend/index.html").decode())
        assert "background:#000000" in css and "color-scheme: dark" in css
    again = await client.post(endpoint, headers=headers, json={"prompt": PROMPT})
    assert again.json()["status"] == "warning"
    assert seller.ai_credits == result["ai_credits"]
    assert len((await db.scalars(select(Template))).all()) == 2

    demo = "/api/v1/preview/demo/session/start"
    for template in (root, draft):
        res = await client.post(demo, headers=headers, json={"template_id": str(template.id)})
        assert res.status_code == 200, res.text
        assert res.json()["unlimited"]
        assert f"{template.id}~" in res.json()["preview_url"]
        if template == draft:
            live = await client.get(res.json()["preview_url"])
            assert live.status_code == 200, live.text[:300]
            assert "background:#000000" in live.text and "color-scheme: dark" in live.text
        await client.post("/api/v1/preview/demo/session/end", json={"session_token": res.json()["session_token"]})
    assert (await client.post(demo, headers=other, json={"template_id": str(draft.id)})).status_code == 404
    assert (await client.post(f"/api/v1/preview/live/{draft.id}/access", headers=other)).status_code == 404
    assert (await client.get(f"/api/v1/preview/live/{draft.id}/")).status_code == 403
    edited_blob = new_blob.data
    theme = await client.post(f"/api/v1/preview/live/{root.id}/apply-theme-color", headers=headers,
                              json={"primary_color": "#000000"})
    assert theme.status_code == 200, theme.text
    assert theme.json()["draft_id"] == str(draft.id)
    assert new_blob.data == edited_blob and blob.data == buf.getvalue()
    assert root.download_assets["zip"] == url
    assert draft.download_assets["zip"] != f"/api/v1/files/{new_blob.id}"


def test_old_plan_pause_migration_only_restores_marketplace(monkeypatch):
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path
    from sqlalchemy import create_engine, text
    from app.services.entitlement_service import EXTREME_PAUSE_REASON

    migration = Path(__file__).parents[1] / "alembic/versions/e38dc7b101aa_reopen_paused_marketplace_listings.py"
    spec = spec_from_file_location("restore_listings", migration)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    with create_engine("sqlite://").begin() as conn:
        conn.execute(text("""CREATE TABLE templates (id INTEGER, is_marketplace BOOLEAN,
                          is_deleted BOOLEAN, status TEXT, rejection_reason TEXT,
                          forked_from_template_id INTEGER, template_origin TEXT)"""))
        conn.execute(text("""INSERT INTO templates VALUES
                         (1,1,0,'SUSPENDED',:reason,NULL,'marketplace'),
                         (2,1,0,'SUSPENDED','Manual suspension',NULL,'marketplace'),
                         (3,0,0,'SUSPENDED',:reason,NULL,'marketplace'),
                         (4,1,0,'SUSPENDED',:reason,1,'custom_draft'),
                         (5,1,1,'SUSPENDED',:reason,NULL,'marketplace')"""), {"reason": EXTREME_PAUSE_REASON})
        monkeypatch.setattr(module.op, "execute", conn.execute)
        module.upgrade()
        module.upgrade()
        assert conn.execute(text("SELECT id FROM templates WHERE status='PUBLISHED'")).scalars().all() == [1]


@pytest.mark.asyncio
async def test_edit_manual_incremental_patch_and_autosave(client, db, tmp_path, monkeypatch):
    """Verify edit-manual patches only updated files, keeps untouched assets, and skips heavy rev/thumb on autosave."""
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    local_project_manager.base_dir.mkdir(parents=True, exist_ok=True)
    temp_dir = tmp_path / "temp_manual"
    temp_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(tempfile, "tempdir", str(temp_dir))

    html_orig = '<html><body><h1>Alpha Studio</h1><p>Original tagline</p><img src="/assets/pic.png" /></body></html>'
    img_bytes = b"\x89PNG\r\n\x1a\nfakepngpayload"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("index.html", html_orig)
        zf.writestr("assets/pic.png", img_bytes)

    seller = User(
        email="manual-fast@example.com",
        username="manualfast",
        role="seller",
        subscription_tier="extreme",
        ai_credits=100,
        is_active=True,
        is_email_verified=True,
    )
    cat = Category(name="FastSave", slug="fast-save")
    blob = StoredFile(
        storage_key="tests/manual-fast.zip",
        original_filename="manual-fast.zip",
        data=buf.getvalue(),
        content_type="application/zip",
        size=len(buf.getvalue()),
    )
    db.add_all([seller, cat, blob])
    await db.flush()

    slug = f"alpha-studio-{uuid.uuid4().hex[:6]}"
    tmpl = Template(
        title="Alpha Studio",
        slug=slug,
        description="Fast save test",
        short_description="Fast save",
        category_id=cat.id,
        seller_id=seller.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.DRAFT,
        price=0,
        template_origin="custom_draft",
        is_marketplace=False,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(tmpl)
    await db.commit()

    # Materialize initial project directory with untouched asset in before_edit/ and latest/
    local_project_manager.save_initial_project(
        tmpl.id,
        slug,
        {"index.html": html_orig, "assets/pic.png": img_bytes},
        title=tmpl.title,
    )
    headers = {"Authorization": f"Bearer {create_access_token(subject=str(seller.id))}"}

    # 1. Auto-save updates latest/ & preview_dir & ZIP without creating extra revision folders
    r_auto = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/edit-manual",
        headers=headers,
        json={
            "business_name": "Beta Brand",
            "primary_color": "#111111",
            "secondary_color": "#222222",
            "page": "index.html",
            "is_auto_save": True,
        },
    )
    assert r_auto.status_code == 200, r_auto.text
    proj_dir = local_project_manager._resolve_project_dir(slug)
    assert "Beta Brand" in (proj_dir / "latest" / "index.html").read_text(encoding="utf-8")
    assert "Alpha Studio" in (proj_dir / "before_edit" / "index.html").read_text(encoding="utf-8")
    assert not (proj_dir / "revisions").exists() or len(list((proj_dir / "revisions").iterdir())) == 0

    # Put a sentinel untouched file in preview_dir to prove subsequent save does NOT wipe preview_dir
    preview_dir = temp_dir / "ai_site_studio" / "live_previews" / str(tmpl.id)
    sentinel = preview_dir / "assets" / "pic.png"
    assert sentinel.read_bytes() == img_bytes
    mtime_before = sentinel.stat().st_mtime_ns

    # 2. Explicit save writes a sparse revision containing only updated files, never touching pic.png
    r_save = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/edit-manual",
        headers=headers,
        json={
            "business_name": "Gamma Studio",
            "primary_color": "#111111",
            "secondary_color": "#222222",
            "page": "index.html",
            "is_auto_save": False,
        },
    )
    assert r_save.status_code == 200, r_save.text
    assert sentinel.stat().st_mtime_ns == mtime_before
    assert "Gamma Studio" in (preview_dir / "index.html").read_text(encoding="utf-8")
    revs = list((proj_dir / "revisions").iterdir())
    assert len(revs) == 1
    assert (revs[0] / "index.html").exists()
    assert not (revs[0] / "assets" / "pic.png").exists()

