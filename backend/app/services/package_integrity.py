"""Deterministic, non-executing checks for the files customers actually receive."""
import posixpath
import re
import zipfile
from urllib.parse import unquote, urlsplit


class ProjectZipFile(zipfile.ZipFile):
    def writestr(self, name, data, *args, **kwargs):
        name = name.replace("\\", "/")
        if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in name.split("/"):
            raise ValueError(f"Unsafe generated package path: {name}")
        name = posixpath.normpath(name)
        encoded = data.encode("utf-8") if isinstance(data, str) else data
        if name in self.namelist():
            if self.read(name) == encoded:
                return
            raise ValueError(f"Conflicting generated files at {name}")
        return super().writestr(name, encoded, *args, **kwargs)


def rebase_css(css, document_path, stylesheet_path):
    def replace(match):
        value = match.group(2).strip()
        if not value or value.startswith(("/", "#")) or urlsplit(value).scheme:
            return match.group(0)
        target = posixpath.normpath(posixpath.join(posixpath.dirname(document_path), value))
        relative = posixpath.relpath(target, posixpath.dirname(stylesheet_path))
        return f"url({match.group(1)}{relative}{match.group(1)})"
    return re.sub(r"url\(\s*(['\"]?)([^)'\"]+)\1\s*\)", replace, css)


def package_reference_issues(bundle):
    names = set(bundle.namelist())
    findings = []
    for name in names:
        if not name.endswith((".html", ".css")):
            continue
        # Framework source is checked by its production compiler, not as static output.
        if name.startswith("frontend/"):
            continue
        source = bundle.read(name).decode("utf-8", errors="replace")
        # Strip inline data: URIs before scanning CSS url(...) so SVG fragment refs like
        # url(%23wmGrad) inside data:image/svg+xml,... are never mistaken for missing files.
        css_for_scan = re.sub(r"url\(\s*(['\"]?)data:[^)]+\)", "url()", source, flags=re.IGNORECASE) if name.endswith(".css") else source
        refs = re.findall(r"(?:src|href)\s*=\s*['\"]([^'\"]+)['\"]", source, re.I) if name.endswith(".html") else []
        refs += [m[1] for m in re.findall(r"url\(\s*(['\"]?)([^)'\"]+)\1\s*\)", css_for_scan)]
        for ref in refs:
            url = urlsplit(ref)
            if url.scheme or url.netloc or not url.path or ref.startswith(("#", "//", "%23", "data:")):
                continue
            path = unquote(url.path)
            if not path or path.startswith(("#", "data:")):
                continue
            # Partials (partials/navbar.html, partials/footer.html) are root-injected fragments,
            # so their relative links resolve against the package root rather than partials/.
            base_dir = "" if name.startswith("partials/") else posixpath.dirname(name)
            target = posixpath.normpath(path.lstrip("/") if path.startswith("/") else posixpath.join(base_dir, path))
            if target not in names and posixpath.join(target, "index.html") not in names:
                findings.append(f"{name}: missing local reference {ref}")
    return sorted(set(findings))
