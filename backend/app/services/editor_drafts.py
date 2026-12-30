"""Incremental draft records; ZIP compression happens only at archive boundaries."""
import io
import uuid
import zipfile
import tempfile
import os
from pathlib import Path
from sqlalchemy import select
from app.models.stored_file import StoredFile
from app.models.template import TemplateStatus
from app.core.local_project_manager import _clean_rel_path, _contained_path, local_project_manager
from app.services.editor_nodes import strip_editor_attributes

TEXT = (".html", ".htm", ".jsx", ".tsx", ".js", ".ts", ".css", ".scss", ".vue", ".svelte", ".json", ".py", ".md", ".txt", ".yaml", ".yml")


async def read_files(db, template):
    from app.core.storage import storage
    assets = template.download_assets or {}
    base_id = storage._parse_file_id(assets.get("zip", ""))
    if not base_id:
        raise ValueError("Draft source archive is unavailable")
    stored = await storage.get_file(db, base_id)
    if not stored:
        raise ValueError("Draft source archive is unavailable")
    from app.services.editor_safety import validate_editor_archive
    validate_editor_archive(stored[0])
    with zipfile.ZipFile(io.BytesIO(stored[0])) as archive:
        files = {n: archive.read(n) for n in archive.namelist() if not n.endswith("/") and _clean_rel_path(n)}
    overlays = assets.get("_draft_files", {})
    if overlays:
        ids = [uuid.UUID(value) for value in overlays.values()]
        records = (await db.execute(select(StoredFile).where(StoredFile.id.in_(ids)))).scalars().all()
        by_id = {str(r.id): r for r in records}
        for name, record_id in overlays.items():
            row = by_id.get(record_id)
            if not _clean_rel_path(name) or row is None or not row.storage_key.startswith(f"templates/{template.id}/draft/"):
                raise ValueError("Draft file record is unavailable")
            files[name] = row.data
    for name in assets.get("_draft_deleted", []):
        files.pop(name, None)
    return files


async def persist_changes(db, template, changed, *, deleted=(), instruction="Editor update", create_revision=True):
    if template.status != TemplateStatus.DRAFT or template.template_origin == "studio":
        raise ValueError("Open a private draft before editing")
    current = await read_files(db, template)
    changes = {}
    for name, content in changed.items():
        if not _clean_rel_path(name):
            raise ValueError("Unsafe draft file path")
        data = content.encode() if isinstance(content, str) else bytes(content)
        if data != current.get(name):
            changes[name] = data
    removed = {n for n in deleted if n in current}
    if not changes and not removed:
        return []
    assets = dict(template.download_assets or {})
    overlays = dict(assets.get("_draft_files", {}))
    tombstones = set(assets.get("_draft_deleted", []))
    history = list(assets.get("_draft_history", []))
    # Revision metadata references immutable per-file blobs, never copies media.
    history.append({"files": dict(overlays), "deleted": sorted(tombstones)})
    for name, data in changes.items():
        row = StoredFile(storage_key=f"templates/{template.id}/draft/{uuid.uuid4().hex}",
                         original_filename=name.rsplit("/", 1)[-1][:255], content_type="application/octet-stream",
                         data=data, size=len(data))
        db.add(row)
        await db.flush()
        overlays[name] = str(row.id)
        tombstones.discard(name)
    for name in removed:
        overlays.pop(name, None)
        tombstones.add(name)
    assets.update(_draft_files=overlays, _draft_deleted=sorted(tombstones), _draft_history=history,
                  _draft_revision=uuid.uuid4().hex, build_verified=False)
    template.download_assets = assets
    db.add(template)
    await db.flush()
    template._studio_pending_patch = (current, changes, removed, instruction, create_revision)
    return sorted(set(changes) | removed)


async def commit_draft(db, template):
    """Commit all changed records atomically before exposing the workspace cache."""
    await db.commit()
    pending = getattr(template, "_studio_pending_patch", None)
    if pending is None:
        return
    current, changes, removed, instruction, create_revision = pending
    _sync_workspace(template, current, changes, removed, instruction, create_revision)
    del template._studio_pending_patch


