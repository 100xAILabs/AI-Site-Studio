import io
import tempfile
import uuid
import zipfile
import pytest
from sqlalchemy import select
from app.core.security import create_access_token
from app.core.local_project_manager import local_project_manager
from app.models.category import Category
from app.models.stored_file import StoredFile
from app.models.template import Template, TemplateStatus, TemplateFramework
from app.models.user import User
from app.services.editor_drafts import read_files, export_archive
from app.services.editor_nodes import source_nodes
from app.services.editor_theme import apply_theme_tokens


@pytest.fixture
async def draft(db, tmp_path, monkeypatch):
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    (tmp_path / "projects").mkdir()
    (tmp_path / "tmp").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    user = User(email="canvas@example.com", username="canvas", role="seller", subscription_tier="extreme", ai_credits=50, is_active=True, is_email_verified=True)
    cat = Category(name="Canvas", slug="canvas")
    db.add_all([user, cat]); await db.flush()
    source = '<html><head></head><body><section><a href="/a">Learn <span>More</span></a><a href="/b">Learn More</a></section></body></html>'
    binary = bytes(range(256)) * 1024
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("index.html", source)
        z.writestr("assets/image.png", binary)
    blob = StoredFile(storage_key="studio-projects/canvas.zip", original_filename="canvas.zip", content_type="application/zip", data=out.getvalue(), size=len(out.getvalue()))
    db.add(blob); await db.flush()
    template = Template(title="Canvas", slug="canvas-draft", short_description="Canvas", description="Canvas", price=0, category_id=cat.id, seller_id=user.id,
                        framework=TemplateFramework.HTML, thumbnail_url="", status=TemplateStatus.DRAFT, template_origin="custom_draft", is_marketplace=False,
                        download_assets={"zip": f"/api/v1/files/{blob.id}"})
    db.add(template); await db.commit()
    return template, blob, source, binary, {"Authorization": "Bearer " + create_access_token(subject=str(user.id))}


async def test_node_save_delta_export_and_undo(client, db, draft):
    template, blob, source, binary, headers = draft
    original = blob.data
    node = next(n for n in source_nodes(source, "index.html") if n["tag"] == "a")
    response = await client.post(f"/api/v1/preview/live/{template.id}/edit-manual", headers=headers,
        json={"is_auto_save": True, "node_edits": [{"file": "index.html", "node_id": node["id"], "value": "Read story"}]})
    assert response.status_code == 200, response.text
    assert response.json()["build_verified"] is False
    assert blob.data == original
    files = await read_files(db, template)
    assert files["assets/image.png"] == binary
    assert b"Read story" in files["index.html"] and b"Learn More" in files["index.html"]
    records = (await db.scalars(select(StoredFile))).all()
    assert len(records) == 2 and sum(r.content_type == "application/zip" for r in records) == 1
    with zipfile.ZipFile(io.BytesIO(await export_archive(db, template))) as z:
        assert z.read("assets/image.png") == binary
        assert b"data-studio-" not in z.read("index.html")
    undone = await client.post(f"/api/v1/preview/live/{template.id}/undo-revision", headers=headers)
    assert undone.status_code == 200, undone.text
    assert (await read_files(db, template))["index.html"] == source.encode()


async def test_file_save_noop_and_revoke(client, db, draft):
    template, blob, source, binary, headers = draft
    url = f"/api/v1/preview/live/{template.id}"
    no_op = await client.post(url + "/file-save", headers=headers, json={"path": "index.html", "content": source, "is_auto_save": True})
    assert no_op.json()["saved_changes"] is False
    save = await client.post(url + "/file-save", headers=headers, json={"path": "index.html", "content": source.replace("Learn More", "Browse"), "is_auto_save": True})
    assert save.json()["saved_changes"] is True
    revoke = await client.post(url + "/revoke", headers=headers)
    assert revoke.status_code == 200
    assert (await read_files(db, template))["index.html"] == source.encode()


@pytest.mark.parametrize("react", [False, True])
def test_role_tokens_are_independent_for_html_and_react(react):
    files = {"frontend/src/main.tsx": 'import App from "./App";', "frontend/src/App.tsx": "export default ()=> <button>Go</button>", "frontend/src/index.css": "body{background:#fff;color:#111}.btn{background:#00f;color:#fff}"} if react else {"index.html": "<html><head></head><body><button>Go</button></body></html>", "assets/css/shell.css": "body{background:#fff;color:#111}.btn{background:#00f;color:#fff}"}
    first, values = apply_theme_tokens(files, {"--btn-primary-bg": "#ff0000"})
    second, values2 = apply_theme_tokens(first, {"--text-main": "#112233"})
    third, values3 = apply_theme_tokens(second, {"--bg-canvas": "#eeeeee"})
    assert values3["--btn-primary-bg"] == "#ff0000" and values3["--text-main"] == "#112233"
    assert values2["--bg-canvas"] == values["--bg-canvas"]
    assert all("!important" not in content for content in third.values())
    assert any("var(--bg-canvas)" in content and "var(--text-main)" in content for content in third.values())


