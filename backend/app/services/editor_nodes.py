"""Source-preserving HTML/JSX anchors shared by extraction, canvas and saves."""
from __future__ import annotations

import hashlib
import html
import posixpath
import re
from functools import lru_cache
from typing import Any

EDITABLE = frozenset("h1 h2 h3 h4 h5 h6 p span a button img section article div header footer nav li label blockquote strong em input textarea select".split())
ATTR = re.compile(r'''\s(data-studio-id|href|src|alt|id|class|className)\s*=\s*(["'])(.*?)\2''', re.S)
INTERNAL = re.compile(
    r'''\s+data-studio-(?:id|file|path|selected|hover|deleted|prev-display|card-deleted|dynamic|overlay)(?:\s*=\s*(?:"[^"]*"|'[^']*'))?'''
)


@lru_cache(maxsize=2)
def _language(jsx):
    from tree_sitter import Language
    import tree_sitter_html
    import tree_sitter_typescript

    return Language(tree_sitter_typescript.language_tsx() if jsx else tree_sitter_html.language())


def _parser(jsx):
    from tree_sitter import Parser

    return Parser(_language(jsx))


_SUPPORTED_EXTS = (".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte")


def _opening_tag_match(raw: bytes, node):
    element = node.type in _ELEM_TYPES
    opening = next((c for c in node.children if c.type in _OPENING_TYPES), node) if element else None
    tag_match = re.match(rb"<([A-Za-z][\w:-]*)", raw[opening.start_byte:opening.end_byte]) if opening else None
    return opening, tag_match


def source_nodes(source: str, filename: str) -> list[dict]:
    low = filename.lower()
    if not low.endswith(_SUPPORTED_EXTS):
        return []
    jsx = low.endswith((".jsx", ".tsx"))
    is_vue = low.endswith(".vue")
    is_svelte = low.endswith(".svelte")
    is_mustache = is_vue or low.endswith(".component.html")
    raw = source.encode("utf-8")
    root = _parser(jsx).parse(raw).root_node
    nodes = []
    def visit(node, path, counters, parent_section="", in_template=not is_vue):
        opening, tag_match = _opening_tag_match(raw, node)
        if tag_match:
            tag = tag_match.group(1).decode()
            closing = next((c for c in reversed(node.children) if c.type in ("end_tag", "jsx_closing_element")), None)
            if not in_template:
                if is_vue and tag.lower() == "template":
                    for child in node.children:
                        if child != opening and child != closing:
                            visit(child, path, counters, parent_section, True)
                return
            count = counters.get(tag, 0)
            counters[tag] = count + 1
            path = f"{path}/{tag}[{count}]"
            opening_text = raw[opening.start_byte:opening.end_byte].decode()
            attrs = {m.group(1): html.unescape(m.group(3)) for m in ATTR.finditer(opening_text)}
            node_id = attrs.get("data-studio-id") or "sn-" + hashlib.sha256((filename.replace('\\', '/') + ':' + path).encode()).hexdigest()[:20]
            section = attrs.get("id") or parent_section
            if tag in ("nav", "footer", "header") and not section:
                section = "navbar" if tag in ("nav", "header") else "footer"
            if tag in EDITABLE:
                inner_start = opening.end_byte
                inner_end = closing.start_byte if closing else inner_start
                text_nodes = []
                dynamic = False
                def text_leaves(n):
                    nonlocal dynamic
                    if n.type == "jsx_expression":
                        dynamic = True
                        return
                    if n.type in ("text", "jsx_text", "entity", "html_character_reference"):
                        frag = raw[n.start_byte:n.end_byte].decode(errors="ignore")
                        if (is_svelte and "{" in frag) or (is_mustache and "{{" in frag):
                            dynamic = True
                        text_nodes.append((n.start_byte, n.end_byte))
                    elif n.type not in ("start_tag", "end_tag", "jsx_opening_element", "jsx_closing_element", "script_element", "style_element"):
                        for c in n.children:
                            text_leaves(c)
                if closing:
                    for child in node.children:
                        text_leaves(child)
                text = html.unescape("".join(raw[a:b].decode() for a, b in text_nodes)).strip()
                nodes.append(dict(id=node_id, file=filename, path=path, tag=tag, text=text,
                                  href=attrs.get("href"), src=attrs.get("src"), alt=attrs.get("alt"),
                                  section_id=section, text_editable=bool(closing) and not dynamic and tag.lower() not in ("input", "textarea", "select", "img"),
                                  start=node.start_byte, end=node.end_byte, opening_start=opening.start_byte,
                                  opening_end=opening.end_byte, inner_start=inner_start, inner_end=inner_end,
                                  text_spans=text_nodes, anchored="data-studio-id" in attrs))
            child_counts = {}
            for child in node.children:
                if child != opening and child != closing:
                    visit(child, path, child_counts, section, True)
        else:
            for child in node.children:
                visit(child, path, counters, parent_section, in_template)
    visit(root, "", {})
    return nodes


