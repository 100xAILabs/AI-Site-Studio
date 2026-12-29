"""
AI Code Debugger Service — Autonomous analysis, AST healing, and AI-driven syntax repair
for React JSX/TSX, Vue, Svelte, Astro, HTML, and full-stack source files.
"""

import os
import re
import ast
import json
import tempfile
import logging
import asyncio
from typing import Optional, Tuple, Dict, Any

from app.core.config import settings
from app.services.ai_service import AIService, clean_code_response, repair_truncated_jsx, repair_truncated_html

logger = logging.getLogger(__name__)


class AIDebuggerService:
    def __init__(self):
        self.ai_service = AIService()

    def sanitize_code_heuristics(self, code: str, ext: str = ".jsx", framework: str = "react") -> str:
        """
        Fast heuristic syntax repair before or in addition to LLM debugging.
        Cleans common AI generator defects without corrupting framework-specific structures.
        """
        if not code or not code.strip():
            return code

        ext_clean = ext.lower().strip()

        # Reject raw JSON status anomalies masquerading as code
        trimmed = code.strip()
        if ext_clean in [".jsx", ".tsx"] and (trimmed.startswith("{") and ("status" in trimmed or "diagnosis" in trimmed or "Dynamic structural" in trimmed)):
            return code

        code = clean_code_response(code, ext_clean)

        # 1. HTML / HTM Files
        if ext_clean in [".html", ".htm"]:
            if "</html>" in code:
                parts = code.split("</html>")
                code = parts[0] + "</html>\n"
            return repair_truncated_html(code)

        # 2. Vue Single File Components (.vue)
        if ext_clean == ".vue":
            # Ensure closing tags for template, script, and style blocks
            for tag in ["template", "script", "style"]:
                open_cnt = len(re.findall(rf'<{tag}\b', code, re.IGNORECASE))
                close_cnt = len(re.findall(rf'</{tag}>', code, re.IGNORECASE))
                if open_cnt > close_cnt:
                    code = code.rstrip() + f"\n</{tag}>\n"
            return code

        # 3. Svelte Components (.svelte)
        if ext_clean == ".svelte":
            for tag in ["script", "style"]:
                open_cnt = len(re.findall(rf'<{tag}\b', code, re.IGNORECASE))
                close_cnt = len(re.findall(rf'</{tag}>', code, re.IGNORECASE))
                if open_cnt > close_cnt:
                    code = code.rstrip() + f"\n</{tag}>\n"
            return code

        # 4. React JSX / TSX Components (.jsx, .tsx)
        if ext_clean in [".jsx", ".tsx"]:
            code = re.sub(r'export\s+default\s+function\s*;', 'export default App;', code)
            code = re.sub(r'export\s+default\s*;', 'export default App;', code)

            # Fix premature `);` before HTML/JSX closing tags
            code = re.sub(r'\);\s*(</[A-Za-z0-9_.-]+>)', r'\1', code)
            code = re.sub(r';\s*(</[A-Za-z0-9_.-]+>)', r'\1', code)
            code = re.sub(r'(</[A-Za-z0-9_.-]+>);', r'\1', code)

            # Fix duplicate or missing export defaults safely
            has_inline_export = bool(re.search(r'export\s+default\s+(function|class)\b', code))
            if not has_inline_export:
                export_matches = list(re.finditer(r'export\s+default\s+([A-Za-z0-9_]+)\s*;?', code))
                valid_standalone = [m for m in export_matches if m.group(1) not in ("function", "class", "const")]
                if len(valid_standalone) > 1:
                    last_func = valid_standalone[-1].group(1)
                    code = re.sub(r'export\s+default\s+[A-Za-z0-9_]+\s*;?', '', code)
                    code = code.strip() + f"\n\nexport default {last_func};\n"
            else:
                code = re.sub(r'\nexport\s+default\s+[A-Za-z0-9_]+\s*;?\s*$', '', code).strip() + "\n"

            code = repair_truncated_jsx(code)
            return code

        # 5. Standard JS / TS files (main.js, router.js, configs)
        # Never inject React JSX or export defaults into standard scripts!
        return code

    def validate_and_heal_python_syntax(self, code: str, filename: str = "app.py") -> Tuple[bool, str, Optional[str]]:
        """
        Parses Python code using AST. If syntax errors exist, applies deterministic
        line-targeted repairs (missing block colons, unclosed parentheses/brackets/braces, markdown fences)
        and verifies using AST re-parsing. If healing cannot produce valid AST, returns original code untouched.
        Returns: (is_valid: bool, healed_code: str, error_or_fix_message: Optional[str])
        """
        if not code or not code.strip():
            return True, code, None

        clean_code = code
        if "```" in clean_code:
            clean_code = clean_code_response(clean_code, ".py")

        try:
            ast.parse(clean_code)
            return True, clean_code, None
        except SyntaxError as syn_err:
            initial_err = f"SyntaxError at line {syn_err.lineno}: {syn_err.msg}"
            logger.info(f"Detected Python AST syntax defect in {filename}: {initial_err}. Applying targeted self-repair...")

        # 1. Strip markdown fences or trailing conversational text
        healed = clean_code
        healed = re.sub(r"^```(?:python|py)?\s*$", "", healed, flags=re.MULTILINE)
        healed = re.sub(r"^```\s*$", "", healed, flags=re.MULTILINE)
        healed = re.sub(r"@[a-zA-Z0-9_.]+\s*$", "", healed)

        lines = healed.splitlines()

        # 2. Targeted iterative AST-guided repair (up to 5 passes)
        for _ in range(5):
            try:
                ast.parse("\n".join(lines))
                return True, "\n".join(lines), f"Successfully auto-healed Python syntax defect ({initial_err})"
            except SyntaxError as e:
                if not e.lineno or e.lineno > len(lines):
                    break
                idx = e.lineno - 1
                line = lines[idx]

                # Case A: Missing colon on def, class, if, else, etc.
                if "expected ':'" in (e.msg or ""):
                    lines[idx] = line.rstrip() + ":"
                    continue

                # Case B: Unclosed parenthesis / bracket / brace
                if "was never closed" in (e.msg or ""):
                    if "'('" in (e.msg or ""):
                        lines[idx] = line.rstrip() + ")"
                    elif "'['" in (e.msg or ""):
                        lines[idx] = line.rstrip() + "]"
                    elif "'{'" in (e.msg or ""):
                        lines[idx] = line.rstrip() + "}"
                    continue

                # Case C: Single line missing colon
                block_kw = re.match(r"^\s*(def\s+\w+\s*\(.*\)|class\s+\w+.*|if\s+.*|elif\s+.*|else|for\s+.*|while\s+.*|try|except.*|finally|with\s+.*)\s*$", line)
                if block_kw and not line.rstrip().endswith(":"):
                    lines[idx] = line.rstrip() + ":"
                    continue
                break

        res_code = "\n".join(lines)
        try:
            ast.parse(res_code)
            return True, res_code, f"Successfully auto-healed Python syntax defect ({initial_err})"
        except SyntaxError as e2:
            # STRICT GUARD: Never return corrupted code if healing failed; preserve original code!
            return False, clean_code, f"SyntaxError persists at line {e2.lineno}: {e2.msg}"

    def validate_and_heal_frontend_syntax(
        self,
        code: str,
        filename: str = "App.jsx",
        framework: str = "react",
    ) -> Tuple[bool, str, Optional[str]]:
        """
        Validates frontend source code (React JSX/TSX, Vue, Svelte, HTML)
        and applies deterministic heuristic AST healing for unbalanced tags, stray semicolons,
        broken export statements, and truncated code.
        Returns: (is_valid: bool, healed_code: str, fix_message: Optional[str])
        """
        if not code or not code.strip():
            return True, code, None

        ext = os.path.splitext(filename)[1].lower() or ".jsx"
        healed = self.sanitize_code_heuristics(code, ext, framework)

        # Additional balance checks for React / JSX
        if ext in [".jsx", ".tsx"]:
            diff_braces = healed.count("{") - healed.count("}")
            if diff_braces > 0:
                healed += "\n" + ("}" * diff_braces)
            elif diff_braces < 0:
                for _ in range(abs(diff_braces)):
                    healed = re.sub(r'\}\s*$', '', healed)

        if healed != code:
            return True, healed, f"Applied deterministic AST syntax repairs to {filename}"
        return True, code, None

    async def debug_code_with_ai(
        self,
        code: str,
        filename: str,
        error_message: str = "",
        framework: str = "react",
    ) -> str:
        """
        Invokes Gemini AI Debugger model to analyze and fix compile/syntax errors
        tailored to the specific framework (Vue, Svelte, React, Astro, Next.js, HTML).
        """
        ext = os.path.splitext(filename)[1].lower() or ".js"
        is_config = any(c in os.path.basename(filename).lower() for c in ["config", "package.json", "tsconfig"])

        # Determine framework-tailored instructions
        if ext == ".vue" or framework == "vue":
            spec_inst = """VUE 3 SINGLE FILE COMPONENT INSTRUCTIONS:
- Preserve Vue 3 SFC structure (<template>, <script setup>, and <style scoped>).
- If <script setup> is used, do NOT add `export default`.
- Balance every HTML/Vue tag in <template>.
- Ensure all reactive state and composables (ref, reactive, computed, onMounted) are imported from 'vue'.
- Fix any unclosed brackets or syntax errors in <script>."""
        elif framework == "angular":
            spec_inst = """ANGULAR STANDALONE COMPONENT INSTRUCTIONS:
- Preserve Angular standalone component structure and decorator metadata.
- Keep imports, RouterOutlet/RouterLink, and dependency injection valid for Angular.
- Do not introduce React JSX, Vue SFC tags, or default exports into Angular components.
- Balance template tags and fix TypeScript syntax while preserving the component's behavior."""
        elif ext == ".svelte" or framework == "svelte":
            spec_inst = """SVELTE COMPONENT INSTRUCTIONS:
- Preserve Svelte component structure (<script>, HTML template, and <style>).
- Do NOT insert React imports or `export default`.
- Balance every HTML/Svelte tag and block ({#if}, {#each}).
- Fix any syntax errors in <script>."""
        elif is_config:
            spec_inst = """CONFIGURATION FILE INSTRUCTIONS:
- Preserve the configuration structure (e.g. export default defineConfig({ ... }) or module.exports).
- Do NOT wrap in React JSX, components, or HTML tags.
- Ensure correct plugin imports and valid JavaScript/TypeScript syntax."""
        elif ext in [".html", ".htm"]:
            spec_inst = """HTML5 DOCUMENT INSTRUCTIONS:
- Preserve valid HTML5 document structure (<!DOCTYPE html>, <html>, <head>, <body>).
- Ensure all open tags have matching closing tags in proper nesting order."""
        else:
            spec_inst = """REACT JSX / TSX INSTRUCTIONS:
- Balance every JSX/HTML tag properly in proper nesting order.
- Remove misplaced premature `);` or semicolons before closing JSX tags.
- Fix unmatched curly braces {}, parentheses (), or brackets [].
- Ensure all imported icons or components exist and are properly imported.
- Ensure the file has valid imports at the top and exactly ONE valid default export."""

        prompt = f"""You are an expert compiler engineer and senior full-stack debugging agent specializing in {framework.upper()}, Vue, Svelte, React, Vite, TypeScript, and modern web development.

A compilation/build error occurred on this source file.

==================================================
TARGET FILE: {filename}
FRAMEWORK: {framework}
COMPILER ERROR OUTPUT:
{error_message if error_message else "SyntaxError: Unexpected token or unbalanced tags / unclosed brackets / stray semicolons."}
==================================================

CURRENT SOURCE CODE WITH DEFECTS:
```
{code}
```

DEBUGGING & REPAIR INSTRUCTIONS:
1. Carefully inspect the exact line numbers and syntax errors reported.
2. {spec_inst}
3. CRITICAL: You must return the COMPLETE source code of the entire file from line 1 to the end. Do NOT omit or abbreviate any code with comments like "// rest of code".
4. Return ONLY the raw code inside standard ``` code blocks or plain text. Do NOT include conversational explanations.
"""

        try:
            logger.info(f"🤖 [AI Debugger] Sending {filename} ({len(code)} bytes) for {framework.upper()} automated repair...")
            raw_agent_providers = str(
                getattr(settings, "AGENT_CODE_DEBUGGING_AGENT_PROVIDER", "gemini,groq,cline")
                or "gemini,groq,cline"
            )
            debug_order = [p.strip().lower() for p in raw_agent_providers.split(",") if p.strip()] or ["gemini", "groq", "cline"]
            response = await self.ai_service._generate_content(
                prompt=prompt,
                response_mime_type="text/plain",
                feature_name="code_debugging_agent",
                preferred_provider=debug_order[0],
                provider_order_override=debug_order,
            )
            repaired_code = clean_code_response(response, ext)

            # Check if LLM returned a valid full file (not an accidental stub)
            if repaired_code and (len(repaired_code) >= len(code) * 0.5 or len(repaired_code) > 400):
                return self.sanitize_code_heuristics(repaired_code, ext, framework)
            else:
                logger.warning(f"⚠️ [AI Debugger] LLM output was too short ({len(repaired_code or '')} chars vs {len(code)} original). Using heuristic repair.")
                return self.sanitize_code_heuristics(code, ext, framework)
        except Exception as e:
            logger.warning(f"⚠️ [AI Debugger] LLM debug request failed: {e}. Falling back to heuristic repair.")

        # Fallback to heuristic repair
        return self.sanitize_code_heuristics(code, ext, framework)

    def extract_failing_files_from_error(self, project_root: str, error_log: str, framework: str = "react") -> list[str]:
        """
        Parses Vite / esbuild / Next.js / TypeScript / Vue compiler error output
        to extract the absolute file paths of USER source files that caused the failure.
        CRITICAL: Never touches node_modules, build outputs, or vendor libraries!
        """
        failing_files = []
        lines = error_log.splitlines()
        abs_project_root = os.path.abspath(project_root)

        IGNORED_PARTS = {"node_modules", "dist", "build", "out", ".output", ".git", ".cache", ".next", ".nuxt", ".turbo"}
        
        # Regex patterns for common compiler error lines (Vite, Rollup, esbuild, TypeScript tsc, Vue, Svelte)
        patterns = [
            r'^([^\s:(]+\.(?:jsx|tsx|vue|svelte|astro|js|ts|html))\(\d+,\d+\):',
            r'file:\s*([^\s:]+\.(jsx|tsx|vue|svelte|astro|js|ts|html))(?::\d+:\d+)?',
            r'([^\s:]+\.(jsx|tsx|vue|svelte|astro|js|ts|html)):\d+:\d+:\s*(?:ERROR|error)',
            r'Error in\s+([^\s:]+\.(jsx|tsx|vue|svelte|astro|js|ts|html))',
            r'SyntaxError:\s*.*?\(([^\s:]+\.(jsx|tsx|vue|svelte|astro|js|ts|html))(?::\d+:\d+)?\)',
            r'([A-Za-z]:\\[^\s:]+\.(jsx|tsx|vue|svelte|astro|js|ts|html))',
            r'([A-Za-z0-9_./\\-]+\.(jsx|tsx|vue|svelte|astro|js|ts|html))',
        ]

        def _resolve_candidate(file_candidate: str) -> Optional[str]:
            norm_cand = file_candidate.replace("\\", "/").lower()
            if any(ig in norm_cand.split("/") for ig in IGNORED_PARTS) or "node_modules" in norm_cand:
                return None
            resolved_path = None
            if os.path.isabs(file_candidate) and os.path.exists(file_candidate):
                resolved_path = os.path.abspath(file_candidate)
            else:
                full_candidate = os.path.abspath(os.path.join(project_root, file_candidate))
                if os.path.exists(full_candidate):
                    resolved_path = full_candidate
                else:
                    base_name = os.path.basename(file_candidate)
                    for root, dirs, files in os.walk(project_root):
                        dirs[:] = [d for d in dirs if d.lower() not in IGNORED_PARTS]
                        if base_name in files:
                            resolved_path = os.path.abspath(os.path.join(root, base_name))
                            break
            if resolved_path and os.path.exists(resolved_path) and not os.path.isdir(resolved_path):
                try:
                    if os.path.commonpath([abs_project_root, resolved_path]) == abs_project_root:
                        norm_res = resolved_path.replace("\\", "/").lower()
                        if not any(ig in norm_res.split("/") for ig in IGNORED_PARTS):
                            return resolved_path
                except ValueError:
                    pass
            return None

        module_ref_re = re.compile(
            r"""(?:Module|Cannot find module|export[^'"]*from)\s+['"]((?:\.\.?/|@/)[^'"]+)['"]""",
            re.IGNORECASE,
        )

        for line in lines:
            line_files: list[str] = []
            for pattern in patterns:
                matches = re.findall(pattern, line, re.IGNORECASE)
                for match in matches:
                    file_candidate = match[0] if isinstance(match, tuple) else match
                    file_candidate = file_candidate.strip().strip("'\"()[]")
                    resolved_path = _resolve_candidate(file_candidate)
                    if resolved_path:
                        line_files.append(resolved_path)
                        if resolved_path not in failing_files:
                            failing_files.append(resolved_path)

            # Resolve cross-file module imports mentioned on the same error line
            # (e.g. "src/pages/AboutUs.tsx(3,10): error TS2305: Module '../api/client' has no exported member 'api'.")
            for mod_spec in module_ref_re.findall(line):
                base_dirs = [os.path.dirname(fp) for fp in line_files] or [os.path.join(abs_project_root, "src"), abs_project_root]
                if mod_spec.startswith("@/"):
                    mod_bases = [os.path.abspath(os.path.join(abs_project_root, "src", mod_spec[2:]))]
                else:
                    mod_bases = [os.path.abspath(os.path.join(bd, mod_spec)) for bd in base_dirs]
                for mb in mod_bases:
                    for ext_cand in ("", ".ts", ".tsx", ".js", ".jsx", ".vue", "/index.ts", "/index.tsx", "/index.js"):
                        cand_path = os.path.abspath(mb + ext_cand)
                        if os.path.exists(cand_path) and os.path.isfile(cand_path):
                            try:
                                if os.path.commonpath([abs_project_root, cand_path]) == abs_project_root:
                                    norm_res = cand_path.replace("\\", "/").lower()
                                    if not any(ig in norm_res.split("/") for ig in IGNORED_PARTS) and cand_path not in failing_files:
                                        failing_files.append(cand_path)
                            except ValueError:
                                pass

        # If the error points to dependency / resolution / peer-dep issues, include package.json
        if re.search(
            r"ERESOLVE|ETARGET|ENOTFOUND|EBADENGINE|peer dependency|No matching version found|Cannot find package|Failed to resolve import",
            error_log,
            re.IGNORECASE,
        ):
            for pkg_cand in ("package.json", "frontend/package.json"):
                pkg_abs = os.path.join(project_root, pkg_cand)
                if os.path.exists(pkg_abs) and pkg_abs not in failing_files:
                    failing_files.insert(0, pkg_abs)
                    break

        # If no specific file matched from patterns, check common entry files for the framework
        if not failing_files:
            cands = []
            fw_lower = framework.lower()
            if fw_lower == "vue":
                cands = ["src/App.vue", "src/main.js", "src/main.ts", "App.vue", "vite.config.js", "index.html"]
            elif fw_lower == "svelte":
                cands = ["src/App.svelte", "src/main.js", "src/main.ts", "App.svelte", "vite.config.js", "index.html"]
            elif fw_lower == "angular":
                cands = ["src/main.ts", "src/app/app.component.ts", "src/app/app.routes.ts", "angular.json", "index.html"]
            elif fw_lower == "astro":
                cands = ["src/pages/index.astro", "astro.config.mjs"]
            elif fw_lower in ["react", "nextjs"]:
                cands = ["src/App.jsx", "src/App.tsx", "src/main.jsx", "src/main.tsx", "src/index.js", "App.jsx", "pages/index.jsx", "app/page.jsx", "index.html"]
            else:
                cands = ["index.html", "src/main.js", "src/App.jsx", "App.jsx"]

            for rel_c in cands:
                cand = os.path.join(project_root, rel_c)
                if os.path.exists(cand) and cand not in failing_files:
                    failing_files.append(cand)
                    break

        return failing_files

    async def debug_project_build(
        self,
        project_root: str,
        build_cmd: list[str],
        initial_error_log: str,
        max_attempts: int = 3,
        framework: str = "react",
        output_dir: Optional[str] = None,
        output_marker: Optional[str] = None,
    ) -> Tuple[bool, str, Dict[str, str]]:
        """
        Autonomous Multi-Step AI Debugging Loop:
        1. Identifies failing files from error output (excluding vendor libraries).
        2. Applies AI code repair to each failing file tailored to framework.
        3. Re-runs build command.
        4. Repeats up to `max_attempts` until build succeeds or max iterations reached.
        Returns: (is_success, final_log, dict_of_repaired_files)
        """
        command_parts = [str(part) for part in build_cmd]
        if len(command_parts) >= 3 and command_parts[-2] in ("run", "run-script"):
            build_script_name = command_parts[-1]
        else:
            build_script_name = "build"
        if not re.fullmatch(r"[A-Za-z0-9:_-]{1,50}", build_script_name) or build_script_name.startswith("-"):
            return False, "Build command is not an approved npm script.", {}

        loop = asyncio.get_running_loop()
        current_error_log = initial_error_log
        repaired_files = {}
        installed_pkg_hash: Optional[str] = None

        def _pkg_hash() -> str:
            import hashlib
            pkg_file = os.path.join(project_root, "package.json")
            if not os.path.isfile(pkg_file):
                return ""
            try:
                return hashlib.sha256(open(pkg_file, "rb").read()).hexdigest()
            except Exception:
                return ""

        def _artifact_ok() -> bool:
            if not output_dir or not output_marker:
                return True
            root_path = os.path.realpath(project_root)
            marker_path = os.path.realpath(os.path.join(project_root, output_dir, output_marker))
            return marker_path.startswith(root_path + os.sep) and os.path.isfile(marker_path)

        installed_pkg_hash = _pkg_hash() if os.path.isdir(os.path.join(project_root, "node_modules")) else None

        for attempt in range(1, max_attempts + 1):
            logger.info(f"🛠️ [AI Debugger] Starting automated repair iteration {attempt}/{max_attempts} for {framework.upper()} project {project_root}...")

            # 0. Check for index.html entry script mismatch
            index_html_p = os.path.join(project_root, "index.html")
            if os.path.exists(index_html_p):
                try:
                    with open(index_html_p, "r", encoding="utf-8", errors="ignore") as f:
                        h_content = f.read()
                    
                    orig_h = h_content
                    # Ensure index.html doesn't have stray elements after </html>
                    if "</html>" in h_content:
                        h_content = h_content.split("</html>")[0] + "</html>\n"

                    # Match script tag to existing entry file in src/
                    src_p = os.path.join(project_root, "src")
                    if os.path.isdir(src_p):
                        src_files = os.listdir(src_p)
                        for entry_cand in ["main.jsx", "main.tsx", "main.js", "main.ts", "index.jsx", "index.tsx", "index.js", "index.ts"]:
                            if entry_cand in src_files:
                                h_content = re.sub(r'src=["\'](?:\./)?(?:src/)?(?:main|index)\.[a-zA-Z0-9]+["\']', f'src="./src/{entry_cand}"', h_content)
                                break

                    if h_content != orig_h:
                        with open(index_html_p, "w", encoding="utf-8") as f:
                            f.write(h_content)
                        repaired_files[os.path.relpath(index_html_p, project_root)] = h_content
                        logger.info(f"✅ [AI Debugger] Fixed entry script in index.html")
                except Exception as e_html:
                    logger.warning(f"AI Debugger index.html check skipped: {e_html}")

            failing_files = self.extract_failing_files_from_error(project_root, current_error_log, framework=framework)
            logger.info(f"🔍 [AI Debugger] Identified {len(failing_files)} potentially failing file(s): {failing_files}")

            def run_build_check():
                nonlocal installed_pkg_hash
                from types import SimpleNamespace
                from app.services.studio_runtime import studio_runtime, StudioRuntimeError
                try:
                    return studio_runtime.run_project_build_sync(
                        project_root,
                        script_name=build_script_name,
                        timeout_seconds=int(getattr(settings, "STUDIO_BUILD_TIMEOUT_SECONDS", 240)),
                        output_dir=output_dir,
                    )
                except StudioRuntimeError:
                    if getattr(settings, "ENVIRONMENT", "development").lower() == "production":
                        raise
                    import shutil
                    import subprocess
                    npm_bin = shutil.which("npm")
                    if not npm_bin:
                        raise
                    env_map = {**os.environ, "NODE_ENV": "development", "CI": "1"}
                    bin_dir = os.path.join(project_root, "node_modules", ".bin")
                    has_tsc = os.path.exists(os.path.join(bin_dir, "tsc")) or os.path.exists(os.path.join(bin_dir, "tsc.cmd"))
                    has_vite = os.path.exists(os.path.join(bin_dir, "vite")) or os.path.exists(os.path.join(bin_dir, "vite.cmd"))
                    current_pkg_hash = _pkg_hash()
                    need_install = (
                        not os.path.isdir(os.path.join(project_root, "node_modules"))
                        or (not has_tsc and not has_vite)
                        or (current_pkg_hash != installed_pkg_hash)
                    )
                    install_logs = ""
                    if need_install:
                        inst = subprocess.run(
                            [npm_bin, "install", "--include=dev", "--ignore-scripts", "--prefer-offline", "--no-audit", "--no-fund", "--progress=false"],
                            cwd=project_root,
                            env=env_map,
                            capture_output=True,
                            text=True,
                            timeout=300,
                        )
                        install_logs = ((inst.stdout or "") + "\n" + (inst.stderr or "")).strip()
                        if inst.returncode != 0:
                            return SimpleNamespace(exit_code=inst.returncode, logs=install_logs)
                        installed_pkg_hash = current_pkg_hash
                    proc = subprocess.run(
                        [npm_bin, "run", build_script_name],
                        cwd=project_root,
                        env=env_map,
                        capture_output=True,
                        text=True,
                        timeout=300,
                    )
                    combined = "\n".join(p for p in (install_logs, proc.stdout or "", proc.stderr or "") if p and p.strip())
                    return SimpleNamespace(exit_code=proc.returncode, logs=combined)

            # Step 1: Fast Heuristic AST Repair pass (instant syntax healing without LLM latency)
            heuristic_repaired = False
            for fpath in failing_files:
                try:
                    if not os.path.exists(fpath) or os.path.isdir(fpath):
                        continue
                    with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                        original_code = f.read()
                    f_ext = os.path.splitext(fpath)[1].lower()
                    quick_fix = self.sanitize_code_heuristics(original_code, f_ext, framework)
                    if quick_fix and quick_fix != original_code:
                        with open(fpath, "w", encoding="utf-8") as f:
                            f.write(quick_fix)
                        rel_name = os.path.relpath(fpath, project_root)
                        repaired_files[rel_name] = quick_fix
                        heuristic_repaired = True
                        logger.info(f"⚡ [AI Debugger] Applied instant AST heuristic repair to {rel_name}")
                except Exception as e_heur:
                    logger.warning(f"AST heuristic pass skipped for {fpath}: {e_heur}")

            if heuristic_repaired:
                build_res = await loop.run_in_executor(None, run_build_check)
                if build_res.exit_code == 0 and _artifact_ok():
                    logger.info(f"🎉 [AI Debugger] Build SUCCEEDED via instant AST heuristic healing!")
                    return True, "Build succeeded after instant AST syntax self-repair.", repaired_files

            # Step 2: Full AI-driven Debugging Agent pass for remaining issues
            for fpath in failing_files:
                try:
                    if not os.path.exists(fpath) or os.path.isdir(fpath):
                        continue

                    with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                        original_code = f.read()

                    rel_name = os.path.relpath(fpath, project_root)
                    fixed_code = await self.debug_code_with_ai(
                        code=original_code,
                        filename=rel_name,
                        error_message=current_error_log,
                        framework=framework,
                    )

                    if fixed_code and fixed_code != original_code:
                        with open(fpath, "w", encoding="utf-8") as f:
                            f.write(fixed_code)
                        repaired_files[rel_name] = fixed_code
                        logger.info(f"✅ [AI Debugger] Successfully repaired and saved {rel_name}")

                except Exception as e_file:
                    logger.error(f"❌ [AI Debugger] Failed to repair file {fpath}: {e_file}")

            # 2. Re-test the build in a fresh isolated workspace.
            build_res = await loop.run_in_executor(None, run_build_check)
            if build_res.exit_code == 0:
                if _artifact_ok():
                    logger.info(f"🎉 [AI Debugger] Build SUCCEEDED after {attempt} repair iteration(s)!")
                    return True, "Build succeeded after AI Debugger self-repair.", repaired_files
                current_error_log = f"Build exited 0 without producing required artifact {output_dir}/{output_marker}."
            else:
                current_error_log = build_res.logs or "Isolated build failed without diagnostic output."
            logger.warning(f"⚠️ [AI Debugger] Build iteration {attempt} failed: {current_error_log[:200]}...")

        return False, current_error_log, repaired_files


# Singleton instance
ai_debugger = AIDebuggerService()
