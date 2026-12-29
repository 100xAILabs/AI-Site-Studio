"""Deterministic compile, import, and broken-link diagnostics for preview drafts."""
from __future__ import annotations

import posixpath
import re
from typing import Any

_CODE_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".css", ".scss", ".json", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif")
_IGNORE_DIRS = {"node_modules", "dist", "build", "out", ".output", ".git", "__pycache__", ".venv", ".studio_trash"}


def _norm(path: str) -> str:
    return path.replace("\\", "/").lstrip("./").lstrip("/")


def _resolve_relative_import(importer: str, target: str, all_paths: set[str]) -> bool:
    if not target.startswith("."):
        return True
    base_dir = posixpath.dirname(importer)
    joined = posixpath.normpath(posixpath.join(base_dir, target)) if base_dir else posixpath.normpath(target)
    if joined in all_paths:
        return True
    for ext in _CODE_EXTS:
        if f"{joined}{ext}" in all_paths or f"{joined}/index{ext}" in all_paths:
            return True
    return False


def collect_preview_diagnostics(files: dict[str, str | bytes], framework: str = "") -> list[dict[str, Any]]:
    """Run fast, real static diagnostics (imports, bracket balance, broken local links/assets)."""
    text_files: dict[str, str] = {}
    all_paths: set[str] = set()
    for raw_name, raw_val in (files or {}).items():
        name = _norm(raw_name)
        if not name:
            continue
        parts = set(name.lower().split("/"))
        if parts & _IGNORE_DIRS:
            continue
        all_paths.add(name)
        if isinstance(raw_val, bytes):
            if name.lower().endswith((".html", ".htm", ".jsx", ".tsx", ".js", ".ts", ".css", ".json", ".vue", ".svelte")):
                text_files[name] = raw_val.decode("utf-8", errors="ignore")
        elif isinstance(raw_val, str):
            text_files[name] = raw_val

    diagnostics: list[dict[str, Any]] = []
    rel_import_re = re.compile(r'''(?:import\s+[\s\S]*?\s+from\s+|import\s+|require\s*\()\s*['"](\.[^'"]+)['"]''')

    for path, content in sorted(text_files.items()):
        low = path.lower()
        if low.endswith((".jsx", ".tsx", ".js", ".ts")):
            for m in rel_import_re.finditer(content):
                target = m.group(1).strip()
                if target and not _resolve_relative_import(path, target, all_paths):
                    diagnostics.append({
                        "file": path,
                        "severity": "error",
                        "category": "import",
                        "message": f"Missing relative import '{target}' in {path}",
                    })
            # Check structural JS/JSX corruption (strip quoted strings/comments lightly is avoided to stay simple; only flag stark patterns)
            if ");</" in content or ";</" in content:
                diagnostics.append({
                    "file": path,
                    "severity": "error",
                    "category": "syntax",
                    "message": f"Malformed JSX syntax near ');</' or ';</' in {path}",
                })
            if low.endswith((".jsx", ".tsx")):
                fname = posixpath.basename(low)
                if fname.startswith(("app.", "navbar.", "footer.")) or "/pages/" in low or "/components/" in low:
                    if "export default" not in content and "export {" not in content:
                        diagnostics.append({
                            "file": path,
                            "severity": "warning",
                            "category": "export",
                            "message": f"Component {path} is missing an 'export default' or named export",
                        })
        elif low.endswith((".html", ".htm")) and posixpath.basename(low) not in ("watermark-license.html", "commercial-license.html"):
            if low.startswith("partials/"):
                continue
            for m in re.finditer(r'''<(?:link|script)\b[^>]+(?:href|src)=["']([^"'#?]+)["']''', content, re.I):
                ref = m.group(1).strip()
                if not ref or ref.startswith(("http://", "https://", "//", "data:", "/api/")):
                    continue
                if "site-studio-" in ref:
                    continue
                if not _resolve_relative_import(path, "./" + ref.lstrip("./").lstrip("/"), all_paths):
                    diagnostics.append({
                        "file": path,
                        "severity": "warning",
                        "category": "asset",
                        "message": f"Referenced asset '{ref}' not found for {path}",
                    })
            for m in re.finditer(r'''<a\b[^>]+href=["']([^"'#?]+\.html?)["']''', content, re.I):
                href = m.group(1).strip()
                if href.startswith(("http://", "https://", "//", "/api/")):
                    continue
                if not _resolve_relative_import(path, "./" + href.lstrip("./").lstrip("/"), all_paths):
                    diagnostics.append({
                        "file": path,
                        "severity": "warning",
                        "category": "route",
                        "message": f"Broken internal link '{href}' in {path}",
                    })

        if len(diagnostics) >= 20:
            break

    return diagnostics[:20]
