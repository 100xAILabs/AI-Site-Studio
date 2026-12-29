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
    assert draft.download_assets["zip"] == url
    assert draft.download_assets["_draft_files"]
    assert root.download_assets["zip"] == url and blob.data == buf.getvalue()
    new_blob = await db.get(StoredFile, uuid.UUID(draft.download_assets["zip"].split("/")[-1]))
    from app.services.editor_drafts import export_archive
    with zipfile.ZipFile(io.BytesIO(await export_archive(db, draft))) as z:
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
    assert draft.download_assets["zip"] == f"/api/v1/files/{new_blob.id}"
    assert draft.download_assets["_draft_files"]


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


async def test_manual_save_does_not_hang_on_whitespace_heavy_html(client, db, tmp_path, monkeypatch):
    """Regression: multi-word page_edits on HTML with deep indentation must not trigger regex ReDoS or freeze."""
    import time

    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    (tmp_path / "tmp").mkdir(parents=True, exist_ok=True)

    seller = User(
        email="redos-guard@example.com",
        username="redosguard",
        role="seller",
        subscription_tier="extreme",
        ai_credits=50,
        is_active=True,
        is_email_verified=True,
    )
    cat = Category(name="Corporate", slug=f"corp-{uuid.uuid4().hex[:6]}")
    db.add_all([seller, cat])
    await db.flush()

    heavy_spaces = " " * 45
    html_heavy = (
        f"<!DOCTYPE html><html><body>"
        f"<header><a class='brand-logo'>Fynbosys</a></header>"
        f"<section id='story'><h2>Architecting{heavy_spaces}Solutions</h2>"
        f"<p><strong>Fynbosys</strong> is a premier software{heavy_spaces}consulting firm.</p>"
        f"</section></body></html>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("index.html", html_heavy)
    blob = StoredFile(
        storage_key=f"studio-projects/{uuid.uuid4().hex}.zip",
        original_filename="heavy.zip",
        data=buf.getvalue(),
        content_type="application/zip",
        size=len(buf.getvalue()),
    )
    db.add(blob)
    await db.flush()

    tmpl = Template(
        title="Fynbosys Corporate Website",
        slug=f"fynbosys-{uuid.uuid4().hex[:6]}",
        short_description="Corp",
        description="Corp",
        price=10,
        category_id=cat.id,
        seller_id=seller.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.DRAFT,
        template_origin="custom_draft",
        is_marketplace=False,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(tmpl)
    await db.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(seller.id))}"}
    t0 = time.monotonic()
    resp = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/edit-manual",
        headers=headers,
        json={
            "business_name": "Fynbosys Global",
            "page": "index.html",
            "page_edits": {
                "story": {
                    "title": "Architecting Modern Solutions",
                    "description": "Updated company story",
                    "textItems": [
                        {
                            "originalText": "Fynbosys is a premier software consulting firm unmatched anywhere",
                            "text": "Updated firm text",
                        }
                    ],
                }
            },
            "is_auto_save": False,
        },
    )
    elapsed = time.monotonic() - t0
    assert resp.status_code == 200, resp.text
    assert elapsed < 3.0, f"edit-manual took too long ({elapsed:.2f}s), possible ReDoS or blocking!"


async def test_manual_save_updates_long_subpage_paragraphs_and_flattened_preview_dir(client, db, tmp_path, monkeypatch):
    """Regression: >40-word paragraphs with inline tags, HTML entities, and flattened wrapper preview_dirs must persist & render edited."""
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    (tmp_path / "tmp").mkdir(parents=True, exist_ok=True)

    seller = User(
        email="subpage-editor@example.com",
        username="subpageeditor",
        role="seller",
        subscription_tier="extreme",
        ai_credits=50,
        is_active=True,
        is_email_verified=True,
    )
    cat = Category(name="Corporate", slug=f"corp-{uuid.uuid4().hex[:6]}")
    db.add_all([seller, cat])
    await db.flush()

    long_para_words = (
        "<strong>Fynbosys</strong> is a premier software development &amp; technology consulting firm "
        "headquartered in Sacramento, California. Established to bridge the gap between complex software "
        "design and real-world execution, we partner with enterprise leaders and government agencies to build "
        "resilient, scalable, secure digital platforms across cloud &amp; hybrid ecosystems worldwide today."
    )
    about_html = (
        "<!DOCTYPE html><html><body>"
        "<header><nav><a class='brand-logo'>Fynbosys</a><a href='index.html'>Home</a><a href='about.html'>About</a></nav></header>"
        "<section class='story-section'>"
        "<h2 class='section-title'>Architecting High-Performance Technology Solutions</h2>"
        f"<p>{long_para_words}</p>"
        "</section></body></html>"
    )
    index_html = "<!DOCTYPE html><html><body><header><nav><a class='brand-logo'>Fynbosys</a></nav></header><section class='hero'><h1>Home</h1></section></body></html>"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("site-wrapper/index.html", index_html)
        z.writestr("site-wrapper/about.html", about_html)

    blob = StoredFile(
        storage_key=f"studio-projects/{uuid.uuid4().hex}.zip",
        original_filename="wrapped.zip",
        data=buf.getvalue(),
        content_type="application/zip",
        size=len(buf.getvalue()),
    )
    db.add(blob)
    await db.flush()

    tmpl = Template(
        title="Fynbosys Corporate Website",
        slug=f"fynbosys-sub-{uuid.uuid4().hex[:6]}",
        short_description="Corp",
        description="Corp",
        price=10,
        category_id=cat.id,
        seller_id=seller.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.DRAFT,
        template_origin="custom_draft",
        is_marketplace=False,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(tmpl)
    await db.commit()

    # Simulate serve_live_preview flattening the single wrapper folder into preview_dir root
    preview_dir = tmp_path / "tmp" / "ai_site_studio" / "live_previews" / str(tmpl.id)
    preview_dir.mkdir(parents=True, exist_ok=True)
    (preview_dir / "index.html").write_text(index_html, encoding="utf-8")
    (preview_dir / "about.html").write_text(about_html, encoding="utf-8")

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(seller.id))}"}
    new_subtitle = "Fynbosys builds custom enterprise cloud platforms and secure digital products."
    resp = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/edit-manual",
        headers=headers,
        json={
            "page": "about.html",
            "page_edits": {
                "story-section": {
                    "title": "Architecting High-Performance Technology Solution",
                    "subtitle": new_subtitle,
                    "_baseline": {
                        "title": "Architecting High-Performance Technology Solutions",
                        "subtitle": (
                            "Fynbosys is a premier software development & technology consulting firm "
                            "headquartered in Sacramento, California. Established to bridge the gap between complex software "
                            "design and real-world execution, we partner with enterprise leaders and government agencies to build "
                            "resilient, scalable, secure digital platforms across cloud & hybrid ecosystems worldwide today."
                        ),
                    },
                }
            },
            "is_auto_save": False,
        },
    )
    assert resp.status_code == 200, resp.text

    # Flattened preview_dir/about.html must be patched (not written only into a new site-wrapper subfolder)
    saved_about = (preview_dir / "about.html").read_text(encoding="utf-8")
    assert "Architecting High-Performance Technology Solution<" in saved_about
    assert new_subtitle in saved_about

    # Served live preview endpoint for about.html must return the updated text and no-store cache headers
    live_res = await client.get(f"/api/v1/preview/live/{tmpl.id}/about.html", headers=headers)
    assert live_res.status_code == 200, live_res.text
    assert new_subtitle in live_res.text
    assert "no-store" in (live_res.headers.get("cache-control") or "").lower()


