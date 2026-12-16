"""Narrow, repeatable presentation edits shared by the exported site and preview."""
import re
from pathlib import PurePosixPath

_STYLE = re.compile(r'<style id="studio-edit-(buttons|theme|background)">(.*?)</style>', re.S)
_APPLIED_THEME_STYLE = re.compile(r'<style\b[^>]*id=["\']studio-applied-theme-style["\'][^>]*>(.*?)</style>', re.S | re.I)
_COLORS = {
    "royal dark red": "#7f1d1d", "dark red": "#8b0000", "crimson": "#991b1b", "maroon": "#800000",
    "royal blue": "#1d4ed8", "dark blue": "#1e3a8a", "navy": "#1e3a8a",
    "dark green": "#14532d", "forest green": "#166534", "emerald": "#059669",
    "royal purple": "#6d28d9", "dark purple": "#4c1d95", "indigo": "#4f46e5", "violet": "#7c3aed",
    "burnt orange": "#c2410c", "dark orange": "#c2410c", "gold": "#d97706", "amber": "#d97706",
    "rose": "#e11d48", "pink": "#db2777", "teal": "#0d9488", "cyan": "#0891b2",
    "charcoal": "#18181b", "slate": "#334155",
    "black": "#000000", "white": "#ffffff", "blue": "#0000ff", "red": "#ff0000",
    "green": "#008000", "purple": "#800080", "orange": "#ffa500", "yellow": "#ffff00",
}
_COLOR_PATTERN = "|".join(re.escape(k) for k in sorted(_COLORS, key=len, reverse=True))
_BUTTONS = """html body :is(button, [role="button"], input[type="submit"], input[type="button"],
.btn, .button, .btn-primary, .btn-secondary, .primary-btn, .nav-cta, .hero-cta, .cta,
a[class*="btn-"], a[class*="button"], a[class*="rounded"][class*="bg-"],
a[class*="rounded"][class*="border"][class*="px-"],
[class*="bg-blue-"]:not(body):not(html), [class*="bg-indigo-"]:not(body):not(html))"""
_DARK = """
html:root { color-scheme: dark; --bg:#101114 !important; --surface:#1c1d22 !important;
 --color-bg:#101114 !important; --color-surface:#1c1d22 !important; --color-text:#fafafa !important; }
html:root, html body, html body :is(:where(#root,#app),main,section,header,footer,nav,article,aside,
 .card,.panel,dialog,input,textarea,select,.bg-white,.bg-gray-50,.bg-slate-50,.bg-neutral-50,.bg-zinc-50) {
 background-color:#101114 !important; color:#fafafa !important; border-color:#45464c !important;
}
html body :is(.card,.panel,article,input,textarea,select,dialog) { background-color:#1c1d22 !important; }
html body :is(h1,h2,h3,h4,h5,h6,p,li,label,small,a,strong,[class*="text-gray-"],[class*="text-slate-"]) {
 color:#f4f4f5 !important;
}
html body :is(button,.btn,[role="button"],input[type="submit"]) { outline:1px solid #73737a; }
"""

def preview_styles(html: str) -> str:
    """Framework preview runners build their own document and discard index.html."""
    chunks = [css for _, css in _STYLE.findall(html or "")]
    chunks.extend(css for css in _APPLIED_THEME_STYLE.findall(html or ""))
    return "\n".join(filter(None, chunks))


