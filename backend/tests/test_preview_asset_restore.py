"""Regression tests for preview image replacement backups and revoke/restore."""
import io
import shutil
import tempfile
import uuid
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from app.core.local_project_manager import local_project_manager
from app.core.security import create_access_token
from app.models.category import Category
from app.models.stored_file import StoredFile
from app.models.template import Template, TemplateFramework, TemplateStatus
from app.models.user import User


def _make_png(color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buf, format="PNG")
    return buf.getvalue()


async def _seed_user_and_category(db):
    user = User(
        email=f"asset-tester-{uuid.uuid4().hex[:6]}@example.com",
        username=f"tester_{uuid.uuid4().hex[:6]}",
        role="seller",
        subscription_tier="extreme",
        ai_credits=100,
        is_active=True,
        is_email_verified=True,
    )
    category = Category(name="AssetTest", slug=f"asset-test-{uuid.uuid4().hex[:6]}")
    db.add_all([user, category])
    await db.flush()
    return user, category


@pytest.mark.asyncio
async def test_zip_only_replace_survives_temp_wipe_and_sequential_replace(client, db, tmp_path, monkeypatch):
    """Replace from a DB ZIP-only template, wipe %TEMP%, replace twice, then revoke back to original."""
    proj_base = tmp_path / "projects"
    temp_dir = tmp_path / "temp_a"
    proj_base.mkdir()
    temp_dir.mkdir()
    monkeypatch.setattr(local_project_manager, "base_dir", proj_base)
    monkeypatch.setattr(tempfile, "tempdir", str(temp_dir))

    orig_png = _make_png((255, 0, 0))
    upload_1 = _make_png((0, 255, 0))
    upload_2 = _make_png((0, 0, 255))
    assert orig_png != upload_1 != upload_2

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("index.html", '<html><body><img src="/assets/hero.png" /></body></html>')
        zf.writestr("assets/hero.png", orig_png)
        zf.writestr("dist/assets/hero.png", orig_png)

    user, category = await _seed_user_and_category(db)
    blob = StoredFile(
        storage_key="tests/zip-only.zip",
        original_filename="zip-only.zip",
        data=buf.getvalue(),
        content_type="application/zip",
        size=len(buf.getvalue()),
    )
    db.add(blob)
    await db.flush()

    root = Template(
        title="Zip Hero",
        slug=f"zip-hero-{uuid.uuid4().hex[:6]}",
        description="Zip-only test",
        short_description="Zip-only",
        category_id=category.id,
        seller_id=user.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/thumb.png",
        status=TemplateStatus.PUBLISHED,
        price=0,
        template_origin="marketplace",
        is_marketplace=True,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(root)
    await db.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}

    # 1st replace forks draft automatically and saves persistent backup from DB ZIP before mutating it
    r1 = await client.post(
        f"/api/v1/preview/live/{root.id}/assets/replace",
        headers=headers,
        data={"target_rel_path": "assets/hero.png"},
        files={"file": ("upload1.png", upload_1, "image/png")},
    )
    assert r1.status_code == 200, r1.text
    draft_id = r1.json().get("template_id") or r1.json()["preview_url"].split("/preview/live/")[1].split("/")[0].split("~")[0]

    # Simulate temp wipe between requests
    shutil.rmtree(temp_dir, ignore_errors=True)
    temp_dir.mkdir(parents=True, exist_ok=True)

    # Asset listing still shows has_backup=True via persistent backup
    listed = await client.get(f"/api/v1/preview/live/{draft_id}/assets", headers=headers)
    assert listed.status_code == 200, listed.text
    hero_item = next(a for a in listed.json()["assets"] if a["rel_path"] == "assets/hero.png")
    assert hero_item["has_backup"] is True

    # 2nd replace must keep the ORIGINAL (not upload_1) in backup
    r2 = await client.post(
        f"/api/v1/preview/live/{draft_id}/assets/replace",
        headers=headers,
        data={"target_rel_path": "assets/hero.png"},
        files={"file": ("upload2.png", upload_2, "image/png")},
    )
    assert r2.status_code == 200, r2.text

    # Wipe temp again before revoke
    shutil.rmtree(temp_dir, ignore_errors=True)
    temp_dir.mkdir(parents=True, exist_ok=True)

    # Revoke back to original PNG even though ZIP also had dist/assets/hero.png
    res = await client.post(
        f"/api/v1/preview/live/{draft_id}/assets/restore",
        headers=headers,
        json={"target_rel_path": "assets/hero.png"},
    )
    assert res.status_code == 200, res.text

    # Verify restored bytes in live preview, incremental draft store + exported ZIP, and has_backup=False
    served = await client.get(f"/api/v1/preview/live/{draft_id}/assets/hero.png", headers=headers)
    assert served.status_code == 200
    assert served.content == orig_png

    from app.services.editor_drafts import read_files, export_archive
    draft = await db.get(Template, uuid.UUID(draft_id))
    assert (await read_files(db, draft))["assets/hero.png"] == orig_png
    with zipfile.ZipFile(io.BytesIO(await export_archive(db, draft)), "r") as zf:
        assert zf.read("assets/hero.png") == orig_png

    listed_after = await client.get(f"/api/v1/preview/live/{draft_id}/assets", headers=headers)
    assert listed_after.status_code == 200
    hero_after = next(a for a in listed_after.json()["assets"] if a["rel_path"] == "assets/hero.png")
    assert hero_after["has_backup"] is False