async def test_fork_fresh_copy_and_per_tag_class_color_save(client, db, tmp_path, monkeypatch):
    """Verify fork-draft?fresh=1 creates a new isolated copy and per-tag/class colors extract, save, and reload."""
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    (tmp_path / "tmp").mkdir(parents=True, exist_ok=True)

    seller = User(
        email="tag-editor@example.com",
        username="tageditor",
        role="seller",
        subscription_tier="extreme",
        ai_credits=50,
        is_active=True,
        is_email_verified=True,
    )
    cat = Category(name="Portfolio", slug=f"port-{uuid.uuid4().hex[:6]}")
    db.add_all([seller, cat])
    await db.flush()

    index_html = (
        "<!DOCTYPE html><html><head><title>BrandX</title></head><body>"
        "<section class='story-section'>"
        "<span class='section-tag'>Who We Are</span>"
        "<h2 class='section-title hero-heading'>Build Fast</h2>"
        "<p class='lead-copy'>Original copy text</p>"
        "</section></body></html>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("index.html", index_html)
    blob = StoredFile(
        storage_key=f"studio-projects/{uuid.uuid4().hex}.zip",
        original_filename="site.zip",
        data=buf.getvalue(),
        content_type="application/zip",
        size=len(buf.getvalue()),
    )
    db.add(blob)
    await db.flush()

    root_tmpl = Template(
        title="BrandX Studio",
        slug=f"brandx-{uuid.uuid4().hex[:6]}",
        short_description="BrandX",
        description="BrandX",
        price=0,
        is_free=True,
        category_id=cat.id,
        seller_id=seller.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.PUBLISHED,
        template_origin="studio",
        is_marketplace=True,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(root_tmpl)
    await db.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(seller.id))}"}
    f1 = await client.post(f"/api/v1/preview/live/{root_tmpl.id}/fork-draft?fresh=1", headers=headers)
    f2 = await client.post(f"/api/v1/preview/live/{root_tmpl.id}/fork-draft?fresh=1", headers=headers)
    assert f1.status_code == 200 and f2.status_code == 200
    d1 = f1.json()["draft_id"]
    d2 = f2.json()["draft_id"]
    assert d1 != str(root_tmpl.id) and d2 != str(root_tmpl.id) and d1 != d2

    ext = await client.get(f"/api/v1/preview/live/{d1}/extracted-data", headers=headers)
    assert ext.status_code == 200, ext.text
    story = ext.json()["sections"]["story-section"]
    tag_els = story["tagElements"]
    h2_el = next(el for el in tag_els if el["tag"] == "h2" and "section-title" in el["classes"])
    assert h2_el["classes"] == ["section-title", "hero-heading"]

    edited_els = [
        {**el, "color": "#ff6b2b", "bgColor": "#111827", "text": "Build Even Faster"}
        if el["id"] == h2_el["id"] else el
        for el in tag_els
    ]
    save_res = await client.post(
        f"/api/v1/preview/live/{d1}/edit-manual",
        headers=headers,
        json={
            "page": "index.html",
            "page_edits": {
                "story-section": {
                    "tagElements": edited_els,
                }
            },
            "is_auto_save": False,
        },
    )
    assert save_res.status_code == 200, save_res.text

    live_html = (await client.get(f"/api/v1/preview/live/{d1}/index.html", headers=headers)).text
    assert "Build Even Faster" in live_html
    assert "#ff6b2b !important" in live_html
    assert "#111827 !important" in live_html

    ext_after = await client.get(f"/api/v1/preview/live/{d1}/extracted-data", headers=headers)
    h2_after = next(el for el in ext_after.json()["sections"]["story-section"]["tagElements"] if el["tag"] == "h2")
    assert h2_after.get("color") == "#ff6b2b"
    assert h2_after.get("bgColor") == "#111827"