def _sync_workspace(template, current, changes, removed, instruction, create_revision):
    slug_or_id = template.slug or str(template.id)
    root = local_project_manager.get_local_project_dir(slug_or_id, version="latest")
    if root is None and slug_or_id != str(template.id):
        root = local_project_manager.get_local_project_dir(str(template.id), version="latest")
    if root is None:
        local_project_manager.save_initial_project(template.id, slug_or_id, current, title=template.title)
    local_project_manager.patch_project_files(template.id, changes, slug=template.slug or "",
                                              instruction=instruction, create_revision=create_revision,
                                              deleted_files=removed)
    preview = Path(tempfile.gettempdir()) / "ai_site_studio" / "live_previews" / str(template.id)
    seeding = not preview.exists() or not any(preview.iterdir())
    preview.mkdir(parents=True, exist_ok=True)
    # Materialize unchanged assets only when initializing an empty preview cache;
    # subsequent saves write exclusively changed files so untouched mtimes remain intact.
    if seeding:
        seed_map = {k: v for k, v in current.items() if k not in removed and not k.startswith(".studio_trash/")}
        seed_map.update({k: v for k, v in changes.items() if not k.startswith(".studio_trash/")})
        to_write = seed_map
    else:
        to_write = changes
    is_flattened_root = (
        any((preview / p).exists() for p in ("index.html", "index.htm"))
        and any("/" in k and not (preview / k.split("/", 1)[0]).exists() for k in to_write)
    )
    for name, data in to_write.items():
        if name.startswith(".studio_trash/"):
            continue
        target = _contained_path(preview, name)
        if "/" in name and target is not None and not target.exists():
            flattened = _contained_path(preview, name.split("/", 1)[1])
            prefix = name.split("/", 1)[0]
            if flattened is not None and (flattened.is_file() or (is_flattened_root and not (preview / prefix).exists())):
                target = flattened
        if target is None:
            raise ValueError("Unsafe preview cache path")
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, staged = tempfile.mkstemp(dir=target.parent, prefix=".studio-write-")
        try:
            with os.fdopen(fd, "wb") as output:
                output.write(data)
            os.replace(staged, target)
        finally:
            if os.path.exists(staged):
                os.unlink(staged)
    for name in removed:
        target = _contained_path(preview, name)
        if "/" in name and (target is None or not target.exists()):
            flattened = _contained_path(preview, name.split("/", 1)[1])
            if flattened is not None and flattened.is_file():
                target = flattened
        if target and target.is_file():
            target.unlink()


async def undo_changes(db, template, *, revoke=False):
    assets = dict(template.download_assets or {})
    history = list(assets.get("_draft_history", []))
    if not history and not revoke:
        return False
    current = await read_files(db, template)
    previous = {"files": {}, "deleted": []} if revoke else history.pop()
    assets.update(_draft_files=previous["files"], _draft_deleted=previous["deleted"],
                  _draft_history=[] if revoke else history, _draft_revision=uuid.uuid4().hex, build_verified=False)
    template.download_assets = assets
    restored = await read_files(db, template)
    changes = {p: c for p, c in restored.items() if current.get(p) != c}
    removed = set(current) - set(restored)
    template._studio_pending_patch = (current, changes, removed, "Revoke edits" if revoke else "Undo edit", False)
    await commit_draft(db, template)
    return True


def archive_files(files, *, clean=True):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for name, content in files.items():
            if not _clean_rel_path(name):
                raise ValueError("Unsafe draft file path")
            if clean and name.startswith(".studio_trash/"):
                continue
            data = content.encode() if isinstance(content, str) else content
            if clean and name.endswith((".html", ".htm", ".jsx", ".tsx")):
                data = strip_editor_attributes(data.decode("utf-8")).encode()
            archive.writestr(name, data)
    return output.getvalue()


async def export_archive(db, template, *, clean=True):
    return archive_files(await read_files(db, template), clean=clean)