def public_nodes(source, filename):
    hidden = {"start", "end", "opening_start", "opening_end", "inner_start", "inner_end", "text_spans", "anchored"}
    return [{k: v for k, v in n.items() if k not in hidden} for n in source_nodes(source, filename)]


def normalize_nodes(source, filename):
    raw = source.encode()
    for n in reversed(source_nodes(source, filename)):
        if n["anchored"]:
            continue
        pos = n["opening_end"] - 1
        if raw[pos - 1:pos] == b"/":
            pos -= 1
            while pos > n["opening_start"] and raw[pos - 1:pos] in (b" ", b"\t"):
                pos -= 1
        dynamic_attr = ' data-studio-dynamic="1"' if (not n["text_editable"] and n["tag"] != "img") else ""
        attribute = f' data-studio-id="{n["id"]}" data-studio-file="{html.escape(filename, quote=True)}"{dynamic_attr}'.encode()
        raw = raw[:pos] + attribute + raw[pos:]
    return raw.decode()


def strip_editor_attributes(source: str) -> str:
    return INTERNAL.sub("", source)


FONT_FAMILIES = {
    "Inter": ("'Inter', system-ui, sans-serif", "Inter:wght@300;400;500;600;700;800"),
    "Plus Jakarta Sans": ("'Plus Jakarta Sans', system-ui, sans-serif", "Plus+Jakarta+Sans:wght@400;500;600;700;800"),
    "Poppins": ("'Poppins', system-ui, sans-serif", "Poppins:wght@300;400;500;600;700;800"),
    "DM Sans": ("'DM Sans', system-ui, sans-serif", "DM+Sans:wght@400;500;700"),
    "Outfit": ("'Outfit', system-ui, sans-serif", "Outfit:wght@400;500;600;700;800"),
    "Space Grotesk": ("'Space Grotesk', system-ui, sans-serif", "Space+Grotesk:wght@400;500;600;700"),
    "Playfair Display": ("'Playfair Display', Georgia, serif", "Playfair+Display:wght@400;500;600;700;800"),
    "Merriweather": ("'Merriweather', Georgia, serif", "Merriweather:wght@400;700"),
    "Lora": ("'Lora', Georgia, serif", "Lora:wght@400;500;600;700"),
    "Montserrat": ("'Montserrat', system-ui, sans-serif", "Montserrat:wght@400;500;600;700;800"),
    "Raleway": ("'Raleway', system-ui, sans-serif", "Raleway:wght@400;500;600;700"),
    "JetBrains Mono": ("'JetBrains Mono', monospace", "JetBrains+Mono:wght@400;500;600;700"),
    "Fira Code": ("'Fira Code', monospace", "Fira+Code:wght@400;500;600;700"),
    "Georgia": ("Georgia, 'Times New Roman', serif", None),
    "System UI": ("system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif", None),
}