async def test_hero_headline_color_persists_on_about_hero_and_extracted_data(client, db, tmp_path, monkeypatch):
    """Regression: saving hero headlineColor on a page using <section class='about-hero'> must emit a matching :is(...) CSS rule and restore the saved color on refresh."""
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    (tmp_path / "tmp").mkdir(parents=True, exist_ok=True)

    seller = User(
        email="herocolor@example.com",
        username="herocolor",
        role="seller",
        subscription_tier="extreme",
        ai_credits=50,
        is_active=True,
        is_email_verified=True,
    )
    cat = Category(name="Corporate", slug=f"corp-{uuid.uuid4().hex[:6]}")
    db.add_all([seller, cat])
    await db.flush()

    about_html = (
        "<!DOCTYPE html><html><head><title>About</title></head><body>"
        "<section class='about-hero'>"
        "<span class='section-tag'>Enterprise Excellence</span>"
        "<h1 class='hero-title'>Developing the Future of Enterprise Technology</h1>"
        "<p class='hero-subtitle'>Trusted engineering consulting.</p>"
        "</section></body></html>"
    )
    index_html = "<!DOCTYPE html><html><head><title>Home</title></head><body><section class='hero'><h1>Home</h1></section></body></html>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("index.html", index_html)
        z.writestr("about.html", about_html)
    blob = StoredFile(
        storage_key=f"studio-projects/{uuid.uuid4().hex}.zip",
        original_filename="hero-color.zip",
        data=buf.getvalue(),
        content_type="application/zip",
        size=len(buf.getvalue()),
    )
    db.add(blob)
    await db.flush()

    tmpl = Template(
        title="Fynbosys Hero Color",
        slug=f"fyn-hero-{uuid.uuid4().hex[:6]}",
        short_description="Corp",
        description="Corp",
        price=10,
        category_id=cat.id,
        seller_id=seller.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.DRAFT,
        template_origin="custom_draft",
        is_marketplace=False,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(tmpl)
    await db.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(seller.id))}"}
    res = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/edit-manual",
        headers=headers,
        json={
            "page": "about.html",
            "page_edits": {
                "hero": {
                    "headline": "Developing the Future of Enterprise Technology",
                    "headlineColor": "#FFFFFF",
                    "titleColor": "#FFFFFF",
                }
            },
            "is_auto_save": False,
        },
    )
    assert res.status_code == 200, res.text

    live_about = await client.get(f"/api/v1/preview/live/{tmpl.id}/about.html", headers=headers)
    assert live_about.status_code == 200
    assert "section[class*='hero']" in live_about.text
    assert "#FFFFFF !important" in live_about.text

    ext_about = await client.get(f"/api/v1/preview/live/{tmpl.id}/extracted-data?page=about.html", headers=headers)
    assert ext_about.status_code == 200
    assert ext_about.json()["sections"]["hero"].get("headlineColor") == "#FFFFFF"
    assert ext_about.json()["sections"]["hero"].get("titleColor") == "#FFFFFF"


async def test_repeated_manual_saves_do_not_overflow_original_filename_255(client, db, tmp_path, monkeypatch):
    """Regression: repeated saves must never stack 'customized_' past StoredFile.original_filename String(255)."""
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    (tmp_path / "tmp").mkdir(parents=True, exist_ok=True)

    seller = User(
        email="fnlen@example.com",
        username="fnlen",
        role="seller",
        subscription_tier="extreme",
        ai_credits=50,
        is_active=True,
        is_email_verified=True,
    )
    cat = Category(name="Corporate", slug=f"corp-{uuid.uuid4().hex[:6]}")
    db.add_all([seller, cat])
    await db.flush()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("index.html", "<!DOCTYPE html><html><body><section class='hero'><h1>Hello</h1></section></body></html>")

    long_stacked_name = ("customized_" * 20) + "00f7453c6a2a417492bdb24134b62db8.zip"
    blob = StoredFile(
        storage_key=f"studio-projects/{uuid.uuid4().hex}.zip",
        original_filename=long_stacked_name[:255],
        data=buf.getvalue(),
        content_type="application/zip",
        size=len(buf.getvalue()),
    )
    db.add(blob)
    await db.flush()

    tmpl = Template(
        title="Filename Length Check",
        slug=f"fnlen-{uuid.uuid4().hex[:6]}",
        short_description="Corp",
        description="Corp",
        price=10,
        category_id=cat.id,
        seller_id=seller.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.DRAFT,
        template_origin="custom_draft",
        is_marketplace=False,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(tmpl)
    await db.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(seller.id))}"}
    for color in ("#112233", "#FFFFFF"):
        res = await client.post(
            f"/api/v1/preview/live/{tmpl.id}/edit-manual",
            headers=headers,
            json={
                "page": "index.html",
                "page_edits": {"hero": {"headline": "Hello", "headlineColor": color}},
                "is_auto_save": False,
            },
        )
        assert res.status_code == 200, res.text

    await db.refresh(tmpl)
    latest_zip_url = tmpl.download_assets["zip"]
    latest_file_id = uuid.UUID(latest_zip_url.rsplit("/", 1)[-1])
    latest_file = await db.get(StoredFile, latest_file_id)
    assert latest_file is not None
    assert len(latest_file.original_filename or "") <= 255
    # Base archive metadata is immutable; each delta uses its actual source filename.
    assert latest_file.id == blob.id
    for file_id in tmpl.download_assets["_draft_files"].values():
        delta = await db.get(StoredFile, uuid.UUID(file_id))
        assert len(delta.original_filename) <= 255
        assert not delta.original_filename.startswith("customized_")


