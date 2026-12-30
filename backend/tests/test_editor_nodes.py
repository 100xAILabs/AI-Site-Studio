import pytest
from app.services.editor_nodes import source_nodes, normalize_nodes, apply_node_edit, strip_editor_attributes


@pytest.mark.parametrize("name,source", [
    ("index.html", '<section><a href="/a">Learn <span>More</span></a><a href="/b">Learn More</a></section>'),
    ("src/App.tsx", 'export default function App(){return <section><a href="/a">Learn <span>More</span></a><a href="/b">Learn More</a></section>}'),
])
def test_duplicate_nested_labels_target_only_selected_node(name, source):
    nodes = [n for n in source_nodes(source, name) if n["tag"] == "a"]
    assert len(nodes) == 2 and nodes[0]["id"] != nodes[1]["id"]
    changed = apply_node_edit(source, name, {"node_id": nodes[0]["id"], "value": "Read story"})
    result = [n for n in source_nodes(changed, name) if n["tag"] == "a"]
    assert [n["text"] for n in result] == ["Read story", "Learn More"]
    assert [n["id"] for n in result] == [n["id"] for n in nodes]
    assert "<span" in changed
    cleared = apply_node_edit(changed, name, {"node_id": nodes[0]["id"], "value": ""})
    assert [n["text"] for n in source_nodes(cleared, name) if n["tag"] == "a"] == ["", "Learn More"]
    deleted = apply_node_edit(changed, name, {"node_id": nodes[0]["id"], "operation": "delete"})
    remaining = [n for n in source_nodes(deleted, name) if n["tag"] == "a"]
    assert remaining[0]["id"] == nodes[1]["id"]
    assert "data-studio-" not in strip_editor_attributes(deleted)


def test_jsx_dynamic_content_rejected_and_literal_braces_escaped():
    src = 'const App=()=> <div><p>{user.name}</p><button>Save</button></div>'
    nodes = source_nodes(src, "App.jsx")
    with pytest.raises(ValueError, match="dynamic"):
        apply_node_edit(src, "App.jsx", {"node_id": next(n["id"] for n in nodes if n["tag"] == "p"), "value": "Oops"})
    result = apply_node_edit(src, "App.jsx", {"node_id": next(n["id"] for n in nodes if n["tag"] == "button"), "value": "{safe}"})
    assert "&#123;safe&#125;" in result


def test_normalization_is_idempotent_and_does_not_touch_script_strings():
    source = '<html><script>const x="<p>Example</p>";</script><body><p>Hello</p></body></html>'
    normalized = normalize_nodes(source, "index.html")
    assert normalize_nodes(normalized, "index.html") == normalized
    assert 'const x="<p>Example</p>"' in normalized
    assert strip_editor_attributes(normalized) == source


def test_style_typography_alignment_resize_and_breakpoints_for_html_and_jsx():
    from app.services.editor_nodes import apply_node_style_to_files

    html_files = {
        "index.html": "<html><head></head><body><section><h1 class=\"hero-title\">Welcome</h1></section></body></html>"
    }
    h1_html = next(n for n in source_nodes(html_files["index.html"], "index.html") if n["tag"] == "h1")
    changed_base, _ = apply_node_style_to_files(
        html_files,
        "index.html",
        {
            "node_id": h1_html["id"],
            "operation": "style",
            "breakpoint": "base",
            "styles": {"fontFamily": "Playfair Display", "fontSize": "48px", "textAlign": "center", "width": "640px"},
        },
    )
    merged_html = {**html_files, **changed_base}
    changed_mob, _ = apply_node_style_to_files(
        merged_html,
        "index.html",
        {"node_id": h1_html["id"], "operation": "style", "breakpoint": "mobile", "styles": {"fontSize": "28px"}},
    )
    final_html = {**merged_html, **changed_mob}
    css = final_html["assets/css/studio-layout.css"]
    assert "Playfair Display" in css
    assert "fonts.googleapis.com/css2?family=Playfair+Display" in css
    assert "font-size: 48px;" in css and "text-align: center;" in css
    assert "width: 640px; max-width: 100%; box-sizing: border-box;" in css
    assert "@media (max-width: 768px)" in css and "font-size: 28px;" in css
    assert "!important" not in css
    cleaned_html = strip_editor_attributes(final_html["index.html"])
    assert "data-studio-" not in cleaned_html
    assert "st-" in cleaned_html and "studio-layout.css" in cleaned_html and "studio-google-fonts" in cleaned_html

    # Dynamic JSX className={expr} uses permanent export-safe data-el anchor instead of breaking JS expression
    react_files = {
        "frontend/src/main.tsx": 'import App from "./App";\n',
        "frontend/src/App.tsx": 'export default function App({ active }){return <main><h2 className={active ? "a" : "b"}>Title</h2></main>}',
    }
    h2_jsx = next(n for n in source_nodes(react_files["frontend/src/App.tsx"], "frontend/src/App.tsx") if n["tag"] == "h2")
    changed_react, _ = apply_node_style_to_files(
        react_files,
        "frontend/src/App.tsx",
        {"node_id": h2_jsx["id"], "operation": "style", "styles": {"fontFamily": "Poppins", "fontSize": "36px", "justifyContent": "center"}},
    )
    assert 'className={active ? "a" : "b"}' in changed_react["frontend/src/App.tsx"]
    assert 'data-el="st-' in strip_editor_attributes(changed_react["frontend/src/App.tsx"])
    assert "import './styles/studio-layout.css';" in changed_react["frontend/src/main.tsx"]
    assert "Poppins" in changed_react["frontend/src/styles/studio-layout.css"]