_LAYOUT_CSS_HEADER = "/* Studio typography, alignment & resize rules */"
_SAFE_LENGTH_RE = re.compile(r"^(?:auto|inherit|none|fit-content|\d+(?:\.\d+)?(?:px|rem|em|%|vw|vh))$", re.I)
_SAFE_OFFSET_RE = re.compile(r"^(?:auto|0|-?\d+(?:\.\d+)?(?:px|rem|em|%))$", re.I)
_SAFE_SPACING_RE = re.compile(r"^(?:auto|0|\d+(?:\.\d+)?(?:px|rem|em|%))(?:\s+(?:auto|0|\d+(?:\.\d+)?(?:px|rem|em|%))){0,3}$", re.I)
_SAFE_COLOR_RE = re.compile(
    r"^(?:#(?:[0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})|rgba?\(\s*\d{1,3}%?\s*,\s*\d{1,3}%?\s*,\s*\d{1,3}%?\s*(?:,\s*(?:0|1|0?\.\d+)\s*)?\)|transparent|inherit|currentcolor)$",
    re.I,
)
_ELEM_TYPES = ("element", "self_closing_tag", "jsx_element", "jsx_self_closing_element")
_OPENING_TYPES = ("start_tag", "jsx_opening_element", "self_closing_tag")


def _build_node_tree(source: str, filename: str):
    low = filename.lower()
    jsx = low.endswith((".jsx", ".tsx"))
    is_vue = low.endswith(".vue")
    raw = source.encode("utf-8")
    root = _parser(jsx).parse(raw).root_node
    id_by_ts: dict[tuple[int, int], str] = {}
    parent_by_ts: dict[tuple[int, int], Any] = {}

    def walk(node, path, counters, parent_elem, in_template=not is_vue):
        opening, tag_match = _opening_tag_match(raw, node)
        if tag_match:
            tag = tag_match.group(1).decode()
            closing = next((c for c in reversed(node.children) if c.type in ("end_tag", "jsx_closing_element")), None)
            if not in_template:
                if is_vue and tag.lower() == "template":
                    for child in node.children:
                        if child != opening and child != closing:
                            walk(child, path, counters, node, True)
                return
            count = counters.get(tag, 0)
            counters[tag] = count + 1
            path = f"{path}/{tag}[{count}]"
            opening_text = raw[opening.start_byte:opening.end_byte].decode()
            attrs = {m.group(1): html.unescape(m.group(3)) for m in ATTR.finditer(opening_text)}
            node_id = attrs.get("data-studio-id") or "sn-" + hashlib.sha256((filename.replace("\\", "/") + ":" + path).encode()).hexdigest()[:20]
            key = (node.start_byte, node.end_byte)
            id_by_ts[key] = node_id
            if parent_elem is not None:
                parent_by_ts[key] = parent_elem
            child_counts = {}
            for child in node.children:
                if child != opening and child != closing:
                    walk(child, path, child_counts, node, True)
        else:
            next_parent = node if node.type in ("document", "fragment", "program") and parent_elem is None else parent_elem
            for child in node.children:
                walk(child, path, counters, next_parent, in_template)

    walk(root, "", {}, root)
    return raw, id_by_ts, parent_by_ts


def _alias_candidates(filename: str, raw_file: str | None = None) -> list[str]:
    out: list[str] = []
    for cand in (filename, raw_file, filename.split("/", 1)[1] if "/" in filename else None):
        clean = str(cand or "").replace("\\", "/").lstrip("/")
        if clean and clean not in out:
            out.append(clean)
    return out


def _resolve_node_with_aliases(source: str, filename: str, node_id: str, raw_file: str | None = None) -> tuple[str, dict]:
    for cand in _alias_candidates(filename, raw_file):
        cand_src = normalize_nodes(source, cand)
        matches = [n for n in source_nodes(cand_src, cand) if n["id"] == node_id]
        if len(matches) == 1:
            return cand_src, matches[0]
    raise ValueError("The selected node is stale or ambiguous. Refresh the inspector and try again.")