async def test_class_colors_extract_real_css_and_only_save_when_changed(client, db, tmp_path, monkeypatch):
    """Only classes with real CSS colors expose color fields, and saving untouched classes must NOT inject custom CSS rules."""
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    (tmp_path / "tmp").mkdir(parents=True, exist_ok=True)

    seller = User(
        email="csscolor@example.com",
        username="csscolor",
        role="seller",
        subscription_tier="extreme",
        ai_credits=50,
        is_active=True,
        is_email_verified=True,
    )
    cat = Category(name="Corporate", slug=f"corp-{uuid.uuid4().hex[:6]}")
    db.add_all([seller, cat])
    await db.flush()

    css_text = (
        ":root { --accent: #14B8A6; --dark: #0F172A; }\n"
        ".page-hero { background: var(--dark); }\n"
        ".hero-eyebrow { color: var(--accent); background-color: #134E4A; }\n"
        ".hero-title { color: #F8FAFC; }\n"
        ".container { max-width: 1200px; }\n"
    )
    html_text = (
        "<!DOCTYPE html><html><head><title>Services</title>"
        "<link rel='stylesheet' href='assets/css/services.css'></head><body>"
        "<section class='page-hero'><div class='container'><div class='fade-in-up'>"
        "<span class='hero-eyebrow'>Enterprise Services</span>"
        "<h1 class='hero-title'>Cloud Engineering</h1>"
        "</div></div></section></body></html>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("index.html", html_text)
        z.writestr("assets/css/services.css", css_text)
    blob = StoredFile(
        storage_key=f"studio-projects/{uuid.uuid4().hex}.zip",
        original_filename="csscolor.zip",
        data=buf.getvalue(),
        content_type="application/zip",
        size=len(buf.getvalue()),
    )
    db.add(blob)
    await db.flush()

    tmpl = Template(
        title="CSS Color Check",
        slug=f"csscolor-{uuid.uuid4().hex[:6]}",
        short_description="Corp",
        description="Corp",
        price=10,
        category_id=cat.id,
        seller_id=seller.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.DRAFT,
        template_origin="custom_draft",
        is_marketplace=False,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(tmpl)
    await db.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(seller.id))}"}
    ext = await client.get(f"/api/v1/preview/live/{tmpl.id}/extracted-data", headers=headers)
    assert ext.status_code == 200, ext.text
    tag_els = ext.json()["sections"]["hero"]["tagElements"]

    # Layout wrappers without colors or leaf text (.container, .fade-in-up) are excluded
    classes_flat = [c for el in tag_els for c in el["classes"]]
    assert "container" not in classes_flat
    assert "fade-in-up" not in classes_flat

    hero_wrap = next(el for el in tag_els if "page-hero" in el["classes"])
    assert hero_wrap["hasBgColor"] is True and hero_wrap["bgColor"] == "#0F172A"
    assert hero_wrap["hasColor"] is False and "color" not in hero_wrap

    eyebrow = next(el for el in tag_els if "hero-eyebrow" in el["classes"])
    assert eyebrow["hasColor"] is True and eyebrow["color"] == "#14B8A6"
    assert eyebrow["hasBgColor"] is True and eyebrow["bgColor"] == "#134E4A"

    # Saving untouched elements must NOT create <style id="studio-custom-colors"> rules
    res_unchanged = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/edit-manual",
        headers=headers,
        json={"page": "index.html", "page_edits": {"hero": {"tagElements": tag_els}}, "is_auto_save": False},
    )
    assert res_unchanged.status_code == 200, res_unchanged.text
    live_html_1 = (await client.get(f"/api/v1/preview/live/{tmpl.id}/index.html", headers=headers)).text
    assert 'id="studio-custom-colors"' not in live_html_1

    # Changing only .hero-eyebrow text color updates only .hero-eyebrow in CSS
    updated_els = [
        {**el, "color": "#FF6B2B", "colorDirty": True, "colorSaved": True}
        if el["id"] == eyebrow["id"] else el
        for el in tag_els
    ]
    res_changed = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/edit-manual",
        headers=headers,
        json={"page": "index.html", "page_edits": {"hero": {"tagElements": updated_els}}, "is_auto_save": False},
    )
    assert res_changed.status_code == 200, res_changed.text
    live_html_2 = (await client.get(f"/api/v1/preview/live/{tmpl.id}/index.html", headers=headers)).text
    assert 'id="studio-custom-colors"' in live_html_2
    assert "#FF6B2B !important" in live_html_2
    assert "#0F172A !important" not in live_html_2


async def test_undo_revision_steps_back_to_previous_saved_edit(client, db, tmp_path, monkeypatch):
    """POST /live/{id}/undo-revision steps back rev_002 -> rev_001 -> initial state across latest/, preview_dir, and ZIP."""
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    (tmp_path / "tmp").mkdir(parents=True, exist_ok=True)

    seller = User(
        email="undorev@example.com",
        username="undorev",
        role="seller",
        subscription_tier="extreme",
        ai_credits=50,
        is_active=True,
        is_email_verified=True,
    )
    cat = Category(name="Corporate", slug=f"corp-{uuid.uuid4().hex[:6]}")
    db.add_all([seller, cat])
    await db.flush()

    orig_html = "<!DOCTYPE html><html><head><title>Brand</title></head><body><section class='hero'><h1>Original Title</h1></section></body></html>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("index.html", orig_html)
    blob = StoredFile(
        storage_key=f"studio-projects/{uuid.uuid4().hex}.zip",
        original_filename="undo.zip",
        data=buf.getvalue(),
        content_type="application/zip",
        size=len(buf.getvalue()),
    )
    db.add(blob)
    await db.flush()

    slug = f"undo-test-{uuid.uuid4().hex[:6]}"
    tmpl = Template(
        title="Undo Test",
        slug=slug,
        short_description="Corp",
        description="Corp",
        price=10,
        category_id=cat.id,
        seller_id=seller.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.DRAFT,
        template_origin="custom_draft",
        is_marketplace=False,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(tmpl)
    await db.commit()

    # Seed before_edit & latest in local_project_manager
    local_project_manager.save_initial_project(tmpl.id, slug, {"index.html": orig_html})

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(seller.id))}"}
    r1 = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/edit-manual",
        headers=headers,
        json={"page": "index.html", "page_edits": {"hero": {"headline": "First Edit", "title": "First Edit"}}, "is_auto_save": False},
    )
    assert r1.status_code == 200, r1.text

    r2 = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/edit-manual",
        headers=headers,
        json={"page": "index.html", "page_edits": {"hero": {"headline": "Second Edit", "title": "Second Edit"}}, "is_auto_save": False},
    )
    assert r2.status_code == 200, r2.text
    assert "Second Edit" in (await client.get(f"/api/v1/preview/live/{tmpl.id}/index.html", headers=headers)).text

    # Step back once: Second Edit -> First Edit
    u1 = await client.post(f"/api/v1/preview/live/{tmpl.id}/undo-revision", headers=headers)
    assert u1.status_code == 200, u1.text
    assert u1.json()["status"] == "success"
    assert u1.json()["restored_revision"] == 1
    assert "First Edit" in (await client.get(f"/api/v1/preview/live/{tmpl.id}/index.html", headers=headers)).text

    # Step back again: First Edit -> Original Title
    u2 = await client.post(f"/api/v1/preview/live/{tmpl.id}/undo-revision", headers=headers)
    assert u2.status_code == 200, u2.text
    assert u2.json()["status"] == "success"
    assert u2.json()["restored_revision"] == 0
    assert "Original Title" in (await client.get(f"/api/v1/preview/live/{tmpl.id}/index.html", headers=headers)).text

    # Step back at initial state -> noop
    u3 = await client.post(f"/api/v1/preview/live/{tmpl.id}/undo-revision", headers=headers)
    assert u3.status_code == 200
    assert u3.json()["status"] == "noop"