def test_position_drag_offsets_validate_and_reset_cleanly():
    from app.services.editor_nodes import apply_node_style_to_files

    files = {"index.html": '<html><head></head><body><section><div class="hero-media"><img src="assets/hero.jpg" alt="Hero" /></div></section></body></html>'}
    norm = normalize_nodes(files["index.html"], "index.html")
    assert normalize_nodes(norm, "index.html") == norm
    assert strip_editor_attributes(norm) == files["index.html"]
    img_nodes = [n for n in source_nodes(norm, "index.html") if n["tag"] == "img"]
    assert len(img_nodes) == 1
    img = img_nodes[0]
    moved, props = apply_node_style_to_files(
        files,
        "index.html",
        {"node_id": img["id"], "operation": "style", "breakpoint": "base", "styles": {"position": "relative", "left": "48px", "top": "-16px"}},
    )
    assert props["position"] == "relative"
    assert props["left"] == "48px" and props["top"] == "-16px"
    css = moved["assets/css/studio-layout.css"]
    assert "position: relative; left: 48px; top: -16px;" in css

    reset, reset_props = apply_node_style_to_files(
        {**files, **moved},
        "index.html",
        {"node_id": img["id"], "operation": "style", "breakpoint": "base", "styles": {"position": "", "left": "", "top": ""}},
    )
    assert reset_props == {}
    assert "left: 48px" not in reset["assets/css/studio-layout.css"]

    with pytest.raises(ValueError, match="Unsafe CSS|Invalid"):
        apply_node_style_to_files(
            files,
            "index.html",
            {"node_id": img["id"], "operation": "style", "styles": {"position": "fixed", "left": "10px"}},
        )


def test_nested_wrapper_folder_alias_resolution_and_layout_css_path():
    from app.services.editor_nodes import apply_node_style_to_files

    files = {
        "GrowMark/index.html": '<html><head></head><body><section><img src="img/hero.jpg" alt="Hero" /><h1>Grow Business</h1></section></body></html>'
    }
    # Simulate serve_live_preview flattening GrowMark/ -> index.html when stamping node_id
    flattened_img = next(n for n in source_nodes(files["GrowMark/index.html"], "index.html") if n["tag"] == "img")
    changed, props = apply_node_style_to_files(
        files,
        "GrowMark/index.html",
        {
            "file": "index.html",
            "raw_file": "index.html",
            "node_id": flattened_img["id"],
            "operation": "style",
            "styles": {"position": "relative", "left": "24px", "top": "12px"},
        },
    )
    assert props == {"position": "relative", "left": "24px", "top": "12px"}
    assert "GrowMark/assets/css/studio-layout.css" in changed
    assert 'href="assets/css/studio-layout.css"' in changed["GrowMark/index.html"]
    assert "../assets/css/studio-layout.css" not in changed["GrowMark/index.html"]

    # Subsequent text/delete edit using same flattened id works cleanly
    flattened_h1 = next(n for n in source_nodes(files["GrowMark/index.html"], "index.html") if n["tag"] == "h1")
    edited_html = apply_node_edit(files["GrowMark/index.html"], "GrowMark/index.html", {"file": "index.html", "raw_file": "index.html", "node_id": flattened_h1["id"], "value": "Updated Grow"})
    assert "Updated Grow" in edited_html