def _reorder_node(source: str, filename: str, edit: dict) -> str:
    """Safely reorder an HTML/JSX element relative to its direct sibling elements."""
    raw_file = edit.get("raw_file") or edit.get("file")
    node_id = edit.get("node_id")
    raw = b""
    id_by_ts: dict[tuple[int, int], str] = {}
    parent_by_ts: dict[tuple[int, int], Any] = {}
    matches: list[tuple[int, int]] = []
    norm_source = source
    for cand in _alias_candidates(filename, raw_file):
        cand_src = normalize_nodes(source, cand)
        raw, id_by_ts, parent_by_ts = _build_node_tree(cand_src, cand)
        matches = [k for k, nid in id_by_ts.items() if nid == node_id]
        if len(matches) == 1:
            norm_source = cand_src
            break
    if len(matches) != 1:
        raise ValueError("The selected node is stale or ambiguous. Refresh the inspector and try again.")
    target_key = matches[0]
    parent = parent_by_ts.get(target_key)
    if parent is None:
        return norm_source
    siblings = [c for c in parent.children if c.type in _ELEM_TYPES]
    if len(siblings) < 2:
        return norm_source
    sib_keys = [(c.start_byte, c.end_byte) for c in siblings]
    if target_key not in sib_keys:
        raise ValueError("Selected element cannot be moved out of its container.")
    src_idx = sib_keys.index(target_key)

    direction = str(edit.get("direction") or "").lower()
    target_sibling_id = edit.get("target_node_id")
    position = str(edit.get("position") or "before").lower()
    if direction == "up":
        dst_idx = src_idx - 1
    elif direction == "down":
        dst_idx = src_idx + 1
    elif target_sibling_id:
        tgt_matches = [i for i, sk in enumerate(sib_keys) if id_by_ts.get(sk) == target_sibling_id]
        if len(tgt_matches) != 1:
            raise ValueError("Elements can only be reordered within the same container/section.")
        raw_tgt = tgt_matches[0]
        if position == "after":
            dst_idx = raw_tgt if raw_tgt > src_idx else raw_tgt + 1
        else:
            dst_idx = raw_tgt - 1 if raw_tgt > src_idx else raw_tgt
    else:
        raise ValueError("Specify reorder direction ('up'/'down') or target sibling node.")

    if dst_idx < 0 or dst_idx >= len(sib_keys) or dst_idx == src_idx:
        return source

    lo, hi = min(src_idx, dst_idx), max(src_idx, dst_idx)
    span_start, span_end = sib_keys[lo][0], sib_keys[hi][1]
    # Guard: never move across dynamic JSX expressions or non-whitespace inline text nodes
    for child in parent.children:
        if child.start_byte >= span_start and child.end_byte <= span_end:
            if child.type == "jsx_expression":
                raise ValueError("Cannot reorder across dynamic JSX expressions.")
            if child.type in ("text", "jsx_text") and raw[child.start_byte:child.end_byte].decode("utf-8", errors="ignore").strip():
                raise ValueError("Cannot reorder across inline text nodes.")

    chunks = [raw[a:b] for a, b in sib_keys]
    gaps = [raw[sib_keys[i][1]:sib_keys[i + 1][0]] for i in range(len(sib_keys) - 1)]
    moved = chunks.pop(src_idx)
    chunks.insert(dst_idx, moved)
    rebuilt = [raw[:sib_keys[0][0]]]
    for i, chunk in enumerate(chunks):
        rebuilt.append(chunk)
        if i < len(gaps):
            rebuilt.append(gaps[i])
    rebuilt.append(raw[sib_keys[-1][1]:])
    return b"".join(rebuilt).decode("utf-8")


