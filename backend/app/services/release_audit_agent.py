"""Release Audit & Fix Agent — post-generation pre-package analyzer & auto-healer."""

from __future__ import annotations

import ast
import json
import logging
import re
from typing import Any

from app.services.ai_service import ai_service, clean_code_response, repair_truncated_html, repair_truncated_jsx
from app.services.shared_shell import (
    heal_common_static_html_bugs,
    heal_common_static_js_bugs,
    heal_responsive_css_rules,
    inspect_css_integrity,
    inspect_html_quality,
    inspect_js_quality,
)

logger = logging.getLogger(__name__)

NODE_BUILTINS = {
    "fs", "path", "os", "url", "crypto", "http", "https", "stream", "util", "events", "buffer",
}

DEFAULT_NPM_VERSIONS = {
    "react": "^18.2.0",
    "react-dom": "^18.2.0",
    "react-router-dom": "^6.22.0",
    "lucide-react": "^0.330.0",
    "axios": "^1.6.7",
    "framer-motion": "^11.0.8",
    "clsx": "^2.1.0",
    "tailwind-merge": "^2.2.1",
    "class-variance-authority": "^0.7.0",
    "zustand": "^4.5.2",
    "@tanstack/react-query": "^5.28.0",
    "recharts": "^2.12.2",
    "react-hook-form": "^7.51.1",
    "@hookform/resolvers": "^3.3.4",
    "zod": "^3.22.4",
    "date-fns": "^3.6.0",
    "sonner": "^1.4.41",
    "react-icons": "^5.0.1",
    "chart.js": "^4.4.2",
    "react-chartjs-2": "^5.2.0",
    "d3": "^7.9.0",
    "@stripe/stripe-js": "^2.4.0",
    "@stripe/react-stripe-js": "^2.4.0",
}

DEFAULT_DEV_VERSIONS = {
    "typescript": "^5.2.2",
    "vite": "^5.1.0",
    "@vitejs/plugin-react": "^4.2.1",
    "@types/react": "^18.2.55",
    "@types/react-dom": "^18.2.19",
    "tailwindcss": "^3.4.1",
    "postcss": "^8.4.35",
    "autoprefixer": "^10.4.17",
}


