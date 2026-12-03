"""Filesystem copy helpers for untrusted project artifacts."""

import os
import shutil
from pathlib import Path
from typing import Any


def copytree_without_symlinks(src: str | os.PathLike[str], dst: str | os.PathLike[str], **kwargs: Any) -> str:
    """Copy a project tree only when it contains no symlinks.

    Project bundles can be uploaded by users. Rejecting links prevents copytree's
    default dereference behavior from copying files outside the selected project.
    """
    raw_source = Path(src)
    if raw_source.is_symlink():
        raise ValueError("Project artifact root cannot be a symbolic link")
    source = raw_source.resolve(strict=True)
    for root, dirs, files in os.walk(source, followlinks=False):
        for name in (*dirs, *files):
            entry = Path(root) / name
            if entry.is_symlink():
                raise ValueError(f"Symbolic links are not allowed in project artifacts: {entry.relative_to(source)}")
            resolved = entry.resolve(strict=True)
            try:
                resolved.relative_to(source)
            except ValueError as exc:
                raise ValueError("Project artifact contains a path outside its root") from exc
    return shutil.copytree(source, dst, **kwargs)