def validate_style_updates(styles: dict[str, Any]) -> dict[str, str]:
    """Validate allowed typography, alignment, spacing, and resize CSS properties."""
    out: dict[str, str] = {}
    for key, raw_val in (styles or {}).items():
        if raw_val is None or str(raw_val).strip() == "":
            css_key = re.sub(r"([A-Z])", r"-\1", key).lower()
            if css_key in {
                "font-family", "font-size", "font-weight", "line-height", "letter-spacing",
                "text-align", "display", "flex-direction", "justify-content", "align-items",
                "gap", "width", "max-width", "height", "padding", "margin",
                "position", "left", "top", "z-index",
                "color", "background-color", "background-image", "border-color",
            }:
                out[css_key] = ""
            continue
        val = str(raw_val).strip()
        if any(bad in val.lower() for bad in ("{", "}", ";", "<", ">", "/*", "*/", "url(", "expression(")):
            raise ValueError(f"Unsafe CSS value for {key}")
        if key == "fontFamily":
            clean_name = val.strip("'\"").split(",")[0].strip()
            if clean_name not in FONT_FAMILIES:
                raise ValueError(f"Unsupported font family: {clean_name}")
            out["font-family"] = FONT_FAMILIES[clean_name][0]
        elif key == "fontSize":
            if not re.fullmatch(r"\d+(?:\.\d+)?(?:px|rem|em)", val, re.I):
                raise ValueError("Invalid font size")
            out["font-size"] = val.lower()
        elif key == "fontWeight":
            if val.lower() not in {"normal", "bold", "100", "200", "300", "400", "500", "600", "700", "800", "900"}:
                raise ValueError("Invalid font weight")
            out["font-weight"] = val.lower()
        elif key == "lineHeight":
            if not re.fullmatch(r"(?:\d+(?:\.\d+)?(?:px|rem|em)?)", val, re.I):
                raise ValueError("Invalid line height")
            out["line-height"] = val.lower()
        elif key == "letterSpacing":
            if not re.fullmatch(r"-?\d+(?:\.\d+)?(?:px|em|rem)", val, re.I):
                raise ValueError("Invalid letter spacing")
            out["letter-spacing"] = val.lower()
        elif key == "textAlign":
            if val.lower() not in {"left", "center", "right", "justify"}:
                raise ValueError("Invalid text alignment")
            out["text-align"] = val.lower()
        elif key == "display":
            if val.lower() not in {"block", "inline-block", "flex", "inline-flex", "grid"}:
                raise ValueError("Invalid display value")
            out["display"] = val.lower()
        elif key == "flexDirection":
            if val.lower() not in {"row", "column", "row-reverse", "column-reverse"}:
                raise ValueError("Invalid flex direction")
            out["flex-direction"] = val.lower()
        elif key == "justifyContent":
            if val.lower() not in {"flex-start", "center", "flex-end", "space-between", "space-around", "space-evenly"}:
                raise ValueError("Invalid justify-content")
            out["justify-content"] = val.lower()
        elif key == "alignItems":
            if val.lower() not in {"stretch", "flex-start", "center", "flex-end"}:
                raise ValueError("Invalid align-items")
            out["align-items"] = val.lower()
        elif key == "gap":
            if not re.fullmatch(r"\d+(?:\.\d+)?(?:px|rem)", val, re.I):
                raise ValueError("Invalid gap")
            out["gap"] = val.lower()
        elif key in ("width", "maxWidth", "height"):
            css_k = "max-width" if key == "maxWidth" else key
            if not _SAFE_LENGTH_RE.fullmatch(val):
                raise ValueError(f"Invalid {css_k}")
            out[css_k] = val.lower()
        elif key in ("padding", "margin"):
            if not _SAFE_SPACING_RE.fullmatch(val):
                raise ValueError(f"Invalid {key}")
            out[key] = val.lower()
        elif key == "position":
            if val.lower() not in {"static", "relative"}:
                raise ValueError("Invalid position")
            out["position"] = val.lower()
        elif key in ("left", "top"):
            if not _SAFE_OFFSET_RE.fullmatch(val):
                raise ValueError(f"Invalid {key} offset")
            out[key] = val.lower()
        elif key == "zIndex":
            if not re.fullmatch(r"-?\d{1,2}", val) or not (-10 <= int(val) <= 50):
                raise ValueError("Invalid z-index")
            out["z-index"] = str(int(val))
        elif key in ("color", "backgroundColor", "borderColor"):
            css_k = {"color": "color", "backgroundColor": "background-color", "borderColor": "border-color"}[key]
            if not _SAFE_COLOR_RE.fullmatch(val):
                raise ValueError(f"Invalid {css_k} value")
            out[css_k] = val.lower()
    return out