def edit_styles(files: dict[str, str], prompt: str, active_page: str | None):
    """Return None for general AI requests, or (changed paths, explanation)."""
    q = re.sub(r"\bbalck\b", "black", prompt.lower()).strip()
    colors = re.findall(rf"#[a-f0-9]{{6}}\b|#[a-f0-9]{{3}}\b|\b(?:{_COLOR_PATTERN})\b", q)
    dark = bool(re.search(r"\bdark\s*(?:theme|mode)\b", q))
    buttons = bool(re.search(r"\b(?:buttons?|ctas?)\b", q))
    background = bool(re.search(r"\bbackground\b", q)) and not buttons
    theme_color = bool(re.search(r"\b(?:color\s+theme|theme\s+colou?r|accent\s+colou?r|brand\s+colou?r|theme)\b", q)) and bool(colors) and not buttons and not background
    if colors and re.search(r"\b(?:colou?r|it|this|that)\b", q) and not buttons and not dark and not theme_color and not background:
        if not re.search(r"\b(?:background|header|text|heading|footer|link|brand|title|navbar|border|logo|icon|theme|font|card)\b", q):
            return set(), "Which part should change? Try “Make all buttons black” or “Apply a dark theme”."
    if not (dark or theme_color or ((buttons or background) and colors)) or (buttons and not colors):
        return None
    # Do not silently drop extra instructions or apply specific component edits site-wide.
    rest = re.sub(r"#[a-f0-9]{3,6}\b", "", q)
    rest = re.sub(rf"\b(?:{_COLOR_PATTERN})\b", "", rest)
    allowed = set("hey please change set make turn apply use give switch update i want my our a an in on across to into and with as for this the all every pages page template templates website site whole entire globally global everywhere current buttons button cta ctas color colors colour colours background dark theme mode palette scheme accent brand".split())
    if set(re.findall(r"\w+", rest)) - allowed or len(colors) > 1:
        return None
    if dark and colors and not (buttons or background or theme_color):
        return None
    paths = [name for name in files if name.lower().endswith((".html", ".htm"))
             and PurePosixPath(name).name.lower() != "watermark-license.html"
             and not set(PurePosixPath(name).parts) & {"backend", "dist", "build", "node_modules", "vendor"}]
    framework = any(name.endswith((".jsx", ".tsx", ".vue", ".svelte", ".component.ts")) for name in files)
    if framework:
        paths = [name for name in paths if PurePosixPath(name).name.lower() in ("index.html", "index.htm")]
    if "this page" in q or "current page" in q:
        paths = [name for name in paths if not framework and PurePosixPath(name).name == PurePosixPath(active_page or "index.html").name]
        if len(paths) != 1:
            return set(), "I couldn't isolate this page. Specify all pages or name the component."
    if not paths:
        return set(), "No editable page entry was found. No files changed."

    rules = {}
    if dark:
        rules["theme"] = _DARK
    if (buttons or background or theme_color) and colors:
        color = _COLORS.get(colors[0], colors[0])
        if len(color) == 4:
            color = "#" + "".join(c * 2 for c in color[1:])
        channels = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
        luminance = sum(w * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
                        for w, v in zip((.2126, .7152, .0722), channels))
        ink = "#000000" if luminance > .179 else "#ffffff"
        if theme_color:
            rgb_vals = [int(color[i:i+2], 16) for i in (1, 3, 5)]
            hover_c = "#" + "".join(f"{max(0, int(v * 0.78)):02x}" for v in rgb_vals)
            tint_bg = f"rgba({rgb_vals[0]}, {rgb_vals[1]}, {rgb_vals[2]}, 0.14)"
            rules["theme"] = (
                f"html:root, :root, body {{ --c-primary:{color} !important; --c-primary-hover:{hover_c} !important; "
                f"--color-primary:{color} !important; --color-primary-dark:{hover_c} !important; --color-primary-hover:{hover_c} !important; "
                f"--primary:{color} !important; --primary-color:{color} !important; --accent:{color} !important; "
                f"--accent-color:{color} !important; --theme-color:{color} !important; --brand:{color} !important; "
                f"--brand-color:{color} !important; --cta-bg:{color} !important; --grad:linear-gradient(135deg,{color} 0%,{hover_c} 100%) !important; }}\n"
                f"{_BUTTONS} {{ background:{color} !important; background-color:{color} !important; border-color:{color} !important; color:{ink} !important; }}\n"
                f"{_BUTTONS}:hover {{ background:{hover_c} !important; background-color:{hover_c} !important; border-color:{hover_c} !important; }}\n"
                f"{_BUTTONS} :is(span,strong,small,svg) {{ color:{ink} !important; }}\n"
                f"html body :is(.text-primary,[class*=\"text-primary\"],[class*=\"text-blue-\"],[class*=\"text-indigo-\"],.brand-text,.accent-text,.nav-links a:hover) {{ color:{color} !important; }}\n"
                f"html body :is([class*=\"border-primary\"],[class*=\"border-blue-\"],[class*=\"border-indigo-\"]) {{ border-color:{color} !important; }}\n"
                f"html body :is(.bg-blue-50,.bg-indigo-50,.badge,[class*=\"bg-blue-500/10\"],[class*=\"bg-indigo-500/10\"]) {{ background-color:{tint_bg} !important; border-color:{color} !important; }}"
            )
        elif background:
            surface = "#141418" if luminance <= 0.179 else "#ffffff"
            border_c = "#2e2e36" if luminance <= 0.179 else "#d4d4d8"
            muted_ink = "#e4e4e7" if luminance <= 0.179 else "#27272a"
            rules["background"] = (
                f"html:root {{ color-scheme: {'dark' if luminance <= 0.179 else 'light'}; --bg:{color} !important; --surface:{surface} !important; "
                f"--color-bg:{color} !important; --color-background:{color} !important; --color-surface:{surface} !important; --color-text:{ink} !important; }}\n"
                f"html:root, html body, html body :is(#root,#app,main,section,header,footer,nav,article,aside,"
                f".bg-white,.bg-gray-50,.bg-slate-50,.bg-neutral-50,.bg-zinc-50,.bg-stone-50,"
                f"[class*=\"bg-[#\"]:not(button):not(.btn):not(a):not([role=\"button\"]), "
                f"[class*=\"bg-amber-50\"]:not(button):not(a), [class*=\"bg-orange-50\"]:not(button):not(a), [class*=\"bg-rose-50\"]:not(button):not(a)) "
                f"{{ background-color:{color} !important; background-image:none !important; color:{ink} !important; border-color:{border_c} !important; }}\n"
                f"html body :is(.card,.panel,input,textarea,select,dialog) "
                f"{{ background-color:{surface} !important; color:{ink} !important; border-color:{border_c} !important; }}\n"
                f"html body :is(h1,h2,h3,h4,h5,h6,p,li,label,small,a:not(.btn):not([class*=\"bg-\"]),strong,span:not(button span):not(a[class*=\"bg-\"] span),[class*=\"text-gray-\"],[class*=\"text-slate-\"],[class*=\"text-zinc-\"]) "
                f"{{ color:{muted_ink} !important; }}"
            )
        else:
            rules["buttons"] = (
                f"{_BUTTONS} {{ background:{color} !important; border-color:{color} !important; color:{ink} !important; }}\n"
                f"{_BUTTONS} :is(span,strong,small,svg) {{ color:{ink} !important; }}"
            )
    changed = set()
    for path in paths:
        original = files[path]
        if not re.search(r"</head\s*>", original, re.I):
            return set(), "A page is missing its document head. No files changed."
        styles = dict(_STYLE.findall(original))
        styles.update(rules)
        tags = "".join(f'<style id="studio-edit-{key}">{styles[key]}</style>'
                       for key in ("theme", "background", "buttons") if key in styles)
        result = re.sub(r"</head\s*>", lambda m: tags + m[0], _STYLE.sub("", original), count=1, flags=re.I)
        if result != original:
            changed.add(path)
            files[path] = result
    if not changed:
        return set(), "These styles are already saved. No files changed."
    details = ["dark theme"] if dark else []
    if colors:
        if theme_color:
            details.append(f"color theme {color}")
        else:
            details.append(f"button background {color}" if buttons else f"page background {color}")
    scope = "the shared app" if framework else f"{len(paths)} page(s)"
    return changed, f"Saved {' and '.join(details)} for {scope} in your private draft."
