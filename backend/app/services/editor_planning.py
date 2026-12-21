"""Validate editor plans against the actual archive before offering approval."""

import re
import posixpath


def editor_source_dependencies(source_files, roots):
    """Follow local HTML assets and module imports so SPA and script edits stay usable."""
    found = set()
    pending = list(roots)
    while pending:
        name = pending.pop()
        if name in found or name not in source_files:
            continue
        found.add(name)
        source = source_files[name]
        refs = re.findall(r'''(?:src|href)\s*=\s*["']([^"']+)["']''', source) if name.endswith((".html", ".htm")) else []
        refs += re.findall(r'''(?:from\s*|import\s*\(?\s*|require\s*\(\s*)["']([^"']+)["']''', source)
        for ref in refs:
            ref = ref.split("?")[0].split("#")[0]
            if not ref or ":" in ref or ref.startswith("//"):
                continue
            base = posixpath.normpath(posixpath.join(posixpath.dirname(name), ref))
            candidates = [base]
            if ref.startswith("/"):
                candidates = [ref.lstrip("/"), "frontend/" + ref.lstrip("/")]
            for candidate in candidates:
                for suffix in ("", ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", "/index.js", "/index.jsx", "/index.ts", "/index.tsx"):
                    dep = candidate + suffix
                    # Navigation destinations are not editable dependencies.
                    if dep in source_files and not dep.endswith((".html", ".htm")):
                        pending.append(dep)
                        break
    return found


def validate_editor_plan(plan, source_files, target_pages, scoped_css, scope, prompt):
    if not isinstance(plan, dict):
        raise ValueError("Return a JSON object containing summary and steps.")
    summary = plan.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("Provide a nonempty summary.")
    raw_steps = plan.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ValueError("Provide a nonempty steps array.")

    def strings(value, field):
        if not isinstance(value, list) or any(not isinstance(v, str) for v in value):
            raise ValueError(f"{field} must be an array of strings.")
        return list(dict.fromkeys(v.strip() for v in value if v.strip()))

    def path(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Each step needs an exact relative file path.")
        value = value.strip().replace("\\", "/")
        if value.startswith("/") or ":" in value or any(p in ("", ".", "..") for p in value.split("/")) or any(ord(c) < 32 for c in value):
            raise ValueError("Use safe, archive-relative file paths.")
        return value

    known = {name.replace("\\", "/"): name for name in source_files}
    allowed = editor_source_dependencies(source_files, target_pages + scoped_css)
    can_create = bool(re.search(r"\b(?:add|create|build|new|implement|introduce)\b", prompt, re.I))
    steps = []
    narrowed = False
    for step in raw_steps:
        if not isinstance(step, dict):
            raise ValueError("Each step must be an object.")
        filename = path(step.get("file"))
        action = step.get("action", "edit")
        description = step.get("description")
        if action not in ("edit", "create"):
            raise ValueError("Step action must be edit or create.")
        if not isinstance(description, str) or not description.strip():
            raise ValueError("Each step needs a concrete description.")
        if action == "edit" and filename not in known:
            raise ValueError(f"Cannot edit nonexistent file: {filename}")
        if action == "create" and (filename in known or not can_create):
            raise ValueError("Create only new files needed for an explicitly requested addition.")
        # Compare complete paths: sibling directories can contain identical basenames.
        if action == "edit" and scope == "current_page" and target_pages and filename not in allowed:
            narrowed = True
            continue
        selectors = strings(step.get("selectors", []), "selectors")[:8]
        entry = {"file": known.get(filename, filename), "action": action, "description": description.strip()}
        if selectors:
            entry["selectors"] = selectors
        if entry not in steps:
            steps.append(entry)
    if not steps:
        raise ValueError("No actionable steps remain within the requested page scope.")

    # Derive displayed file lists from validated steps, not untrusted model metadata.
    pages = [s["file"] for s in steps if s["file"].lower().endswith((".html", ".htm"))]
    shared = [s["file"] for s in steps if s["file"] not in pages]
    return {
        "summary": (
            "Planned changes: " + "; ".join(f"{s['file']}: {s['description']}" for s in steps)
            if narrowed else summary.strip()
        ),
        "steps": steps,
        "target_pages": list(dict.fromkeys(pages)),
        "shared_files": list(dict.fromkeys(shared)),
        "design_audit": strings(plan.get("design_audit", []), "design_audit")[:10],
    }