def ensure_node_style_anchor(source: str, filename: str, node_id: str, raw_file: str | None = None) -> tuple[str, str, str]:
    """Attach a permanent export-safe class/attribute (`st-...`) to `node_id` and return (source, css_selector, anchor_id)."""
    source, n = _resolve_node_with_aliases(source, filename, node_id, raw_file=raw_file)
    anchor = "st-" + node_id.replace("sn-", "")[:10]
    css_selector = f".{anchor}"
    raw = source.encode("utf-8")
    opening = raw[n["opening_start"]:n["opening_end"]].decode("utf-8")
    is_jsx = filename.lower().endswith((".jsx", ".tsx"))

    if f'data-el="{anchor}"' in opening:
        return source, f'[data-el="{anchor}"]', anchor

    class_attr = "className" if is_jsx else "class"
    lit_re = re.compile(r'(?<![:\[@\w.-])' + class_attr + r'\s*=\s*(["\'])(.*?)\1', re.S)
    m_lit = lit_re.search(opening)
    if m_lit:
        existing_classes = m_lit.group(2).split()
        if anchor not in existing_classes:
            new_val = (m_lit.group(2) + " " + anchor).strip()
            quote = m_lit.group(1)
            opening = opening[:m_lit.start()] + f"{class_attr}={quote}{new_val}{quote}" + opening[m_lit.end():]
    elif re.search(r'\b(?:class|className)\s*=\s*\{', opening) or re.search(r'(?::class|v-bind:class|\[class\]|class:)\s*=?', opening):
        # Dynamic class expression/binding: attach permanent `data-el` attribute without altering expression syntax
        css_selector = f'[data-el="{anchor}"]'
        pos = opening.rfind("/>") if opening.endswith("/>") else len(opening) - 1
        opening = opening[:pos] + f' data-el="{anchor}"' + opening[pos:]
    else:
        pos = opening.rfind("/>") if opening.endswith("/>") else len(opening) - 1
        opening = opening[:pos] + f' {class_attr}="{anchor}"' + opening[pos:]

    updated = (raw[:n["opening_start"]] + opening.encode("utf-8") + raw[n["opening_end"]:]).decode("utf-8")
    return updated, css_selector, anchor