class ReleaseAuditAgent:
    """Inspects generated static & full-stack projects right before packaging and repairs issues."""

    def _find_key(self, files: dict[str, str], suffix: str) -> str | None:
        norm = suffix.lstrip("/").lower()
        for k in files:
            if k.replace("\\", "/").lower() == norm or k.replace("\\", "/").lower().endswith("/" + norm):
                return k
        return None

    def _audit_and_fix_package_json(self, react_files: dict[str, str]) -> list[str]:
        fixes: list[str] = []
        pkg_key = self._find_key(react_files, "package.json")
        if not pkg_key:
            return fixes


        try:
            pkg = json.loads(react_files[pkg_key])
        except Exception:
            return fixes


        deps = pkg.setdefault("dependencies", {})
        dev_deps = pkg.setdefault("devDependencies", {})

        # Scan all JS/TS/JSX/TSX files for external module imports
        imported_pkgs: set[str] = set()
        import_re = re.compile(r"""(?:import\s+[\s\S]*?\s+from\s+|import\s*\()\s*['"]([^'"./][^'"]*)['"]""")
        for path, content in react_files.items():
            if path.endswith((".js", ".jsx", ".ts", ".tsx")) and isinstance(content, str):
                for m in import_re.findall(content):
                    if m.startswith(("@/", "~/", "#", "node:")):
                        continue
                    pkg_name = m.split("/")[0] if not m.startswith("@") else "/".join(m.split("/")[:2])
                    if pkg_name and pkg_name not in NODE_BUILTINS and not pkg_name.startswith("virtual:"):
                        imported_pkgs.add(pkg_name)

        changed = False
        for pkg_name in sorted(imported_pkgs):
            if pkg_name not in deps and pkg_name not in dev_deps:
                deps[pkg_name] = DEFAULT_NPM_VERSIONS.get(pkg_name, "latest")
                fixes.append(f"Added missing '{pkg_name}' to {pkg_key}")
                changed = True

        # Ensure essential build tooling is present in devDependencies when using Vite / TypeScript
        has_ts = any(p.endswith((".ts", ".tsx")) for p in react_files)
        build_script = str((pkg.get("scripts") or {}).get("build", ""))
        if ("tsc" in build_script or has_ts) and "typescript" not in dev_deps and "typescript" not in deps:
            dev_deps["typescript"] = DEFAULT_DEV_VERSIONS["typescript"]
            fixes.append(f"Added missing 'typescript' to {pkg_key} devDependencies")
            changed = True
        if ("vite" in build_script or any("vite.config" in p.lower() for p in react_files)) and "vite" not in dev_deps and "vite" not in deps:
            dev_deps["vite"] = DEFAULT_DEV_VERSIONS["vite"]
            fixes.append(f"Added missing 'vite' to {pkg_key} devDependencies")
            changed = True
        if has_ts and "@types/react" not in dev_deps and "react" in deps:
            react_ver = str(deps.get("react") or "")
            if re.search(r"(?:^|[\^~>=< ])19\.", react_ver):
                dev_deps["@types/react"] = "^19.0.0"
                dev_deps["@types/react-dom"] = "^19.0.0"
            else:
                dev_deps["@types/react"] = DEFAULT_DEV_VERSIONS["@types/react"]
                dev_deps["@types/react-dom"] = DEFAULT_DEV_VERSIONS["@types/react-dom"]
            fixes.append(f"Added @types/react and @types/react-dom to {pkg_key}")
            changed = True

        if changed:
            react_files[pkg_key] = json.dumps(pkg, indent=2) + "\n"
        return fixes


    def _audit_and_fix_vite_and_entry(self, react_files: dict[str, str]) -> list[str]:
        fixes: list[str] = []
        vite_key = self._find_key(react_files, "vite.config.ts") or self._find_key(react_files, "vite.config.js")
        if vite_key:
            v_code = react_files[vite_key]
            if "base:" not in v_code and "base :" not in v_code:
                patched = re.sub(r"(defineConfig\s*\(\s*\{)", r"\1\n  base: './',", v_code, count=1)
                if patched != v_code:
                    react_files[vite_key] = patched
                    fixes.append(f"Configured relative base: './' in {vite_key}")

        html_key = self._find_key(react_files, "index.html")
        if html_key:
            html = react_files[html_key]
            orig = html
            if "<meta" in html.lower() and "viewport" not in html.lower():
                html = re.sub(
                    r"(<head[^>]*>)",
                    r'\1\n    <meta name="viewport" content="width=device-width, initial-scale=1.0" />',
                    html,
                    count=1,
                    flags=re.IGNORECASE,
                )
            # Match script entry to actual file in src/
            for cand in ("src/main.tsx", "src/main.jsx", "src/main.ts", "src/main.js", "src/index.tsx", "src/index.jsx"):
                if self._find_key(react_files, cand):
                    html = re.sub(
                        r'src=["\'](?:\./|/)?(?:src/)?(?:main|index)\.[a-zA-Z0-9]+["\']',
                        f'src="./{cand}"',
                        html,
                    )
                    break
            if html != orig:
                react_files[html_key] = html
                fixes.append(f"Verified entry script and viewport in {html_key}")
        return fixes


    def _audit_and_fix_env_example(
        self,
        backend_files: dict[str, str],
        react_files: dict[str, str],
    ) -> list[str]:
        fixes: list[str] = []
        for files, service in ((backend_files, "backend"), (react_files, "frontend")):
            env_keys: set[str] = set()
            for path, content in files.items():
                if not isinstance(content, str) or path.endswith(".env.example"):
                    continue
                env_keys.update(re.findall(r"""os\.(?:getenv|environ\.get)\(\s*['"]([A-Z0-9_]+)['"]""", content))
                env_keys.update(re.findall(r"""(?:import\.meta\.env|process\.env)\.([A-Z0-9_]+)""", content))
            if not env_keys:
                continue
            target = f"{service}/.env.example" if any(k.startswith(service + "/") for k in files) else ".env.example"
            existing = files.get(target, "")
            names = {line.split("=", 1)[0].strip() for line in existing.splitlines()
                     if "=" in line and not line.lstrip().startswith("#")}
            missing = sorted(env_keys - names)
            if missing:
                files[target] = existing.rstrip() + "\n" + "\n".join(f"{key}=" for key in missing) + "\n"
                fixes.append(f"Documented {len(missing)} env variable(s) in {target}")
        return fixes


    async def _repair_syntax_issues(
        self,
        backend_files: dict[str, str],
        react_files: dict[str, str],
    ) -> list[str]:
        fixes: list[str] = []
        # 1. Python syntax verification via ast.parse
        for path, code in list(backend_files.items()):
            if not path.endswith(".py") or not isinstance(code, str):
                continue
            try:
                ast.parse(code)
            except SyntaxError as exc:
                logger.warning("[ReleaseAuditAgent] Python syntax error in %s: %s", path, exc)
                try:
                    repair_prompt = (
                        f"Fix the Python SyntaxError in `{path}` ({exc}). "
                        "Preserve all routes, models, and business logic. Return ONLY the complete valid Python file, no markdown fences.\n\n"
                        f"{code[:24000]}"
                    )
                    repaired = clean_code_response(
                        await ai_service._generate_content(
                            repair_prompt,
                            response_mime_type="text/plain",
                            feature_name="release_audit_agent",
                            preferred_provider="gemini",
                            provider_order_override=["gemini", "groq", "cline"],
                            request_timeout_seconds=60.0,
                            max_local_model_attempts=2,
                        ),
                        ".py",
                    )
                    ast.parse(repaired)
                    backend_files[path] = repaired
                    fixes.append(f"Fixed Python syntax error in {path}")
                except Exception as ai_exc:
                    logger.warning("[ReleaseAuditAgent] Could not auto-repair %s: %s", path, ai_exc)

        # 2. React JSX/TSX truncated/unbalanced repair
        for path, code in list(react_files.items()):
            if not path.endswith((".jsx", ".tsx")) or not isinstance(code, str):
                continue
            repaired = repair_truncated_jsx(clean_code_response(code, ".tsx" if path.endswith(".tsx") else ".jsx"))
            if repaired and repaired != code:
                react_files[path] = repaired
                fixes.append(f"Normalized JSX/TSX structure in {path}")
        return fixes


    def _audit_and_fix_static_pages(
        self,
        pages: dict[str, str],
        asset_paths: set[str] | None = None,
        css_files: dict[str, str] | None = None,
        js_files: dict[str, str] | None = None,
    ) -> list[str]:
        fixes: list[str] = []
        for filename, html in list(pages.items()):
            if not isinstance(html, str) or not filename.lower().endswith(".html"):
                continue
            orig = html
            cleaned = repair_truncated_html(html)
            cleaned = heal_common_static_html_bugs(cleaned, available_assets=asset_paths, css_files=css_files)
            if "<!doctype html" not in cleaned.lower():
                cleaned = "<!DOCTYPE html>\n" + cleaned.lstrip()
            if "viewport" not in cleaned.lower() and re.search(r"<head[^>]*>", cleaned, re.IGNORECASE):
                cleaned = re.sub(
                    r"(<head[^>]*>)",
                    r'\1\n  <meta name="viewport" content="width=device-width, initial-scale=1.0" />',
                    cleaned,
                    count=1,
                    flags=re.IGNORECASE,
                )
            cleaned = re.sub(
                r"(<style\b[^>]*>)([\s\S]*?)(</style\s*>)",
                lambda m: f"{m.group(1)}{heal_responsive_css_rules(m.group(2))}{m.group(3)}",
                cleaned,
                flags=re.IGNORECASE,
            )
            if cleaned != orig:
                pages[filename] = cleaned
                fixes.append(f"Repaired HTML structure/attrs/handlers/viewport in {filename}")
        if css_files:
            for css_path, css_code in list(css_files.items()):
                if not isinstance(css_code, str) or not css_path.lower().endswith(".css"):
                    continue
                low_css = css_path.lower()
                if "site-studio-core" in low_css or low_css.endswith(".min.css"):
                    continue
                healed_css = heal_responsive_css_rules(css_code)
                if healed_css != css_code:
                    css_files[css_path] = healed_css
                    fixes.append(f"Wrapped rigid grid/min-width bounds in {css_path} for mobile/tablet safety")
        if js_files:
            for js_path, js_code in list(js_files.items()):
                if not isinstance(js_code, str) or not js_path.lower().endswith(".js") or "site-studio-runtime" in js_path.lower():
                    continue
                healed_js = heal_common_static_js_bugs(js_code)
                if healed_js != js_code:
                    js_files[js_path] = healed_js
                    fixes.append(f"Repaired blocking alert() / unguarded DOM listener(s) in {js_path}")
        return fixes


    def _audit_and_fix_api_client_and_tsconfig(self, react_files: dict[str, str]) -> list[str]:
        fixes: list[str] = []
        # 1. Ensure tsconfig.json doesn't fail builds on unused React imports (TS6133)
        ts_key = self._find_key(react_files, "tsconfig.json")
        if ts_key:
            try:
                ts_raw = react_files[ts_key]
                ts_obj = json.loads(ts_raw)
                co = ts_obj.setdefault("compilerOptions", {})
                if co.get("noUnusedLocals") is not False or co.get("noUnusedParameters") is not False:
                    co["noUnusedLocals"] = False
                    co["noUnusedParameters"] = False
                    react_files[ts_key] = json.dumps(ts_obj, indent=2) + "\n"
                    fixes.append(f"Disabled strict noUnusedLocals/noUnusedParameters in {ts_key}")
            except Exception:
                pass

        # 2. Ensure src/api/client.(ts|js) exports default, api, and apiClient
        client_key = (
            self._find_key(react_files, "src/api/client.ts")
            or self._find_key(react_files, "src/api/client.tsx")
            or self._find_key(react_files, "src/api/client.js")
        )
        if client_key:
            code = react_files[client_key]
            orig = code
            has_decl_api_client = bool(re.search(r"\b(?:export\s+)?(?:const|let|var|function)\s+apiClient\b", code))
            has_decl_api = bool(re.search(r"\b(?:export\s+)?(?:const|let|var|function)\s+api\b", code))
            has_export_api_client = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+apiClient\b|\bexport\s*\{[^}]*\bapiClient\b", code))
            has_export_api = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+api\b|\bexport\s*\{[^}]*\bapi\b", code))
            has_default = bool(re.search(r"\bexport\s+default\b", code))
            additions: list[str] = []
            if has_decl_api and not has_export_api:
                additions.append("export { api };")
            if has_decl_api_client and not has_export_api_client:
                additions.append("export { apiClient };")
            if (has_decl_api_client or has_export_api_client) and not has_decl_api and not has_export_api:
                additions.append("export const api = apiClient;")
            elif (has_decl_api or has_export_api) and not has_decl_api_client and not has_export_api_client:
                additions.append("export const apiClient = api;")
            if not has_default:
                if has_decl_api_client or has_export_api_client:
                    additions.append("export default apiClient;")
                elif has_decl_api or has_export_api:
                    additions.append("export default api;")
            if additions:
                code = code.rstrip() + "\n\n" + "\n".join(additions) + "\n"
            if code != orig:
                react_files[client_key] = code
                fixes.append(f"Added compatible default/named exports in {client_key}")
        return fixes

    def _remaining_static_findings(
        self,
        *,
        pages: dict[str, str],
        backend_files: dict[str, str],
        react_files: dict[str, str],
        asset_paths: set[str] | None = None,
        css_files: dict[str, str] | None = None,
        js_files: dict[str, str] | None = None,
    ) -> list[dict[str, str]]:
        """Report blockers that remain after repair; checks HTML, CSS, shell controls, and assets."""
        import posixpath
        from urllib.parse import unquote, urlsplit

        findings: list[dict[str, str]] = []
        known_files = (
            set(pages)
            | {p.lstrip("/").replace("\\", "/") for p in (asset_paths or set())}
            | {p.lstrip("/").replace("\\", "/") for p in (css_files or {})}
        )

        for filename, html in pages.items():
            if not isinstance(html, str) or not re.search(r"</html>\s*$", html, re.IGNORECASE):
                findings.append({"severity": "critical", "file": filename, "message": "HTML document is missing its closing </html> tag."})
                continue
            if not re.search(r'<meta\s+name=["\']viewport["\']', html, re.IGNORECASE):
                findings.append({"severity": "warning", "file": filename, "message": "Mobile viewport metadata is missing."})
            # Deep structural checks: duplicate attributes, broken drawer aria-controls,
            # fake alert() handlers, mailto mismatches, CTA nav-link collisions, placeholder leaks,
            # white-on-white hero headings, plan-title brand leaks, empty img src, generic alt.
            findings.extend(inspect_html_quality(html, filename, css_files=css_files))
            # Inline CSS brace balance & unwrapped @media nav-hide rules
            for idx_s, style_body in enumerate(re.findall(r"<style\b[^>]*>(.*?)</style\s*>", html, flags=re.IGNORECASE | re.DOTALL), 1):
                findings.extend(inspect_css_integrity(style_body, f"{filename}:<style #{idx_s}>"))
            # Missing local references when asset inventory is supplied
            if asset_paths is not None or css_files is not None:
                for ref in re.findall(r'(?:src|href)\s*=\s*[\'"]([^\'"]+)[\'"]', html, flags=re.IGNORECASE):
                    parsed = urlsplit(ref.strip())
                    if parsed.scheme or parsed.netloc or not parsed.path or ref.startswith(("#", "//")):
                        continue
                    path = unquote(parsed.path)
                    base_dir = "" if filename.startswith("partials/") else posixpath.dirname(filename)
                    target = posixpath.normpath(path.lstrip("/") if path.startswith("/") else posixpath.join(base_dir, path))
                    if target not in known_files and not target.startswith("assets/js/site-studio-runtime") and not target.startswith("assets/css/site-studio-core") and target != "watermark-license.html":
                        findings.append({"severity": "critical", "file": filename, "message": f"Missing local file reference '{ref}'."})

        # External CSS files (e.g. split assets/css/*.css and assets/css/shell.css)
        for css_path, css_code in (css_files or {}).items():
            if css_path.lower().endswith(".css") and isinstance(css_code, str):
                findings.extend(inspect_css_integrity(css_code, css_path))

        # External JS files (e.g. split assets/js/*.js)
        for js_path, js_code in (js_files or {}).items():
            if js_path.lower().endswith(".js") and isinstance(js_code, str):
                findings.extend(inspect_js_quality(js_code, js_path))

        for path, code in backend_files.items():
            if path.endswith(".py") and isinstance(code, str):
                try:
                    ast.parse(code)
                except SyntaxError as exc:
                    findings.append({"severity": "critical", "file": path, "message": f"Python syntax error remains: {exc.msg} (line {exc.lineno})."})

        pkg_key = self._find_key(react_files, "package.json")
        if pkg_key:
            try:
                package = json.loads(react_files[pkg_key])
                scripts = package.get("scripts") if isinstance(package.get("scripts"), dict) else {}
                build_script = str(scripts.get("build") or "").strip()
                if not build_script:
                    findings.append({"severity": "critical", "file": pkg_key, "message": "No production build script is declared."})
                elif re.fullmatch(r"(?:echo\b.*|true|:|exit\s+0)", build_script, re.IGNORECASE):
                    findings.append({"severity": "critical", "file": pkg_key, "message": f"Build script '{build_script}' is a no-op placeholder and does not compile the frontend."})
                else:
                    for sub_script in re.findall(r"\bnpm\s+run\s+([A-Za-z0-9:_-]+)", build_script):
                        if sub_script not in scripts:
                            findings.append({"severity": "critical", "file": pkg_key, "message": f"Build script references undefined npm script '{sub_script}'."})
            except (TypeError, json.JSONDecodeError) as exc:
                findings.append({"severity": "critical", "file": pkg_key, "message": f"package.json is invalid JSON: {exc}."})

        return findings

    async def prepare_before_framework_audit(
        self,
        *,
        is_framework: bool,
        backend_files: dict[str, str],
        react_files: dict[str, str],
    ) -> tuple[dict[str, str], dict[str, str], list[str]]:
        """Run deterministic dependency, Vite config, tsconfig, API client, and syntax repairs BEFORE `framework_auditor` compiles."""
        fixes: list[str] = []
        if is_framework:
            fixes.extend(self._audit_and_fix_package_json(react_files))
            fixes.extend(self._audit_and_fix_vite_and_entry(react_files))
            fixes.extend(self._audit_and_fix_api_client_and_tsconfig(react_files))
            fixes.extend(self._audit_and_fix_env_example(backend_files, react_files))
            fixes.extend(await self._repair_syntax_issues(backend_files, react_files))
        return backend_files, react_files, fixes

    async def audit_and_fix_before_packaging(
        self,
        *,
        is_framework: bool,
        pages: dict[str, str],
        backend_files: dict[str, str],
        react_files: dict[str, str],
        asset_paths: set[str] | None = None,
        css_files: dict[str, str] | None = None,
        js_files: dict[str, str] | None = None,
    ) -> tuple[dict[str, str], dict[str, str], dict[str, str], dict[str, Any]]:
        """
        Final pre-packaging gate: checks generated project files for build/deployment
        issues, applies deterministic & AI fixes, and returns updated file maps.
        """
        fixes: list[str] = []

        if is_framework:
            fixes.extend(self._audit_and_fix_package_json(react_files))
            fixes.extend(self._audit_and_fix_vite_and_entry(react_files))
            fixes.extend(self._audit_and_fix_api_client_and_tsconfig(react_files))
            fixes.extend(self._audit_and_fix_env_example(backend_files, react_files))
            fixes.extend(await self._repair_syntax_issues(backend_files, react_files))

        if pages or css_files or js_files:
            fixes.extend(self._audit_and_fix_static_pages(pages, asset_paths=asset_paths, css_files=css_files, js_files=js_files))

        findings = self._remaining_static_findings(
            pages=pages,
            backend_files=backend_files,
            react_files=react_files,
            asset_paths=asset_paths,
            css_files=css_files,
            js_files=js_files,
        )
        if is_framework and (react_files or not pages):
            if not self._find_key(react_files, "package.json"):
                findings.append({"severity": "critical", "file": "frontend/package.json", "message": "Frontend application manifest is missing."})
            if not any(path.endswith((".jsx", ".tsx", ".vue", ".ts", ".js")) and "/src/" in "/" + path for path in react_files):
                findings.append({"severity": "critical", "file": "frontend/src", "message": "Frontend application source is missing."})
        blockers = [finding for finding in findings if finding["severity"] in {"critical", "high"}]
        summary = (
            f"Release static audit found {len(blockers)} blocking issue(s) and {len(findings) - len(blockers)} warning(s); applied {len(fixes)} fix(es). A production build/deploy was not run."
            if findings
            else f"Release static checks passed; applied {len(fixes)} fix(es). A production build/deploy was not run."
        )
        return pages, backend_files, react_files, {
            "passed": not blockers,
            "build_verified": False,
            "deployment_verified": False,
            "findings": findings,
            "fixes_applied": fixes,
            "fixes_count": len(fixes),
            "summary": summary,
        }


release_audit_agent = ReleaseAuditAgent()