async def test_restore_all_trash_user_and_admin(client, db):
    """Verify POST /templates/trash/restore-all restores only caller's items and /admin/templates/trash/restore-all restores all."""
    from datetime import datetime, timezone

    owner = User(
        email="trashowner@example.com",
        username="trashowner",
        role="seller",
        subscription_tier="extreme",
        is_active=True,
        is_email_verified=True,
    )
    other = User(
        email="trashother@example.com",
        username="trashother",
        role="seller",
        is_active=True,
        is_email_verified=True,
    )
    admin = User(
        email="trashadmin@example.com",
        username="trashadmin",
        role="admin",
        is_active=True,
        is_email_verified=True,
    )
    cat = Category(name="Landing", slug=f"land-{uuid.uuid4().hex[:6]}")
    db.add_all([owner, other, admin, cat])
    await db.flush()

    now = datetime.now(timezone.utc)
    t1 = Template(
        title="Deleted Draft 1",
        slug=f"del1-{uuid.uuid4().hex[:6]}",
        short_description="d1",
        description="d1",
        price=0,
        category_id=cat.id,
        seller_id=owner.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.DRAFT,
        template_origin="custom_draft",
        is_marketplace=False,
        is_deleted=True,
        deleted_at=now,
        deleted_by_id=owner.id,
    )
    t2 = Template(
        title="Deleted Draft 2",
        slug=f"del2-{uuid.uuid4().hex[:6]}",
        short_description="d2",
        description="d2",
        price=0,
        category_id=cat.id,
        seller_id=owner.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.DRAFT,
        template_origin="custom_draft",
        is_marketplace=False,
        is_deleted=True,
        deleted_at=now,
        deleted_by_id=owner.id,
    )
    t3 = Template(
        title="Other User Deleted",
        slug=f"del3-{uuid.uuid4().hex[:6]}",
        short_description="d3",
        description="d3",
        price=0,
        category_id=cat.id,
        seller_id=other.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.DRAFT,
        template_origin="custom_draft",
        is_marketplace=False,
        is_deleted=True,
        deleted_at=now,
        deleted_by_id=other.id,
    )
    db.add_all([t1, t2, t3])
    await db.commit()

    owner_headers = {"Authorization": f"Bearer {create_access_token(subject=str(owner.id))}"}
    admin_headers = {"Authorization": f"Bearer {create_access_token(subject=str(admin.id))}"}

    r_user = await client.post("/api/v1/templates/trash/restore-all", headers=owner_headers)
    assert r_user.status_code == 200, r_user.text
    assert r_user.json()["restored_count"] == 2
    assert set(r_user.json()["restored_ids"]) == {str(t1.id), str(t2.id)}

    await db.refresh(t3)
    assert t3.is_deleted is True

    r_admin = await client.post("/api/v1/admin/templates/trash/restore-all", headers=admin_headers)
    assert r_admin.status_code == 200, r_admin.text
    assert r_admin.json()["restored_count"] == 1
    assert r_admin.json()["restored_ids"] == [str(t3.id)]


async def test_ai_editor_two_phase_plan_and_all_pages_edit(client, db, tmp_path, monkeypatch):
    """AI preview editor must plan across all pages (0 credits) then apply edits across every page across batches."""
    import json
    from app.services.ai_service import AIService

    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    (tmp_path / "tmp").mkdir(parents=True, exist_ok=True)

    seller = User(
        email="multipageai@example.com",
        username="multipageai",
        role="seller",
        subscription_tier="extreme",
        ai_credits=50,
        is_active=True,
        is_email_verified=True,
    )
    cat = Category(name="Agency", slug=f"agency-{uuid.uuid4().hex[:6]}")
    db.add_all([seller, cat])
    await db.flush()

    page_names = ["index.html", "about.html", "services.html", "pricing.html", "contact.html"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for pname in page_names:
            title = pname.replace(".html", "").title()
            z.writestr(
                pname,
                f"<!DOCTYPE html><html><head><title>{title}</title></head>"
                f"<body><header><span class='brand'>OldCorp</span></header>"
                f"<main><h1>{title} OldCorp</h1></main></body></html>",
            )
        z.writestr("assets/style.css", "body { color: #111111; }")

    blob = StoredFile(
        storage_key=f"studio-projects/{uuid.uuid4().hex}.zip",
        original_filename="multipage-ai.zip",
        data=buf.getvalue(),
        content_type="application/zip",
        size=len(buf.getvalue()),
    )
    db.add(blob)
    await db.flush()

    tmpl = Template(
        title="MultiPage AI Template",
        slug=f"mpai-{uuid.uuid4().hex[:6]}",
        short_description="Agency",
        description="Agency",
        price=10,
        category_id=cat.id,
        seller_id=seller.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.DRAFT,
        template_origin="custom_draft",
        is_marketplace=False,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(tmpl)
    await db.commit()

    llm_calls = []

    async def fake_generate(self, prompt_text, **kwargs):
        llm_calls.append(prompt_text)
        if "creating a concise, concrete execution plan" in prompt_text:
            return json.dumps({
                "summary": "Rebrand OldCorp to NovaBrand across all 5 pages.",
                "scope": "all_pages",
                "target_pages": page_names,
                "shared_files": ["assets/style.css"],
                "steps": [
                    {"file": p, "action": "edit", "description": f"Replace OldCorp with NovaBrand in {p}"}
                    for p in page_names
                ],
            })
        edits = []
        for pname in page_names:
            if f"--- FILE: {pname} ---" in prompt_text:
                edits.append({"filename": pname, "find": "OldCorp", "replace": "NovaBrand"})
        return json.dumps(edits)

    monkeypatch.setattr(AIService, "_generate_content", fake_generate)

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(seller.id))}"}

    # Phase 1: Plan across all pages (must spend 0 credits)
    plan_res = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/plan-ai",
        headers=headers,
        json={
            "prompt": "Rebrand OldCorp to NovaBrand across every page",
            "active_page": "index.html",
            "scope": "all_pages",
        },
    )
    assert plan_res.status_code == 200, plan_res.text
    plan_payload = plan_res.json()
    assert plan_payload["status"] == "planned"
    assert plan_payload["ai_credits"] == 50
    for pname in page_names:
        assert pname in plan_payload["plan"]["target_pages"]

    await db.refresh(seller)
    assert seller.ai_credits == 50

    # Phase 2: Execute approved plan across all pages (6 files -> 2 batches)
    edit_res = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/edit-ai",
        headers=headers,
        json={
            "prompt": "Rebrand OldCorp to NovaBrand across every page",
            "active_page": "index.html",
            "scope": "all_pages",
            "plan": plan_payload["plan"],
        },
    )
    assert edit_res.status_code == 200, edit_res.text
    edit_payload = edit_res.json()
    assert edit_payload["status"] == "success"
    assert set(page_names).issubset(set(edit_payload["updated_files"]))
    assert len(llm_calls) >= 3  # 1 planning + >=2 editing batches across all 6 files

    for pname in page_names:
        page_html = await client.get(f"/api/v1/preview/live/{tmpl.id}/{pname}", headers=headers)
        assert page_html.status_code == 200
        assert "NovaBrand" in page_html.text
        assert "OldCorp" not in page_html.text