def apply_node_style_to_files(files: dict[str, str], filename: str, edit: dict) -> tuple[dict[str, str], dict[str, str]]:
    """Persist responsive typography, alignment, spacing, and resize rules into project CSS + HTML/JSX."""
    if filename not in files:
        raise ValueError("The selected source file is unavailable")
    bp = str(edit.get("breakpoint") or "base").lower()
    if bp not in {"base", "tablet", "mobile"}:
        raise ValueError("Unsupported responsive breakpoint")
    updates = validate_style_updates(edit.get("styles") or {})
    if not updates:
        return {}, {}

    updated_source, selector, anchor = ensure_node_style_anchor(
        files[filename],
        filename,
        edit.get("node_id", ""),
        raw_file=edit.get("raw_file") or edit.get("file"),
    )
    changed: dict[str, str] = {}
    if updated_source != files[filename]:
        changed[filename] = updated_source

    frontend = next(
        (p.split("src/")[0] for p in files if "src/" in p and p.endswith((".jsx", ".tsx", ".vue", ".svelte", ".component.ts", ".component.html"))),
        None,
    )
    if frontend is not None:
        layout_path = frontend + "src/styles/studio-layout.css"
    else:
        html_paths = [p for p in files if p.endswith((".html", ".htm")) and not p.startswith("partials/")]
        root_html = next(
            (p for p in sorted(html_paths, key=lambda s: (s.count("/"), len(s))) if posixpath.basename(p).lower() in ("index.html", "index.htm")),
            min(html_paths, key=lambda s: (s.count("/"), len(s))) if html_paths else "",
        )
        site_prefix = posixpath.dirname(root_html)
        layout_path = (f"{site_prefix}/" if site_prefix else "") + "assets/css/studio-layout.css"
    existing_css = files.get(layout_path, "")

    # Extract existing property declarations per (block_key)
    blocks: dict[tuple[str, str], tuple[str, dict[str, str]]] = {}
    block_re = re.compile(r"/\*\s*\[node:([a-zA-Z0-9_-]+)@(base|tablet|mobile)\]\s*\*/([\s\S]*?)/\*\s*\[/node:\1@\2\]\s*\*/")
    for bm in block_re.finditer(existing_css):
        b_anchor, b_bp, b_body = bm.group(1), bm.group(2), bm.group(3)
        sel_m = re.search(r"([^{}\n]+)\{([^{}]*)\}", b_body)
        if not sel_m:
            continue
        props: dict[str, str] = {}
        for line in sel_m.group(2).split(";"):
            if ":" in line:
                pk, pv = line.split(":", 1)
                pk, pv = pk.strip().lower(), pv.strip()
                if pk and pv:
                    props[pk] = pv
        blocks[(b_anchor, b_bp)] = (sel_m.group(1).strip(), props)

    cur_sel, cur_props = blocks.get((anchor, bp), (f"html body {selector}", {}))
    for k, v in updates.items():
        if v == "":
            cur_props.pop(k, None)
            if k == "width":
                cur_props.pop("max-width", None)
                cur_props.pop("box-sizing", None)
            elif k == "background-color":
                cur_props.pop("background-image", None)
        else:
            cur_props[k] = v
            if k == "width" and v.endswith("px"):
                cur_props.setdefault("max-width", "100%")
                cur_props.setdefault("box-sizing", "border-box")
            elif k == "background-color":
                cur_props["background-image"] = "none"
    if cur_props:
        blocks[(anchor, bp)] = (f"html body {selector}", cur_props)
    else:
        blocks.pop((anchor, bp), None)

    # Collect required Google Fonts specs from all remaining rules
    font_specs: list[str] = []
    for _, (_sel, props) in blocks.items():
        ff = props.get("font-family", "")
        fname = ff.strip("'\"").split(",")[0].strip().strip("'\"")
        spec = FONT_FAMILIES.get(fname, (None, None))[1]
        if spec and spec not in font_specs:
            font_specs.append(spec)
    google_url = (
        "https://fonts.googleapis.com/css2?" + "&".join(f"family={s}" for s in font_specs) + "&display=swap"
        if font_specs else ""
    )

    css_parts = [_LAYOUT_CSS_HEADER]
    if google_url:
        css_parts.append(f'@import url("{google_url}");')
    for b_bp in ("base", "tablet", "mobile"):
        bp_blocks = [(k_anchor, val) for (k_anchor, k_bp), val in blocks.items() if k_bp == b_bp]
        inherit_rules = []
        inner_rules = []
        for k_anchor, (r_sel, r_props) in bp_blocks:
            decls = " ".join(f"{pk}: {pv};" for pk, pv in r_props.items())
            if r_props.get("color"):
                base_sel = r_sel[len("html body "):] if r_sel.startswith("html body ") else r_sel
                inherit_rules.append(
                    f":where(html) :where(body) {base_sel} :where(h1, h2, h3, h4, h5, h6, p, span, a, li, label, strong, em, small, button, input, textarea, select) {{ color: inherit; }}"
                )
            inner_rules.append(f"/* [node:{k_anchor}@{b_bp}] */\n{r_sel} {{ {decls} }}\n/* [/node:{k_anchor}@{b_bp}] */")
        if b_bp == "mobile":
            for (k_anchor, k_bp), (r_sel, r_props) in blocks.items():
                if k_bp != "base":
                    continue
                mob_props = blocks.get((k_anchor, "mobile"), (None, {}))[1]
                guard_decls: list[str] = []
                base_left = r_props.get("left", "")
                if base_left and base_left != "0px" and "left" not in mob_props:
                    guard_decls.append("left: 0px;")
                base_width = r_props.get("width", "")
                m_w = re.fullmatch(r"(\d+(?:\.\d+)?)px", base_width)
                if m_w and float(m_w.group(1)) > 320 and "width" not in mob_props:
                    guard_decls.append("width: auto; max-width: 100%;")
                if guard_decls:
                    inner_rules.append(
                        f"/* [auto-mobile-guard:{k_anchor}] */\n{r_sel} {{ {' '.join(guard_decls)} }}\n/* [/auto-mobile-guard:{k_anchor}] */"
                    )
        all_rules = inherit_rules + inner_rules
        if not all_rules:
            continue
        joined = "\n".join(all_rules)
        if b_bp == "tablet":
            css_parts.append(f"@media (max-width: 1024px) {{\n{joined}\n}}")
        elif b_bp == "mobile":
            css_parts.append(f"@media (max-width: 768px) {{\n{joined}\n}}")
        else:
            css_parts.append(joined)

    new_layout_css = "\n".join(css_parts).strip() + "\n"
    if new_layout_css != existing_css:
        changed[layout_path] = new_layout_css

    # Link stylesheet into React/Vue/Svelte/Angular entries or HTML <head> cleanly
    if frontend is not None:
        entries = [p for p in files if p.startswith(frontend + "src/") and p.rsplit("/", 1)[-1] in ("main.jsx", "main.tsx", "main.js", "main.ts", "index.jsx", "index.tsx", "index.js")]
        for entry in entries:
            entry_src = changed.get(entry, files[entry])
            if "./styles/studio-layout.css" not in entry_src:
                changed[entry] = "import './styles/studio-layout.css';\n" + entry_src
    else:
        for path in list(files):
            if not path.endswith((".html", ".htm")) or path.startswith("partials/"):
                continue
            src_html = changed.get(path, files[path])
            if "</head>" not in src_html.lower():
                continue
            href = posixpath.relpath(layout_path, posixpath.dirname(path) or ".")
            next_html = re.sub(r'\s*<link\b[^>]*id=["\']studio-google-fonts["\'][^>]*>\s*', "\n", src_html, flags=re.I)
            if google_url:
                gf_tag = f'  <link id="studio-google-fonts" rel="stylesheet" href="{google_url}">\n'
                next_html = re.sub(r"</head>", gf_tag + "</head>", next_html, count=1, flags=re.I)
            if f'href="{href}"' not in next_html:
                next_html = re.sub(r"</head>", f'  <link rel="stylesheet" href="{href}">\n</head>', next_html, count=1, flags=re.I)
            if next_html != files[path]:
                changed[path] = next_html

    return changed, cur_props