@pytest.mark.asyncio
async def test_external_code_ref_replace_and_revoke(client, db, tmp_path, monkeypatch):
    """External CDN image replacement saves code_ref sidecar and revokes HTML + ZIP back cleanly."""
    proj_base = tmp_path / "projects"
    temp_dir = tmp_path / "temp_b"
    proj_base.mkdir()
    temp_dir.mkdir()
    monkeypatch.setattr(local_project_manager, "base_dir", proj_base)
    monkeypatch.setattr(tempfile, "tempdir", str(temp_dir))

    external_url = "https://cdn.example.com/photos/banner.jpg"
    html_orig = f'<html><body><img src="{external_url}" alt="Banner" /></body></html>'
    replacement = _make_png((30, 144, 255))

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("index.html", html_orig)

    user, category = await _seed_user_and_category(db)
    blob = StoredFile(
        storage_key="tests/ext-ref.zip",
        original_filename="ext-ref.zip",
        data=buf.getvalue(),
        content_type="application/zip",
        size=len(buf.getvalue()),
    )
    db.add(blob)
    await db.flush()

    draft = Template(
        title="CDN Draft",
        slug=f"cdn-draft-{uuid.uuid4().hex[:6]}",
        description="External CDN ref test",
        short_description="External CDN",
        category_id=category.id,
        seller_id=user.id,
        framework=TemplateFramework.HTML,
        thumbnail_url="https://example.com/thumb.png",
        status=TemplateStatus.DRAFT,
        price=0,
        template_origin="custom_draft",
        is_marketplace=False,
        download_assets={"zip": f"/api/v1/files/{blob.id}"},
    )
    db.add(draft)
    await db.commit()

    headers = {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}

    listed = await client.get(f"/api/v1/preview/live/{draft.id}/assets", headers=headers)
    assert listed.status_code == 200
    ext_asset = listed.json()["assets"][0]
    assert ext_asset["code_ref"] == external_url
    rel_path = ext_asset["rel_path"]

    rep = await client.post(
        f"/api/v1/preview/live/{draft.id}/assets/replace",
        headers=headers,
        data={"target_rel_path": rel_path, "code_ref": external_url},
        files={"file": ("custom.png", replacement, "image/png")},
    )
    assert rep.status_code == 200, rep.text

    # After replacing, listing shows synthesized asset with has_backup=True
    listed_mid = await client.get(f"/api/v1/preview/live/{draft.id}/assets", headers=headers)
    assert listed_mid.status_code == 200
    mid_item = next(a for a in listed_mid.json()["assets"] if a["rel_path"] == rel_path)
    assert mid_item["has_backup"] is True

    # Revoke back to external URL
    res = await client.post(
        f"/api/v1/preview/live/{draft.id}/assets/restore",
        headers=headers,
        json={"target_rel_path": rel_path},
    )
    assert res.status_code == 200, res.text
    assert res.json().get("restored_code_ref") == external_url

    from app.services.editor_drafts import read_files, export_archive
    await db.refresh(draft)
    draft_files = await read_files(db, draft)
    assert external_url in draft_files["index.html"].decode("utf-8")
    assert rel_path not in draft_files
    with zipfile.ZipFile(io.BytesIO(await export_archive(db, draft)), "r") as zf:
        assert external_url in zf.read("index.html").decode("utf-8")
        assert rel_path not in zf.namelist()

    listed_final = await client.get(f"/api/v1/preview/live/{draft.id}/assets", headers=headers)
    assert listed_final.status_code == 200
    final_item = listed_final.json()["assets"][0]
    assert final_item["code_ref"] == external_url
    assert final_item["has_backup"] is False
