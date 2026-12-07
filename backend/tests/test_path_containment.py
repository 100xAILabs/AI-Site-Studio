"""Regression tests for F-11 symlink-safe copying and F-12 path containment."""

import io
import os
import stat
import zipfile
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.core.safe_copy import copytree_without_symlinks
from app.services.security_scanner import security_scanner


def test_copytree_without_symlinks_rejects_symlinks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    (src / "index.html").write_text("<h1>ok</h1>", encoding="utf-8")
    outside = tmp_path / "secret.txt"
    outside.write_text("TOP_SECRET", encoding="utf-8")

    link = src / "leak.txt"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        # Windows without Developer Mode blocks unprivileged os.symlink; simulate a symlink entry
        link.write_text("placeholder", encoding="utf-8")
        orig_is_symlink = Path.is_symlink

        def _fake_is_symlink(self: Path) -> bool:
            if self == link:
                return True
            return orig_is_symlink(self)

        monkeypatch.setattr(Path, "is_symlink", _fake_is_symlink)

    with pytest.raises(ValueError, match="Symbolic links"):
        copytree_without_symlinks(src, dst)
    assert not dst.exists()


def test_zip_extract_rejects_symlinks_and_traversal(tmp_path: Path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("index.html", "<h1>Hello</h1>")
        zf.writestr("../evil.txt", "pwned")
        symlink_info = zipfile.ZipInfo("bad_link.txt")
        symlink_info.create_system = 3  # Unix
        symlink_info.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(symlink_info, "/etc/passwd")

    buf.seek(0)
    extract_dir = tmp_path / "extracted"
    extract_dir.mkdir()
    purged = security_scanner._sanitize_extract_zip_stream(buf, extract_dir)

    assert (extract_dir / "index.html").exists()
    assert not (tmp_path / "evil.txt").exists()
    assert not (extract_dir / "bad_link.txt").exists()
    assert "../evil.txt" in purged
    assert "bad_link.txt" in purged


@pytest.mark.asyncio
async def test_thumbnail_rejects_traversal_id_and_serves_valid_svg(client: AsyncClient):
    bad_res = await client.get("/api/v1/preview/thumbnail/..%2F..%2Fevil.svg")
    assert bad_res.status_code in (400, 404)

    dot_res = await client.get("/api/v1/preview/thumbnail/bad.id.with.dots.svg")
    assert dot_res.status_code == 400

    ok_res = await client.get("/api/v1/preview/thumbnail/valid-template-123.svg")
    assert ok_res.status_code == 200
    assert ok_res.headers.get("content-type", "").startswith("image/svg+xml")
    assert ok_res.headers.get("x-content-type-options") == "nosniff"
    assert "sandbox" in (ok_res.headers.get("content-security-policy") or "")