def test_per_element_and_box_colors_and_reset_in_studio_layout():
    from app.services.editor_nodes import apply_node_style_to_files

    files = {"index.html": '<html><head></head><body><section><div class="hub-card"><span>GLOBAL</span></div></section></body></html>'}
    span = next(n for n in source_nodes(files["index.html"], "index.html") if n["tag"] == "span")
    box = next(n for n in source_nodes(files["index.html"], "index.html") if n["tag"] == "div")
    c1, props1 = apply_node_style_to_files(
        files,
        "index.html",
        {"node_id": span["id"], "operation": "style", "styles": {"color": "#f8fafc"}},
    )
    assert props1 == {"color": "#f8fafc"}
    c2, props2 = apply_node_style_to_files(
        {**files, **c1},
        "index.html",
        {"node_id": box["id"], "operation": "style", "styles": {"backgroundColor": "#1e293b", "borderColor": "#6366f1"}},
    )
    assert props2["background-color"] == "#1e293b"
    assert props2["background-image"] == "none"
    assert props2["border-color"] == "#6366f1"
    css = c2["assets/css/studio-layout.css"]
    assert css.count("color: #f8fafc;") == 1
    assert "background-color: #1e293b; background-image: none; border-color: #6366f1;" in css

    with pytest.raises(ValueError, match="Unsafe CSS|Invalid"):
        apply_node_style_to_files(files, "index.html", {"node_id": span["id"], "operation": "style", "styles": {"color": "red;background:url(x)"}})


def test_reorder_siblings_up_down_and_drag_drop_for_html_and_jsx():
    html_src = "<section><p>First</p><p>Second</p><p>Third</p></section>"
    ps = [n for n in source_nodes(html_src, "index.html") if n["tag"] == "p"]
    moved_down = apply_node_edit(html_src, "index.html", {"node_id": ps[0]["id"], "operation": "reorder", "direction": "down"})
    assert [n["text"] for n in source_nodes(moved_down, "index.html") if n["tag"] == "p"] == ["Second", "First", "Third"]

    # Drag Third before Second
    ps2 = [n for n in source_nodes(moved_down, "index.html") if n["tag"] == "p"]
    dragged = apply_node_edit(moved_down, "index.html", {"node_id": ps2[2]["id"], "operation": "reorder", "target_node_id": ps2[0]["id"], "position": "before"})
    assert [n["text"] for n in source_nodes(dragged, "index.html") if n["tag"] == "p"] == ["Third", "Second", "First"]

    # Guard moving across dynamic JSX expression
    jsx_dynamic = 'export default ()=> <div><span>A</span>{cond && <b/>}<span>B</span></div>'
    spans = [n for n in source_nodes(jsx_dynamic, "App.tsx") if n["tag"] == "span"]
    with pytest.raises(ValueError, match="dynamic"):
        apply_node_edit(jsx_dynamic, "App.tsx", {"node_id": spans[1]["id"], "operation": "reorder", "direction": "up"})


def test_vue_svelte_angular_normalization_and_dynamic_guards():
    from app.services.editor_nodes import apply_node_style_to_files

    vue_src = (
        '<template><div :class="{ active: ok }"><h1>{{ title }}</h1><p>Static Copy</p></div></template>\n'
        '<script setup>const msg = "<p>ignored</p>";</script>'
    )
    vue_nodes = source_nodes(vue_src, "src/App.vue")
    assert [n["tag"] for n in vue_nodes] == ["div", "h1", "p"]
    h1_vue = next(n for n in vue_nodes if n["tag"] == "h1")
    p_vue = next(n for n in vue_nodes if n["tag"] == "p")
    assert h1_vue["text_editable"] is False
    assert p_vue["text_editable"] is True

    norm_vue = normalize_nodes(vue_src, "src/App.vue")
    assert normalize_nodes(norm_vue, "src/App.vue") == norm_vue
    assert 'data-studio-dynamic="1"' in norm_vue
    assert '<p>ignored</p>' in norm_vue
    assert strip_editor_attributes(norm_vue) == vue_src

    changed_vue = apply_node_edit(vue_src, "src/App.vue", {"node_id": p_vue["id"], "value": "Updated Vue Copy"})
    assert "Updated Vue Copy" in changed_vue
    with pytest.raises(ValueError, match="dynamic"):
        apply_node_edit(vue_src, "src/App.vue", {"node_id": h1_vue["id"], "value": "Nope"})

    div_vue = next(n for n in vue_nodes if n["tag"] == "div")
    styled_vue, _ = apply_node_style_to_files(
        {"src/App.vue": vue_src, "src/main.js": "import { createApp } from 'vue';\n"},
        "src/App.vue",
        {"node_id": div_vue["id"], "operation": "style", "styles": {"padding": "24px"}},
    )
    assert ':class="{ active: ok }"' in styled_vue["src/App.vue"]
    assert 'data-el="st-' in styled_vue["src/App.vue"]
    assert "import './styles/studio-layout.css';" in styled_vue["src/main.js"]
    assert "padding: 24px;" in styled_vue["src/styles/studio-layout.css"]

    svelte_src = "<section><h2>{heading}</h2><button>Launch</button></section>"
    sv_nodes = source_nodes(svelte_src, "src/App.svelte")
    assert next(n for n in sv_nodes if n["tag"] == "h2")["text_editable"] is False
    sv_btn = next(n for n in sv_nodes if n["tag"] == "button")
    assert sv_btn["text_editable"] is True
    assert "Go!" in apply_node_edit(svelte_src, "src/App.svelte", {"node_id": sv_btn["id"], "value": "Go!"})

    ng_src = '<section><div [class]="cardClass"><p>Static Angular</p><span>{{ count }}</span></div></section>'
    ng_nodes = source_nodes(ng_src, "src/app/app.component.html")
    assert next(n for n in ng_nodes if n["tag"] == "span")["text_editable"] is False
    assert next(n for n in ng_nodes if n["tag"] == "p")["text_editable"] is True


