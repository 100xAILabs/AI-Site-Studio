"""Release Audit & Fix Agent — post-generation pre-package analyzer & auto-healer."""

from __future__ import annotations

import ast
import json
import logging
import re
from typing import Any

from app.services.ai_service import ai_service, clean_code_response, repair_truncated_html, repair_truncated_jsx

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
            has_api_client = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+apiClient\b", code))
            has_api = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+api\b", code))
            has_default = bool(re.search(r"\bexport\s+default\b", code))
            additions: list[str] = []
            if has_api_client and not has_api:
                additions.append("export const api = apiClient;")
            elif has_api and not has_api_client:
                additions.append("export const apiClient = api;")
            if not has_default:
                if has_api_client:
                    additions.append("export default apiClient;")
                elif has_api:
                    additions.append("export default api;")
            if additions:
                code = code.rstrip() + "\n\n" + "\n".join(additions) + "\n"
            if code != orig:
                react_files[client_key] = code
                fixes.append(f"Added compatible default/named exports in {client_key}")
        return fixes

        try:
            pkg = json.loads(react_files[pkg_key])
        except Exception:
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
            has_api_client = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+apiClient\b", code))
            has_api = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+api\b", code))
            has_default = bool(re.search(r"\bexport\s+default\b", code))
            additions: list[str] = []
            if has_api_client and not has_api:
                additions.append("export const api = apiClient;")
            elif has_api and not has_api_client:
                additions.append("export const apiClient = api;")
            if not has_default:
                if has_api_client:
                    additions.append("export default apiClient;")
                elif has_api:
                    additions.append("export default api;")
            if additions:
                code = code.rstrip() + "\n\n" + "\n".join(additions) + "\n"
            if code != orig:
                react_files[client_key] = code
                fixes.append(f"Added compatible default/named exports in {client_key}")
        return fixes

        deps = pkg.setdefault("dependencies", {})
        dev_deps = pkg.setdefault("devDependencies", {})

        # Scan all JS/TS/JSX/TSX files for external module imports
        imported_pkgs: set[str] = set()
        import_re = re.compile(r"""(?:import\s+[\s\S]*?\s+from\s+|import\s*\()\s*['"]([^'"./][^'"]*)['"]""")
        for path, content in react_files.items():
            if path.endswith((".js", ".jsx", ".ts", ".tsx")) and isinstance(content, str):
                for m in import_re.findall(content):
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
            dev_deps["@types/react"] = DEFAULT_DEV_VERSIONS["@types/react"]
            dev_deps["@types/react-dom"] = DEFAULT_DEV_VERSIONS["@types/react-dom"]
            fixes.append(f"Added @types/react and @types/react-dom to {pkg_key}")
            changed = True

        if changed:
            react_files[pkg_key] = json.dumps(pkg, indent=2) + "\n"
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
            has_api_client = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+apiClient\b", code))
            has_api = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+api\b", code))
            has_default = bool(re.search(r"\bexport\s+default\b", code))
            additions: list[str] = []
            if has_api_client and not has_api:
                additions.append("export const api = apiClient;")
            elif has_api and not has_api_client:
                additions.append("export const apiClient = api;")
            if not has_default:
                if has_api_client:
                    additions.append("export default apiClient;")
                elif has_api:
                    additions.append("export default api;")
            if additions:
                code = code.rstrip() + "\n\n" + "\n".join(additions) + "\n"
            if code != orig:
                react_files[client_key] = code
                fixes.append(f"Added compatible default/named exports in {client_key}")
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
            has_api_client = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+apiClient\b", code))
            has_api = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+api\b", code))
            has_default = bool(re.search(r"\bexport\s+default\b", code))
            additions: list[str] = []
            if has_api_client and not has_api:
                additions.append("export const api = apiClient;")
            elif has_api and not has_api_client:
                additions.append("export const apiClient = api;")
            if not has_default:
                if has_api_client:
                    additions.append("export default apiClient;")
                elif has_api:
                    additions.append("export default api;")
            if additions:
                code = code.rstrip() + "\n\n" + "\n".join(additions) + "\n"
            if code != orig:
                react_files[client_key] = code
                fixes.append(f"Added compatible default/named exports in {client_key}")
        return fixes

    def _audit_and_fix_env_example(
        self,
        backend_files: dict[str, str],
        react_files: dict[str, str],
    ) -> list[str]:
        fixes: list[str] = []
        env_keys: set[str] = set()
        for content in list(backend_files.values()) + list(react_files.values()):
            if not isinstance(content, str):
                continue
            for m in re.findall(r"""os\.(?:getenv|environ\.get)\(\s*['"]([A-Z0-9_]+)['"]""", content):
                env_keys.add(m)
            for m in re.findall(r"""import\.meta\.env\.(VITE_[A-Z0-9_]+)""", content):
                env_keys.add(m)

        if not env_keys:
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
            has_api_client = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+apiClient\b", code))
            has_api = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+api\b", code))
            has_default = bool(re.search(r"\bexport\s+default\b", code))
            additions: list[str] = []
            if has_api_client and not has_api:
                additions.append("export const api = apiClient;")
            elif has_api and not has_api_client:
                additions.append("export const apiClient = api;")
            if not has_default:
                if has_api_client:
                    additions.append("export default apiClient;")
                elif has_api:
                    additions.append("export default api;")
            if additions:
                code = code.rstrip() + "\n\n" + "\n".join(additions) + "\n"
            if code != orig:
                react_files[client_key] = code
                fixes.append(f"Added compatible default/named exports in {client_key}")
        return fixes

        env_key = self._find_key(backend_files, ".env.example") or self._find_key(react_files, ".env.example")
        existing = (backend_files.get(env_key) or react_files.get(env_key) or "") if env_key else ""
        existing_names = {
            line.split("=", 1)[0].strip()
            for line in existing.splitlines()
            if "=" in line and not line.strip().startswith("#")
        }
        missing = sorted(k for k in env_keys if k not in existing_names)
        if missing:
            additions = "\n".join(f"{k}=" for k in missing)
            updated = (existing.rstrip() + "\n" + additions + "\n").lstrip("\n")
            target_dict = backend_files if backend_files else react_files
            target_key = env_key or (
                "backend/.env.example" if any(k.startswith("backend/") for k in target_dict) else ".env.example"
            )
            target_dict[target_key] = updated
            fixes.append(f"Documented {len(missing)} env variable(s) in {target_key}")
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
            has_api_client = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+apiClient\b", code))
            has_api = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+api\b", code))
            has_default = bool(re.search(r"\bexport\s+default\b", code))
            additions: list[str] = []
            if has_api_client and not has_api:
                additions.append("export const api = apiClient;")
            elif has_api and not has_api_client:
                additions.append("export const apiClient = api;")
            if not has_default:
                if has_api_client:
                    additions.append("export default apiClient;")
                elif has_api:
                    additions.append("export default api;")
            if additions:
                code = code.rstrip() + "\n\n" + "\n".join(additions) + "\n"
            if code != orig:
                react_files[client_key] = code
                fixes.append(f"Added compatible default/named exports in {client_key}")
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
                            request_timeout_seconds=45.0,
                            max_local_model_attempts=1,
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
            has_api_client = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+apiClient\b", code))
            has_api = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+api\b", code))
            has_default = bool(re.search(r"\bexport\s+default\b", code))
            additions: list[str] = []
            if has_api_client and not has_api:
                additions.append("export const api = apiClient;")
            elif has_api and not has_api_client:
                additions.append("export const apiClient = api;")
            if not has_default:
                if has_api_client:
                    additions.append("export default apiClient;")
                elif has_api:
                    additions.append("export default api;")
            if additions:
                code = code.rstrip() + "\n\n" + "\n".join(additions) + "\n"
            if code != orig:
                react_files[client_key] = code
                fixes.append(f"Added compatible default/named exports in {client_key}")
        return fixes

    def _audit_and_fix_static_pages(self, pages: dict[str, str]) -> list[str]:
        fixes: list[str] = []
        for filename, html in list(pages.items()):
            if not isinstance(html, str):
                continue
            orig = html
            cleaned = repair_truncated_html(html)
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
            if cleaned != orig:
                pages[filename] = cleaned
                fixes.append(f"Repaired HTML structure/viewport in {filename}")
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
            has_api_client = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+apiClient\b", code))
            has_api = bool(re.search(r"\bexport\s+(?:const|let|var|function)\s+api\b", code))
            has_default = bool(re.search(r"\bexport\s+default\b", code))
            additions: list[str] = []
            if has_api_client and not has_api:
                additions.append("export const api = apiClient;")
            elif has_api and not has_api_client:
                additions.append("export const apiClient = api;")
            if not has_default:
                if has_api_client:
                    additions.append("export default apiClient;")
                elif has_api:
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
    ) -> list[dict[str, str]]:
        """Report blockers that remain after repair; this is static validation only."""
        findings: list[dict[str, str]] = []
        for filename, html in pages.items():
            if not isinstance(html, str) or not re.search(r"</html>\s*$", html, re.IGNORECASE):
                findings.append({"severity": "critical", "file": filename, "message": "HTML document is missing its closing </html> tag."})
            if isinstance(html, str) and not re.search(r'<meta\s+name=["\']viewport["\']', html, re.IGNORECASE):
                findings.append({"severity": "warning", "file": filename, "message": "Mobile viewport metadata is missing."})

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
                if not (package.get("scripts") or {}).get("build"):
                    findings.append({"severity": "warning", "file": pkg_key, "message": "No production build script is declared."})
            except (TypeError, json.JSONDecodeError) as exc:
                findings.append({"severity": "critical", "file": pkg_key, "message": f"package.json is invalid JSON: {exc}."})

        return findings

    async def audit_and_fix_before_packaging(
        self,
        *,
        is_framework: bool,
        pages: dict[str, str],
        backend_files: dict[str, str],
        react_files: dict[str, str],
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

        if pages:
            fixes.extend(self._audit_and_fix_static_pages(pages))

        findings = self._remaining_static_findings(
            pages=pages, backend_files=backend_files, react_files=react_files
        )
        blockers = [finding for finding in findings if finding["severity"] == "critical"]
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