async def test_dark_react_theme_preserved_and_diagnostics_surfaced(client, db, tmp_path, monkeypatch):
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    (tmp_path / "projects").mkdir()
    (tmp_path / "tmp").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    user = User(email="reactdiag@example.com", username="reactdiag", role="seller", subscription_tier="extreme", ai_credits=50, is_active=True, is_email_verified=True)
    cat = Category(name="ReactDiag", slug="reactdiag")
    db.add_all([user, cat]); await db.flush()

    theme_css = ":root {\n  --bg-canvas: #0b0f19;\n  --text-main: #f1f5f9;\n}\n.studio-card-surface { border-radius: 1rem; }\n"
    navbar_tsx = "import React from 'react';\nconst navItems = [{ name: 'Home', path: '/' }, { name: 'Pricing', path: '/pricing' }];\nexport default function Navbar(){return <header><a className='brand'>NovaCloud</a></header>;}\n"
    footer_tsx = "export default function Footer(){return <footer><p>NovaCloud Inc.</p></footer>;}\n"
    app_tsx = "import Navbar from './components/Navbar';\nimport Footer from './components/Footer';\nimport Broken from './MissingCard';\nexport default function App(){return <main><Navbar /><Footer /></main>;}\n"

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("frontend/src/styles/theme.css", theme_css)
        z.writestr("frontend/src/components/Navbar.tsx", navbar_tsx)
        z.writestr("frontend/src/components/Footer.tsx", footer_tsx)
        z.writestr("frontend/src/App.tsx", app_tsx)
        z.writestr("frontend/src/main.tsx", "import App from './App';\n")
    blob = StoredFile(storage_key="studio-projects/reactdiag.zip", original_filename="reactdiag.zip", content_type="application/zip", data=out.getvalue(), size=len(out.getvalue()))
    db.add(blob); await db.flush()
    template = Template(title="NovaCloud", slug="novacloud", short_description="React", description="React", price=0, category_id=cat.id, seller_id=user.id,
                        framework=TemplateFramework.REACT, thumbnail_url="", status=TemplateStatus.DRAFT, template_origin="custom_draft", is_marketplace=False,
                        download_assets={"zip": f"/api/v1/files/{blob.id}"})
    db.add(template); await db.commit()
    headers = {"Authorization": "Bearer " + create_access_token(subject=str(user.id))}

    ext = await client.get(f"/api/v1/preview/live/{template.id}/extracted-data", headers=headers)
    assert ext.status_code == 200, ext.text
    payload = ext.json()
    assert payload["tokens"]["--bg-canvas"] == "#0b0f19"
    assert payload["sections"]["navbar"]["navLinks"] == ["Home", "Pricing"]
    assert payload["build_verified"] is False
    assert any("MissingCard" in d["message"] for d in payload["diagnostics"])

    color_res = await client.post(f"/api/v1/preview/live/{template.id}/apply-theme-color", headers=headers, json={"tokens": {"--btn-primary-bg": "#ff6b2b"}})
    assert color_res.status_code == 200, color_res.text
    assert color_res.json()["tokens"]["--bg-canvas"] == "#0b0f19"
    assert color_res.json()["tokens"]["--btn-primary-bg"] == "#ff6b2b"
    updated_theme = (await read_files(db, template))["frontend/src/styles/theme.css"].decode("utf-8")
    assert ".studio-card-surface" in updated_theme
    assert "!important" not in updated_theme


