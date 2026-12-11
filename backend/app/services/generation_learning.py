"""Trusted lessons and conservative source guards for recurring generator failures."""
import re

VALIDATION_LESSONS = {
    "api_route_contract": {
        "category": "backend", "title": "Frontend and backend API agreement",
        "markers": ("api_mismatch", "missing backend api", "404 not found", "responsevalidationerror"),
        "rule": "Match frontend API paths, methods, request fields and response schemas to actual backend routes. Verify endpoint behavior using the final generated source before claiming functionality.",
    },
    "backend_syntax_contract": {
        "category": "backend", "title": "Valid backend source",
        "markers": ("syntaxerror", "indentationerror", "backend python build check failed"),
        "rule": "Parse and compile every backend Python file, preserve repaired files, and re-run the startup probe after repairs. Never claim runtime success from syntax checks alone.",
    },
    "component_prop_contract": {
        "category": "frontend", "title": "Shared component prop contracts",
        "markers": ("ts2322", "is not assignable to type", "component_prop_contract"),
        "rule": "Use one shared navigation data contract in every caller and component. Never mix label/href with name/path. Type-check every shipped source file, including unused scaffold files. Every visible action needs a readable label or an accessible icon label.",
    },
    "tailwind_config_conflict": {
        "category": "frontend", "title": "One complete styling configuration",
        "markers": ("tailwind_config_conflict", "unknown utility", "does not exist. if", "cannot apply unknown"),
        "rule": "Ship exactly one Tailwind configuration per frontend. Preserve the generated design tokens when merging scaffold files. Define every custom color utility used by components and import the theme stylesheet before Tailwind directives. Check button foreground/background contrast in the rendered page.",
    },
    "backend_import_contract": {
        "category": "backend", "title": "Backend startup imports",
        "markers": ("modulenotfounderror", "importerror", "permissionerror"),
        "rule": "Keep backend package paths, working directory and startup module consistent. Runtime probes must expose the staged app files and writable upload/cache directories to the unprivileged process. Separate sandbox failures from application failures.",
    },
    "build_verification_contract": {
        "category": "validation", "title": "Verify the delivered source",
        "markers": ("command timed out", "verification failed", "syntaxerror", "error ts", "final frontend"),
        "rule": "Verify the same source that is packaged. Preserve repaired files before reporting success. Timeouts mean verification is incomplete; retain source with explicit warnings and do not repeatedly send infrastructure timeouts to code repair agents.",
    },
}


def merge_frontend_scaffold(scaffold: dict[str, str], generated: dict[str, str]) -> dict[str, str]:
    """A generated config replaces the scaffold config, including its extension."""
    result = dict(scaffold)
    for family in ("tailwind.config.", "postcss.config.", "vite.config."):
        if any(path.rsplit("/", 1)[-1].startswith(family) for path in generated):
            result = {path: code for path, code in result.items()
                      if not path.rsplit("/", 1)[-1].startswith(family)}
    result.update(generated)
    # Adapt the known scaffold's literal menu when the generated Navbar changes
    # its interface. Do not rewrite arbitrary generated component expressions.
    for finding in frontend_regression_findings(result):
        path = finding["file"]
        if finding["category"] != "component_prop_contract" or path in generated:
            continue
        code = result[path]
        menu = re.search(r"(const\s+navLinks\s*=\s*\[)(.*?)(\]\s*;)", code, re.DOTALL)
        if menu and len(re.findall(r"\bnavLinks\b", code)) == 2:
            literal = menu.group(2)
            # Only handle plain string-valued menu objects from our scaffold.
            residue = re.sub(r"\{\s*label\s*:\s*(['\"])[^'\"]*\1\s*,\s*href\s*:\s*(['\"])[^'\"]*\2\s*\}", "", literal)
            if not residue.strip(" \t\r\n,"):
                literal = re.sub(r"\blabel\s*:", "name:", literal)
                literal = re.sub(r"\bhref\s*:", "path:", literal)
                result[path] = code[:menu.start(2)] + literal + code[menu.end(2):]
    return result


def frontend_regression_findings(files: dict[str, str]) -> list[dict[str, str]]:
    findings = []
    configs = [p for p in files if p.rsplit("/", 1)[-1].startswith("tailwind.config.")]
    if len(configs) > 1:
        findings.append({"severity": "critical", "category": "tailwind_config_conflict", "file": configs[0],
                         "message": "tailwind_config_conflict: multiple Tailwind configurations can hide generated color tokens."})
    navbar = next((code for path, code in files.items() if path.endswith(("/Navbar.tsx", "/Navbar.jsx"))), "")
    if re.search(r"links\s*:\s*Array\s*<\s*\{\s*name\s*:\s*string\s*;\s*path\s*:\s*string", navbar):
        for path, code in files.items():
            if re.search(r"<Navbar\s+links=\{navLinks\}", code) and re.search(r"const\s+navLinks\s*=\s*\[\s*\{\s*label\s*:", code):
                findings.append({"severity": "critical", "category": "component_prop_contract", "file": path,
                                 "message": "component_prop_contract: Navbar expects name/path but navLinks supplies label/href. Preserve labels and routes while matching the declared component props."})
    return findings