async def test_single_page_intent_pairs_html_with_css_and_guards_navbar_footer(client, db, tmp_path, monkeypatch):
    """Named single page stays scoped to 1 page + its linked CSS, keeps CSS paired, and protects navbar/footer styling."""
    import json
    from app.services.ai_service import AIService
    from app.api.v1.routes.preview import (
        _batch_ai_files,
        _sync_header_footer_to_sibling_pages,
        _heal_edited_html_css_integrity,
    )

    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    (tmp_path / "tmp").mkdir(parents=True, exist_ok=True)

    seller = User(
        email="singleintent@example.com",
        username="singleintent",
        role="seller",
        subscription_tier="extreme",
        ai_credits=50,
        is_active=True,
        is_email_verified=True,
    )
    cat = Category(name="Agency", slug=f"ag-{uuid.uuid4().hex[:6]}")
    db.add_all([seller, cat])
    await db.flush()

    def make_page(fname: str, title: str, css_file: str) -> str:
        return (
            f"<!DOCTYPE html><html><head><title>{title}</title>"
            f'<link rel="stylesheet" href="{css_file}"></head>'
            f'<body><header class="header"><div class="container"><nav><ul class="nav-menu">'
            f'<li><a href="index.html" class="nav-link{" active" if fname=="index.html" else ""}">Home</a></li>'
            f'<li><a href="about.html" class="nav-link{" active" if fname=="about.html" else ""}">About</a></li>'
            f'<li><a href="careers.html" class="nav-link{" active" if fname=="careers.html" else ""}">Careers</a></li>'
            f'</ul></nav></div></header><main><h1>{title}</h1></main>'
            f'<footer class="footer"><p>Fynbosys</p></footer></body></html>'
        )

    base_css = ".header-inner { display: flex; justify-content: space-between; }\n.nav-menu { display: flex; gap: 1rem; }\n.footer { background: #0f172a; color: #fff; }\n"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("index.html", make_page("index.html", "Home", "assets/css/index.css"))
        z.writestr("about.html", make_page("about.html", "About", "assets/css/about.css"))
        z.writestr("careers.html", make_page("careers.html", "Careers", "assets/css/careers.css"))
        z.writestr("assets/css/index.css", base_css)
        z.writestr("assets/css/about.css", base_css)
        z.writestr("assets/css/careers.css", base_css)

    blob = StoredFile(
        storage_key=f"studio-projects/{uuid.uuid4().hex}.zip",
        original_filename="single-intent.zip",
        data=buf.getvalue(),
        content_type="application/zip",
        size=len(buf.getvalue()),
    )
    db.add(blob)
    await db.flush()

    tmpl = Template(
        title="Single Intent Multi CSS",
        slug=f"si-{uuid.uuid4().hex[:6]}",
        short_description="Agency",
        description="Agency",
        price=10,
        category_id=cat.id,
        seller_id=seller.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/t.png",
        status=TemplateStatus.DRAFT,
        template_origin="custom_draft",
        is_marketplace=False,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(tmpl)
    await db.commit()

    # Verify _batch_ai_files keeps HTML paired with its own CSS inside the same batch
    paired_batches = _batch_ai_files(
        [
            ("careers.html", make_page("careers.html", "Careers", "assets/css/careers.css")),
            ("index.html", make_page("index.html", "Home", "assets/css/index.css")),
            ("assets/css/index.css", base_css),
            ("assets/css/careers.css", base_css),
        ],
        max_files_per_batch=2,
    )
    assert any(
        {"careers.html", "assets/css/careers.css"}.issubset({n for n, _ in b})
        for b in paired_batches
    )

    seen_edit_prompts = []

    async def fake_generate(self, prompt_text, **kwargs):
        if "creating a concise, concrete execution plan" in prompt_text:
            # Even if LLM proposes multiple pages, single-page intent detection locks target to careers.html + careers.css
            return json.dumps({
                "summary": "Polish careers navbar and button styling.",
                "scope": "all_pages",
                "target_pages": ["careers.html", "index.html", "about.html"],
                "shared_files": ["assets/css/careers.css"],
                "steps": [
                    {"file": "careers.html", "action": "edit", "description": "Update careers button"},
                    {"file": "index.html", "action": "edit", "description": "Unwanted sibling edit"},
                ],
            })
        seen_edit_prompts.append(prompt_text)
        return json.dumps([
            {"filename": "careers.html", "find": "<h1>Careers</h1>", "replace": "<h1>Careers Refined</h1>"},
            {"filename": "assets/css/careers.css", "find": "gap: 1rem;", "replace": "gap: 1.5rem;"},
        ])

    monkeypatch.setattr(AIService, "_generate_content", fake_generate)
    headers = {"Authorization": f"Bearer {create_access_token(subject=str(seller.id))}"}

    # Ask specifically about career page (even with scope="all_pages" selected in UI!)
    plan_res = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/plan-ai",
        headers=headers,
        json={
            "prompt": "fix career page design and its navbar design fix its button",
            "active_page": "careers.html",
            "scope": "all_pages",
        },
    )
    assert plan_res.status_code == 200, plan_res.text
    plan_data = plan_res.json()["plan"]
    assert plan_data["scope"] == "current_page"
    assert plan_data["target_pages"] == ["careers.html"]
    assert plan_data["mentions_shared_layout"] is True
    assert plan_data["sync_layout_globally"] is False
    assert all("index.html" not in s["file"] and "about.html" not in s["file"] for s in plan_data["steps"])

    # Phase 2 executes only on careers.html + assets/css/careers.css (HTML & CSS together in 1 batch)
    edit_res = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/edit-ai",
        headers=headers,
        json={
            "prompt": "fix career page design and its navbar design fix its button",
            "active_page": "careers.html",
            "scope": plan_data["scope"],
            "plan": plan_data,
        },
    )
    assert edit_res.status_code == 200, edit_res.text
    edit_payload = edit_res.json()
    assert set(edit_payload["updated_files"]) == {"careers.html", "assets/css/careers.css"}
    assert len(seen_edit_prompts) == 1
    assert "--- FILE: careers.html ---" in seen_edit_prompts[0]
    assert "--- FILE: assets/css/careers.css ---" in seen_edit_prompts[0]
    assert "--- FILE: index.html ---" not in seen_edit_prompts[0]

    # Verify _heal_edited_html_css_integrity restores dropped stylesheet links & guards unstyled nav/footer
    orig_map = {"careers.html": make_page("careers.html", "Careers", "assets/css/careers.css"), "assets/css/careers.css": "body { color: #111; }"}
    broken_map = {
        "careers.html": "<!DOCTYPE html><html><head><title>Careers</title></head><body><header><ul><li><a href='index.html'>Home</a></li></ul></header><footer><p>Foot</p></footer></body></html>",
        "assets/css/careers.css": "body { color: #111; }",
    }
    _heal_edited_html_css_integrity(broken_map, orig_map, {"careers.html"})
    assert 'assets/css/careers.css' in broken_map["careers.html"]
    assert 'id="studio-ai-layout-guard"' in broken_map["careers.html"]

    # Verify _sync_header_footer_to_sibling_pages preserves each sibling page's active class
    sync_map = {
        "careers.html": make_page("careers.html", "Careers", "assets/css/careers.css").replace("Careers</a>", "Open Roles</a>"),
        "about.html": make_page("about.html", "About", "assets/css/about.css"),
        "assets/css/careers.css": base_css,
        "assets/css/about.css": base_css,
    }
    synced = _sync_header_footer_to_sibling_pages("careers.html", sync_map, sync_header=True, sync_footer=False)
    assert "about.html" in synced
    assert "Open Roles</a>" in sync_map["about.html"]
    assert 'href="about.html" class="nav-link active"' in sync_map["about.html"]
    assert 'href="careers.html" class="nav-link"' in sync_map["about.html"]

    # Verify destination phrase "make it go to contact page" does NOT expand scope to contact.html,
    # and destructive replace_all HTML stubs (without <head>/</html>) are rejected cleanly.
    buf2 = io.BytesIO()
    with zipfile.ZipFile(buf2, "w") as z:
        z.writestr("index.html", make_page("index.html", "Home", "assets/css/index.css"))
        z.writestr("contact.html", make_page("contact.html", "Contact", "assets/css/contact.css"))
        z.writestr("careers.html", make_page("careers.html", "Careers", "assets/css/careers.css"))
        z.writestr("assets/css/careers.css", base_css)
        z.writestr("assets/css/contact.css", base_css)
        z.writestr("assets/js/careers-1.js", "console.log('careers');")
        z.writestr("studio-plan.json", "{}")
    blob.data = buf2.getvalue()
    blob.size = len(blob.data)
    await db.commit()

    nav_prompt = "update the career page navbar and footer design and check apply now button make it go to contact page"
    plan_nav = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/plan-ai",
        headers=headers,
        json={"prompt": nav_prompt, "active_page": "careers.html", "scope": "all_pages"},
    )
    assert plan_nav.status_code == 200
    assert plan_nav.json()["plan"]["target_pages"] == ["careers.html"]

    async def fake_destructive_replace(self, prompt_text, **kwargs):
        return json.dumps([
            {"filename": "careers.html", "action": "replace_all", "content": "<!-- Updated Careers Page --><nav><a href='contact.html'>Contact</a></nav>"},
        ])

    monkeypatch.setattr(AIService, "_generate_content", fake_destructive_replace)
    res_destr = await client.post(
        f"/api/v1/preview/live/{tmpl.id}/edit-ai",
        headers=headers,
        json={"prompt": nav_prompt, "active_page": "careers.html", "scope": "current_page", "plan": plan_nav.json()["plan"]},
    )
    assert res_destr.status_code == 200
    assert res_destr.json()["status"] == "warning"  # Stub rejected -> careers.html preserved!
    still_intact = await client.get(f"/api/v1/preview/live/{tmpl.id}/careers.html", headers=headers)
    assert "<head>" in still_intact.text and "assets/css/careers.css" in still_intact.text