async def test_canvas_node_navbar_edit_syncs_sibling_html_and_clean_url(client, db, tmp_path, monkeypatch):
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    (tmp_path / "projects").mkdir()
    (tmp_path / "tmp").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    user = User(email="navsync@example.com", username="navsync", role="seller", subscription_tier="extreme", ai_credits=50, is_active=True, is_email_verified=True)
    cat = Category(name="NavSync", slug="navsync")
    db.add_all([user, cat]); await db.flush()

    nav_partial = '<header><a class="brand" href="index.html">OldBrand</a><nav><a href="about.html">About</a></nav></header>'
    index_html = f"<!DOCTYPE html><html><head></head><body>{nav_partial}<main><h1>Home</h1></main></body></html>"
    about_html = f"<!DOCTYPE html><html><head></head><body>{nav_partial}<main><h1>About Us</h1></main></body></html>"
    binary = b"\x89PNG\r\n\x1a\nbinarypayload"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("index.html", index_html)
        z.writestr("about.html", about_html)
        z.writestr("partials/navbar.html", nav_partial)
        z.writestr("assets/hero.png", binary)
    blob = StoredFile(storage_key="studio-projects/navsync.zip", original_filename="navsync.zip", content_type="application/zip", data=out.getvalue(), size=len(out.getvalue()))
    db.add(blob); await db.flush()
    template = Template(title="NavSync", slug="navsync-draft", short_description="NavSync", description="NavSync", price=0, category_id=cat.id, seller_id=user.id,
                        framework=TemplateFramework.HTML, thumbnail_url="", status=TemplateStatus.DRAFT, template_origin="custom_draft", is_marketplace=False,
                        download_assets={"zip": f"/api/v1/files/{blob.id}"})
    db.add(template); await db.commit()
    headers = {"Authorization": "Bearer " + create_access_token(subject=str(user.id))}

    # Clean URL preview serves normalized anchors using the resolved relative HTML path ("about.html")
    clean_live = await client.get(f"/api/v1/preview/live/{template.id}/about", headers=headers)
    assert clean_live.status_code == 200
    assert 'data-studio-file="about.html"' in clean_live.text
    assert 'id="studio-canvas-inspector"' in clean_live.text
    assert 'STUDIO_CANVAS_READY' in clean_live.text
    assert 'beginMoveDrag' in clean_live.text
    assert 'pointercancel' in clean_live.text
    assert 'deleteElement' in clean_live.text
    assert 'STUDIO_NODE_DELETE_REQUEST' in clean_live.text

    about_brand = next(n for n in source_nodes(about_html, "about.html") if n["tag"] == "a" and n["text"] == "OldBrand")
    res = await client.post(
        f"/api/v1/preview/live/{template.id}/edit-manual",
        headers=headers,
        json={"is_auto_save": True, "node_edits": [{"file": "about.html", "node_id": about_brand["id"], "section_id": "navbar", "value": "NewBrand"}]},
    )
    assert res.status_code == 200, res.text
    draft_files = await read_files(db, template)
    assert b"NewBrand" in draft_files["about.html"]
    assert b"NewBrand" in draft_files["index.html"]
    assert b"NewBrand" in draft_files["partials/navbar.html"]
    assert draft_files["assets/hero.png"] == binary

    # /find-replace and /ai-debug keep incremental storage intact
    fr = await client.post(f"/api/v1/preview/live/{template.id}/find-replace", headers=headers, json={"find_text": "About Us", "replace_text": "About NewBrand"})
    assert fr.status_code == 200, fr.text
    assert b"About NewBrand" in (await read_files(db, template))["about.html"]
    with zipfile.ZipFile(io.BytesIO(await export_archive(db, template))) as exported:
        assert exported.read("assets/hero.png") == binary
        assert b"data-studio-" not in exported.read("about.html")