def test_canvas_inspector_responsive_toolbar_and_refresh():
    from app.services.editor_canvas import INSPECTOR_JS
    from app.services.editor_nodes import apply_node_style_to_files

    assert "flex-wrap:wrap;" in INSPECTOR_JS
    assert "STUDIO_NODE_REFRESH" in INSPECTOR_JS
    assert "STUDIO_SET_BREAKPOINT" in INSPECTOR_JS
    assert "commitLiveRule" in INSPECTOR_JS
    assert "abRect = actionBar.getBoundingClientRect()" in INSPECTOR_JS

    # Desktop horizontal drag offset & wide px width (>320px) reset automatically on mobile unless overridden
    files = {"index.html": '<html><head></head><body><section><div class="hero-card">Hello</div></section></body></html>'}
    box = next(n for n in source_nodes(files["index.html"], "index.html") if n["tag"] == "div")
    moved, _ = apply_node_style_to_files(
        files,
        "index.html",
        {"node_id": box["id"], "operation": "style", "breakpoint": "base", "styles": {"position": "relative", "left": "96px", "top": "12px", "width": "604px"}},
    )
    css = moved["assets/css/studio-layout.css"]
    assert "left: 96px;" in css
    assert "@media (max-width: 768px)" in css
    assert "/* [auto-mobile-guard:" in css
    assert "left: 0px;" in css
    assert "width: auto; max-width: 100%;" in css

    # Explicit mobile left + width overrides replace auto-mobile-guard
    mob_override, _ = apply_node_style_to_files(
        {**files, **moved},
        "index.html",
        {"node_id": box["id"], "operation": "style", "breakpoint": "mobile", "styles": {"left": "12px", "width": "280px"}},
    )
    mob_css = mob_override["assets/css/studio-layout.css"]
    assert "/* [auto-mobile-guard:" not in mob_css
    assert "left: 12px;" in mob_css and "width: 280px;" in mob_css


def test_canvas_dual_color_popovers_form_select_safety_and_container_text_inherit():
    from app.services.editor_canvas import INSPECTOR_JS
    from app.services.editor_nodes import apply_node_style_to_files

    # Toolbar exposes Text (A), Fill, and Border popovers + CSS isolation + select dropdown safety
    for token in (
        'data-act="pick-color"',
        'data-act="pick-bg"',
        'data-act="pick-border"',
        "studio-overlay-reset",
        "[data-studio-overlay] button",
        "openColorPopover",
        "select option,select optgroup",
    ):
        assert token in INSPECTOR_JS

    # Container div holding form controls propagates text color safely while letting child color override
    form_html = (
        '<html><head></head><body><section>'
        '<div class="form-group">'
        '<label for="cat" class="form-label">Inquiry Category</label>'
        '<select id="cat" class="form-select"><option>General Inquiry</option></select>'
        "</div></section></body></html>"
    )
    nodes = source_nodes(form_html, "contact.html")
    group_div = next(n for n in nodes if n["tag"] == "div")
    lbl_node = next(n for n in nodes if n["tag"] == "label")
    sel_node = next(n for n in nodes if n["tag"] == "select")
    assert lbl_node["text_editable"] is True
    assert sel_node["text_editable"] is False

    res1, _ = apply_node_style_to_files(
        {"contact.html": form_html},
        "contact.html",
        {"node_id": group_div["id"], "operation": "style", "styles": {"color": "#111827", "backgroundColor": "#f8fafc"}},
    )
    res2, _ = apply_node_style_to_files(
        {**{"contact.html": form_html}, **res1},
        "contact.html",
        {"node_id": sel_node["id"], "operation": "style", "styles": {"color": "#4f46e5", "backgroundColor": "#ffffff", "borderColor": "#cbd5e1"}},
    )
    css = res2["assets/css/studio-layout.css"]
    inherit_idx = css.index(":where(html) :where(body)")
    child_idx = css.index("color: #4f46e5;")
    assert inherit_idx < child_idx
    assert "color: inherit;" in css
    assert "background-color: #ffffff; background-image: none; border-color: #cbd5e1;" in css