def apply_node_edit(source: str, filename: str, edit: dict) -> str:
    """Reject ambiguous/stale IDs; never fall back to text replacement."""
    operation = edit.get("operation", "text")
    raw_file = edit.get("raw_file") or edit.get("file")
    if operation == "reorder":
        return _reorder_node(source, filename, edit)
    source, n = _resolve_node_with_aliases(source, filename, edit.get("node_id", ""), raw_file=raw_file)
    raw = source.encode()
    if operation == "delete":
        return (raw[:n["start"]] + raw[n["end"]:]).decode()
    if operation == "style":
        updated_src, _, _ = ensure_node_style_anchor(source, filename, n["id"], raw_file=raw_file)
        return updated_src
    value = str(edit.get("value", ""))
    if operation == "text":
        if not n["text_editable"]:
            raise ValueError("This node contains a dynamic expression. Edit its source instead.")
        escaped = html.escape(value, quote=False)
        if filename.endswith((".jsx", ".tsx")):
            escaped = escaped.replace("{", "&#123;").replace("}", "&#125;")
        spans = n["text_spans"] or [(n["inner_start"], n["inner_start"])]
        for i in range(len(spans) - 1, -1, -1):
            a, b = spans[i]
            raw = raw[:a] + (escaped.encode() if i == 0 else b"") + raw[b:]
        return raw.decode()
    if operation not in ("href", "src", "alt"):
        raise ValueError("Unsupported node operation")
    if operation in ("href", "src") and re.match(r"\s*(?:javascript|vbscript|data):", value, re.I):
        raise ValueError("Unsupported link or image URL")
    opening = raw[n["opening_start"]:n["opening_end"]].decode()
    pattern = re.compile(r'''\b''' + operation + r'''\s*=\s*(["']).*?\1''', re.S)
    replacement = f'{operation}="{html.escape(value, quote=True)}"'
    if pattern.search(opening):
        opening = pattern.sub(lambda m: replacement, opening, count=1)
    else:
        if re.search(r"\b" + operation + r"\s*=", opening):
            raise ValueError("This attribute is dynamic. Edit its source instead.")
        pos = opening.rfind("/>") if opening.endswith("/>") else len(opening) - 1
        opening = opening[:pos] + " " + replacement + opening[pos:]
    return (raw[:n["opening_start"]] + opening.encode() + raw[n["opening_end"]:]).decode()