@pytest.mark.asyncio
async def test_preview_editor_preserves_media_queries_and_repairs_unwrapped_nav_footer():
    """Verify preview editor CSS sync keeps @media wrappers and repairs bare mobile-hide rules & dark footer contrast."""
    import re
    from app.api.v1.routes.preview import (
        _heal_edited_html_css_integrity,
        _repair_unwrapped_responsive_nav_footer_css,
        _sync_header_footer_to_sibling_pages,
    )

    healthy_css = """
:root { --color-primary: #001f3f; --color-accent: #00bcd4; }
.nav-menu { display: flex; align-items: center; gap: 2rem; }
.nav-link { color: #111827; }
.nav-cta { background: var(--color-accent); color: #fff; }
.mobile-toggle { display: none; }
footer { background-color: #001224; color: rgba(255,255,255,0.78); }
.footer-grid { display: grid; grid-template-columns: 2fr 1fr 1fr 1.2fr; gap: 3rem; }
@media (max-width: 968px) {
  .nav-menu, .nav-wrapper > .nav-cta { display: none; }
  .mobile-toggle { display: block; }
  .footer-grid { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 640px) {
  .footer-grid { grid-template-columns: 1fr; }
}
"""
    # Legacy sibling CSS that had mobile rules flattened onto desktop by old sync
    legacy_broken_css = """
.nav-menu { display: flex; align-items: center; gap: 2rem; }
.mobile-toggle { display: none; }
.footer-grid { display: grid; grid-template-columns: 2fr 1fr 1fr 1.2fr; }
.nav-menu, .nav-wrapper > .nav-cta { display: none; }
.mobile-toggle { display: block; }
.footer-grid { grid-template-columns: 1fr; }
"""
    repaired = _repair_unwrapped_responsive_nav_footer_css(legacy_broken_css)
    no_media = re.sub(r"@media\b[^{]*\{(?:[^{}]*|\{[^{}]*\})*\}", "", repaired, flags=re.S)
    assert "display: none" not in no_media.split(".nav-menu, .nav-wrapper > .nav-cta")[-1] if ".nav-menu, .nav-wrapper > .nav-cta" in no_media else True
    assert "@media (max-width: 968px)" in repaired
    assert "@media (max-width: 640px)" in repaired

    def _doc(active_file: str, css_file: str, cls_first: bool = False) -> str:
        if cls_first:
            links = (
                '<a class="nav-link active" href="index.html">Home</a>'
                '<a class="nav-link" href="about.html">About</a>'
                '<a class="nav-link" href="careers.html">Careers</a>'
            )
        else:
            links = (
                '<a href="index.html" class="nav-link">Home</a>'
                '<a href="about.html" class="nav-link">About</a>'
                '<a href="careers.html" class="nav-link active" aria-current="page">Careers</a>'
            )
        return (
            f"<!DOCTYPE html><html><head><link rel=\"stylesheet\" href=\"{css_file}\"></head>"
            f"<body><header><div class=\"container nav-wrapper\">"
            f"<a href=\"index.html\" class=\"brand-logo\">Brand</a>"
            f"<nav class=\"nav-menu\">{links}</nav>"
            f"<a href=\"contact.html\" class=\"nav-cta\">Contact</a>"
            f"</div></header><main><section>Body</section></main>"
            f"<footer><div class=\"footer-grid\"><p>Footer</p></div></footer></body></html>"
        )

    files_map = {
        "careers.html": _doc("careers.html", "assets/css/careers.css"),
        "about.html": _doc("about.html", "assets/css/about.css", cls_first=True),
        "assets/css/careers.css": healthy_css,
        "assets/css/about.css": legacy_broken_css,
    }
    synced = _sync_header_footer_to_sibling_pages("careers.html", files_map, sync_header=True, sync_footer=True)
    assert "about.html" in synced and "assets/css/about.css" in synced
    # Sibling CSS sync block must wrap mobile hide inside @media rather than hiding desktop nav
    about_sync = files_map["assets/css/about.css"].split("STUDIO_SHARED_LAYOUT_SYNC_START")[1]
    assert "@media (max-width: 968px)" in about_sync
    about_no_media = re.sub(r"@media\b[^{]*\{(?:[^{}]*|\{[^{}]*\})*\}", "", files_map["assets/css/about.css"], flags=re.S)
    assert not re.search(r"\.nav-menu\b[^{}]*\{\s*display\s*:\s*none", about_no_media)
    # Active class moves cleanly to about.html even when class precedes href
    assert 'href="about.html" class="nav-link active" aria-current="page"' in files_map["about.html"]
    assert 'href="careers.html" class="nav-link"' in files_map["about.html"]

    # Verify _heal_edited_html_css_integrity adds dark footer contrast guard above :where(p) resets
    palette_css = ":where(p, li, small) { color: rgba(17, 24, 39, 0.72); }"
    dark_ftr_files = {
        "careers.html": _doc("careers.html", "assets/css/careers.css").replace(
            "</head>", '<link rel="stylesheet" href="assets/css/careers-4.css"></head>'
        ),
        "assets/css/careers.css": "footer { background-color: #001224; }\n.nav-menu { display: flex; }\n",
        "assets/css/careers-4.css": palette_css,
    }
    _heal_edited_html_css_integrity(dark_ftr_files, dark_ftr_files.copy(), {"careers.html"})
    assert "footer p, footer li, .footer-bottom p, .footer-bottom-links a" in dark_ftr_files["careers.html"]

    # Verify nested #mobileDrawer (with inner <div class="drawer-header">) syncs intact without truncating drawer links
    nested_drawer_html = (
        '<!DOCTYPE html><html><head><link rel="stylesheet" href="assets/css/careers.css"></head>'
        '<body><header><nav class="nav-menu"><a href="index.html" class="nav-link">Home</a><a href="careers.html" class="nav-link active">Careers</a></nav></header>'
        '<div id="drawerOverlay" class="drawer-overlay"></div>'
        '<div id="mobileDrawer" class="mobile-drawer"><div class="drawer-header"><button id="closeDrawer">x</button></div>'
        '<nav class="drawer-nav"><a href="index.html" class="nav-link">Home</a><a href="careers.html" class="nav-link active">Careers</a></nav></div>'
        '<footer><p>Footer</p></footer></body></html>'
    )
    sib_nested_html = nested_drawer_html.replace("assets/css/careers.css", "assets/css/about.css").replace("Careers</a>", "Careers</a>")
    drawer_sync_map = {
        "careers.html": nested_drawer_html,
        "about.html": sib_nested_html.replace('href="careers.html" class="nav-link active"', 'href="about.html" class="nav-link active"').replace("x</button>", "old</button>"),
        "assets/css/careers.css": healthy_css,
        "assets/css/about.css": healthy_css,
    }
    _sync_header_footer_to_sibling_pages("careers.html", drawer_sync_map, sync_header=True, sync_footer=False)
    assert '<nav class="drawer-nav">' in drawer_sync_map["about.html"]
    assert "x</button>" in drawer_sync_map["about.html"]