async def test_canvas_style_and_reorder_persist_and_export_cleanly(client, db, tmp_path, monkeypatch):
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    (tmp_path / "projects").mkdir()
    (tmp_path / "tmp").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    user = User(email="stylereorder@example.com", username="stylereorder", role="seller", subscription_tier="extreme", ai_credits=50, is_active=True, is_email_verified=True)
    cat = Category(name="StyleReorder", slug="stylereorder")
    db.add_all([user, cat]); await db.flush()

    html_src = "<!DOCTYPE html><html><head></head><body><section><h1>Hero Headline</h1><p>Subtitle copy</p></section></body></html>"
    binary = b"\x89PNG\r\n\x1a\nbinarycheck"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("index.html", html_src)
        z.writestr("assets/logo.png", binary)
    blob = StoredFile(storage_key="studio-projects/stylereorder.zip", original_filename="stylereorder.zip", content_type="application/zip", data=out.getvalue(), size=len(out.getvalue()))
    db.add(blob); await db.flush()
    template = Template(title="StyleReorder", slug="stylereorder", short_description="S", description="S", price=0, category_id=cat.id, seller_id=user.id,
                        framework=TemplateFramework.HTML, thumbnail_url="", status=TemplateStatus.DRAFT, template_origin="custom_draft", is_marketplace=False,
                        download_assets={"zip": f"/api/v1/files/{blob.id}"})
    db.add(template); await db.commit()
    headers = {"Authorization": "Bearer " + create_access_token(subject=str(user.id))}

    h1_node = next(n for n in source_nodes(html_src, "index.html") if n["tag"] == "h1")
    r_style = await client.post(
        f"/api/v1/preview/live/{template.id}/edit-manual",
        headers=headers,
        json={
            "is_auto_save": True,
            "node_edits": [
                {
                    "file": "index.html",
                    "node_id": h1_node["id"],
                    "operation": "style",
                    "breakpoint": "mobile",
                    "styles": {"fontFamily": "Poppins", "fontSize": "34px", "textAlign": "center", "width": "420px"},
                }
            ],
        },
    )
    assert r_style.status_code == 200, r_style.text
    draft_files = await read_files(db, template)
    layout_css = draft_files["assets/css/studio-layout.css"].decode("utf-8")
    assert "Poppins" in layout_css and "font-size: 34px;" in layout_css and "text-align: center;" in layout_css

    p_node = next(n for n in source_nodes(draft_files["index.html"].decode("utf-8"), "index.html") if n["tag"] == "p")
    r_move = await client.post(
        f"/api/v1/preview/live/{template.id}/edit-manual",
        headers=headers,
        json={"is_auto_save": True, "node_edits": [{"file": "index.html", "node_id": p_node["id"], "operation": "reorder", "direction": "up"}]},
    )
    assert r_move.status_code == 200, r_move.text
    with zipfile.ZipFile(io.BytesIO(await export_archive(db, template))) as exported:
        exported_html = exported.read("index.html").decode("utf-8")
        assert b"data-studio-" not in exported_html.encode("utf-8")
        assert exported_html.index("<p>") < exported_html.index("<h1")
        assert "st-" in exported_html
        assert exported.read("assets/logo.png") == binary


async def test_canvas_delete_element_and_undo_restore(client, db, tmp_path, monkeypatch):
    monkeypatch.setattr(local_project_manager, "base_dir", tmp_path / "projects")
    (tmp_path / "projects").mkdir()
    (tmp_path / "tmp").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    user = User(email="delundo@example.com", username="delundo", role="seller", subscription_tier="extreme", ai_credits=50, is_active=True, is_email_verified=True)
    cat = Category(name="DelUndo", slug="delundo")
    db.add_all([user, cat]); await db.flush()

    html_src = '<!DOCTYPE html><html><head></head><body><section><h1>Keep Title</h1><img src="assets/banner.png" alt="Banner" /><p>Keep copy</p></section></body></html>'
    binary = b"\x89PNG\r\n\x1a\ndeleteundo"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("index.html", html_src)
        z.writestr("assets/banner.png", binary)
    blob = StoredFile(storage_key="studio-projects/delundo.zip", original_filename="delundo.zip", content_type="application/zip", data=out.getvalue(), size=len(out.getvalue()))
    db.add(blob); await db.flush()
    template = Template(title="DelUndo", slug="delundo", short_description="D", description="D", price=0, category_id=cat.id, seller_id=user.id,
                        framework=TemplateFramework.HTML, thumbnail_url="", status=TemplateStatus.DRAFT, template_origin="custom_draft", is_marketplace=False,
                        download_assets={"zip": f"/api/v1/files/{blob.id}"})
    db.add(template); await db.commit()
    headers = {"Authorization": "Bearer " + create_access_token(subject=str(user.id))}

    img_node = next(n for n in source_nodes(html_src, "index.html") if n["tag"] == "img")
    r_del = await client.post(
        f"/api/v1/preview/live/{template.id}/edit-manual",
        headers=headers,
        json={"is_auto_save": True, "node_edits": [{"file": "index.html", "node_id": img_node["id"], "operation": "delete"}]},
    )
    assert r_del.status_code == 200, r_del.text
    after_del = (await read_files(db, template))["index.html"].decode("utf-8")
    assert "assets/banner.png" not in after_del
    assert "Keep Title" in after_del and "Keep copy" in after_del

    r_undo = await client.post(f"/api/v1/preview/live/{template.id}/undo-revision", headers=headers)
    assert r_undo.status_code == 200, r_undo.text
    assert r_undo.json()["status"] == "success"
    restored_html = (await read_files(db, template))["index.html"].decode("utf-8")
    assert "assets/banner.png" in restored_html
    assert (await read_files(db, template))["assets/banner.png"] == binary


