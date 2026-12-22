"""Deterministic shared default Navbar (header + mobile drawer) and Footer shell.

Generates one canonical, contrast-safe, scoped shell BEFORE page agents run:
- partials/navbar.html
- partials/footer.html
- assets/css/shell.css
- assets/js/shell.js

Page-generating agents receive a concise SHARED SHELL CONTRACT prompt and only
need to generate <main> content (with optional <!-- SITE_STUDIO_NAVBAR --> and
<!-- SITE_STUDIO_FOOTER --> markers). At compile time, this module injects the
shell into every HTML page using an HTML parser (never brittle regex) so:
- colors and contrast always stay readable inside both light and dark themes,
- @media breakpoints stay intact across every page,
- mobile drawers (<aside>) are always present and wired to the hamburger button,
- active-page classes never duplicate attributes or break CTA buttons,
- missing logo files automatically fall back to a clean inline SVG mark + wordmark.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import html as _html
from html.parser import HTMLParser
import posixpath
import re
from typing import Any
from urllib.parse import urlsplit

NAVBAR_MARKER = "<!-- SITE_STUDIO_NAVBAR -->"
FOOTER_MARKER = "<!-- SITE_STUDIO_FOOTER -->"
SHELL_CSS_PATH = "assets/css/shell.css"
SHELL_JS_PATH = "assets/js/shell.js"
NAVBAR_PARTIAL_PATH = "partials/navbar.html"
FOOTER_PARTIAL_PATH = "partials/footer.html"
SHELL_HEADER_HEIGHT = "74px"

SHELL_CSS_TAG_ID = "studio-shared-shell-css"
SHELL_JS_TAG_ID = "studio-shared-shell-js"

_PLACEHOLDER_PATTERNS = (
    "studio.local",
    "example.com",
    "example.org",
    "serenity avenue",
    "luxury district",
    "555-839-2000",
    "(555) 839-2000",
    "5558392000",
    "lorem ipsum",
)


@dataclass
class SharedShellBundle:
    """Canonical shared shell assets and rendered metadata for a generated site."""

    brand_name: str
    pages: list[dict[str, str]]
    is_single_page: bool
    tokens: dict[str, str]
    shell_css: str
    shell_js: str
    navbar_partial: str
    footer_partial: str
    cta_label: str = ""
    cta_href: str = ""
    logo_path: str = ""
    logo_alt: str = ""
    tagline: str = ""
    address: str = ""
    phone: str = ""
    email: str = ""
    copyright_text: str = ""
    options: dict[str, bool] = field(default_factory=dict)
    extra_files: dict[str, str] = field(default_factory=dict)

    def as_files(self) -> dict[str, str]:
        return {
            NAVBAR_PARTIAL_PATH: self.navbar_partial,
            FOOTER_PARTIAL_PATH: self.footer_partial,
            SHELL_CSS_PATH: self.shell_css,
            SHELL_JS_PATH: self.shell_js,
            **self.extra_files,
        }


# ---------------------------------------------------------------------------
# Color & WCAG contrast helpers
# ---------------------------------------------------------------------------

def _normalize_hex(value: str | None, fallback: str) -> str:
    raw = str(value or "").strip()
    if not raw.startswith("#"):
        return fallback
    body = raw[1:]
    if len(body) == 3 and all(c in "0123456789abcdefABCDEF" for c in body):
        return "#" + "".join(c * 2 for c in body).upper()
    if len(body) in (6, 8) and all(c in "0123456789abcdefABCDEF" for c in body):
        return "#" + body[:6].upper()
    return fallback


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    norm = _normalize_hex(hex_color, "#0F172A").lstrip("#")
    return int(norm[0:2], 16), int(norm[2:4], 16), int(norm[4:6], 16)


def _rgba(hex_color: str, alpha: float) -> str:
    r, g, b = _hex_to_rgb(hex_color)
    return f"rgba({r}, {g}, {b}, {alpha:.2f})"


def _relative_luminance(hex_color: str) -> float:
    r, g, b = (c / 255.0 for c in _hex_to_rgb(hex_color))

    def _lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast_ratio(color_a: str, color_b: str) -> float:
    la, lb = sorted((_relative_luminance(color_a), _relative_luminance(color_b)))
    return (lb + 0.05) / (la + 0.05)


def _best_fg(bg_hex: str, light: str = "#F8FAFC", dark: str = "#0F172A") -> str:
    return dark if contrast_ratio(dark, bg_hex) >= contrast_ratio(light, bg_hex) else light


def _is_light_color(hex_color: str) -> bool:
    return _best_fg(hex_color) == "#0F172A"


def _darken_hex(hex_color: str, factor: float = 0.82) -> str:
    r, g, b = _hex_to_rgb(hex_color)
    return f"#{max(0, int(r * factor)):02X}{max(0, int(g * factor)):02X}{max(0, int(b * factor)):02X}"


def _mix_hex(hex_a: str, hex_b: str, weight_b: float = 0.5) -> str:
    ra, ga, ba = _hex_to_rgb(hex_a)
    rb, gb, bb = _hex_to_rgb(hex_b)
    w = max(0.0, min(1.0, weight_b))
    r = int(ra * (1 - w) + rb * w)
    g = int(ga * (1 - w) + gb * w)
    b = int(ba * (1 - w) + bb * w)
    return f"#{r:02X}{g:02X}{b:02X}"


def derive_shell_tokens(design_system: dict[str, Any] | None = None) -> dict[str, str]:
    """Derive contrast-safe header, mobile drawer, and footer CSS tokens."""
    ds = design_system if isinstance(design_system, dict) else {}
    aesthetic = str(ds.get("aesthetic_direction") or "").lower()
    raw_bg = ds.get("background")
    default_bg = "#0B0D13" if "dark" in aesthetic else "#FFFFFF"
    canvas = _normalize_hex(raw_bg, default_bg)
    canvas_is_light = _is_light_color(canvas)

    primary = _normalize_hex(ds.get("primary"), "#6366F1" if not canvas_is_light else "#0F172A")
    accent = _normalize_hex(ds.get("accent"), "#38BDF8" if not canvas_is_light else "#14B8A6")

    # Header sits on top of canvas; guarantee crisp contrast & subtle border
    header_bg = _rgba(canvas, 0.94 if canvas_is_light else 0.90)
    header_bg_scrolled = _rgba(canvas, 0.97 if canvas_is_light else 0.94)
    header_fg = _best_fg(canvas, light="#F8FAFC", dark="#0F172A")
    header_muted = "#334155" if canvas_is_light else "#CBD5E1"
    if contrast_ratio(header_muted, canvas) < 4.5:
        header_muted = header_fg
    header_border = _rgba("#0F172A", 0.10) if canvas_is_light else _rgba("#FFFFFF", 0.10)

    # Active underline & link highlight on header canvas
    header_accent = accent if contrast_ratio(accent, canvas) >= 3.0 else primary
    if contrast_ratio(header_accent, canvas) < 3.0:
        header_accent = header_fg

    # CTA button uses accent when legible, otherwise primary/contrasting solid
    cta_bg = accent
    cta_fg = _best_fg(cta_bg, light="#FFFFFF", dark="#042F2E")
    if contrast_ratio(cta_fg, cta_bg) < 4.5:
        cta_fg = _best_fg(cta_bg, light="#FFFFFF", dark="#0F172A")
    cta_hover_bg = _darken_hex(cta_bg, 0.85)
    cta_hover_fg = _best_fg(cta_hover_bg, light="#FFFFFF", dark="#0F172A")

    # Footer: use dark primary when user picked a dark brand primary (e.g. #0F172A),
    # deeper surface on dark canvas, or crisp light surface when both canvas & primary are light/bright.
    if not canvas_is_light:
        footer_bg = _darken_hex(canvas, 0.65)
    elif not _is_light_color(primary) and _relative_luminance(primary) < 0.08:
        footer_bg = primary
    else:
        footer_bg = _normalize_hex(ds.get("surface"), "#F8FAFC")
        if not _is_light_color(footer_bg):
            footer_bg = "#0F172A"

    footer_is_light = _is_light_color(footer_bg)
    footer_heading = "#0F172A" if footer_is_light else "#FFFFFF"
    footer_fg = "#334155" if footer_is_light else "#E2E8F0"
    footer_muted = "#475569" if footer_is_light else "#CBD5E1"
    if contrast_ratio(footer_muted, footer_bg) < 4.5:
        footer_muted = footer_fg
    footer_border = _rgba("#0F172A", 0.12) if footer_is_light else _rgba("#FFFFFF", 0.12)
    footer_accent = accent if contrast_ratio(accent, footer_bg) >= 3.0 else footer_heading

    # Mobile drawer mirrors footer polarity for cohesive brand feel
    drawer_bg = footer_bg
    drawer_fg = footer_heading
    drawer_muted = footer_fg
    drawer_border = footer_border
    drawer_hover_bg = _rgba("#0F172A", 0.06) if footer_is_light else _rgba("#FFFFFF", 0.10)

    heading_font = str(ds.get("heading_font") or 'Inter, system-ui, -apple-system, "Segoe UI", sans-serif').strip()
    body_font = str(ds.get("body_font") or 'Inter, system-ui, -apple-system, "Segoe UI", sans-serif').strip()

    return {
        "canvas": canvas,
        "header_bg": header_bg,
        "header_bg_scrolled": header_bg_scrolled,
        "header_fg": header_fg,
        "header_muted": header_muted,
        "header_border": header_border,
        "header_accent": header_accent,
        "header_height": SHELL_HEADER_HEIGHT,
        "cta_bg": cta_bg,
        "cta_fg": cta_fg,
        "cta_hover_bg": cta_hover_bg,
        "cta_hover_fg": cta_hover_fg,
        "footer_bg": footer_bg,
        "footer_heading": footer_heading,
        "footer_fg": footer_fg,
        "footer_muted": footer_muted,
        "footer_border": footer_border,
        "footer_accent": footer_accent,
        "drawer_bg": drawer_bg,
        "drawer_fg": drawer_fg,
        "drawer_muted": drawer_muted,
        "drawer_border": drawer_border,
        "drawer_hover_bg": drawer_hover_bg,
        "heading_font": heading_font,
        "body_font": body_font,
        "brand_badge_bg": _mix_hex(accent, primary, 0.25),
        "brand_badge_fg": _best_fg(_mix_hex(accent, primary, 0.25), light="#FFFFFF", dark="#042F2E"),
    }


# ---------------------------------------------------------------------------
# Hygiene helpers
# ---------------------------------------------------------------------------

def _is_placeholder(value: str) -> bool:
    low = value.lower().strip()
    if not low:
        return True
    return any(pat in low for pat in _PLACEHOLDER_PATTERNS)


def _clean_text(value: Any, max_len: int = 220) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text or _is_placeholder(text):
        return ""
    return text[:max_len]


def _pick_first_clean(sources: list[Any], max_len: int = 200) -> str:
    for item in sources:
        cleaned = _clean_text(item, max_len=max_len)
        if cleaned:
            return cleaned
    return ""


def _safe_filename(raw: str, index: int) -> str:
    name = posixpath.basename(str(raw or "").strip().replace("\\", "/"))
    if not name or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.html?", name):
        return "index.html" if index == 0 else f"page-{index + 1}.html"
    if not name.lower().endswith(".html"):
        name = re.sub(r"\.htm$", ".html", name, flags=re.IGNORECASE)
    return name


def _normalize_asset_ref(raw_path: str, available_assets: set[str]) -> str:
    cleaned = str(raw_path or "").strip()
    if not cleaned:
        return ""
    parsed = urlsplit(cleaned)
    if parsed.scheme or parsed.netloc:
        return cleaned if parsed.scheme.lower() in {"http", "https"} else ""
    rel = posixpath.normpath(cleaned.lstrip("/"))
    if rel in available_assets:
        return rel
    return ""


def _brand_markup(brand_name: str, logo_path: str, logo_alt: str, in_footer: bool = False) -> str:
    esc_brand = _html.escape(brand_name or "Studio")
    esc_alt = _html.escape(logo_alt or brand_name or "Brand logo")
    color_cls = " ss-brand--footer" if in_footer else ""
    if logo_path:
        return (
            f'<a href="index.html" class="ss-brand{color_cls}" data-ss-brand="true" aria-label="{esc_brand} Home">'
            f'<img src="{_html.escape(logo_path)}" alt="{esc_alt}" class="ss-brand-logo-img" />'
            f'<span class="ss-brand-text">{esc_brand}</span>'
            f"</a>"
        )
    initial = _html.escape((brand_name.strip()[:1] or "S").upper())
    return (
        f'<a href="index.html" class="ss-brand{color_cls}" data-ss-brand="true" aria-label="{esc_brand} Home">'
        f'<span class="ss-brand-mark" aria-hidden="true">{initial}</span>'
        f'<span class="ss-brand-text">{esc_brand}</span>'
        f"</a>"
    )


def _select_cta(pages: list[dict[str, str]], is_single_page: bool) -> tuple[str, str]:
    if is_single_page:
        return "Get In Touch", "#contact"
    priority = ("contact.html", "booking.html", "reservations.html", "pricing.html", "services.html")
    by_file = {p["filename"].lower(): p for p in pages}
    for target in priority:
        if target in by_file:
            label = "Contact Us" if target == "contact.html" else f"Explore {by_file[target]['name']}"
            return label[:28], by_file[target]["filename"]
    if len(pages) > 1:
        last = pages[-1]
        return last["name"][:28], last["filename"]
    return "", ""


def _render_shell_css(tokens: dict[str, str]) -> str:
    return f"""/* AI Site Studio — Canonical Scoped Shared Shell Styles
 * All selectors are scoped under .ss-header / .ss-drawer / .ss-footer so
 * page stylesheets and global resets cannot override navbar or footer colors.
 */
:root {{
  --ss-header-height: {tokens['header_height']};
  --ss-header-bg: {tokens['header_bg']};
  --ss-header-bg-scrolled: {tokens['header_bg_scrolled']};
  --ss-header-fg: {tokens['header_fg']};
  --ss-header-muted: {tokens['header_muted']};
  --ss-header-border: {tokens['header_border']};
  --ss-header-accent: {tokens['header_accent']};
  --ss-cta-bg: {tokens['cta_bg']};
  --ss-cta-fg: {tokens['cta_fg']};
  --ss-cta-hover-bg: {tokens['cta_hover_bg']};
  --ss-cta-hover-fg: {tokens['cta_hover_fg']};
  --ss-footer-bg: {tokens['footer_bg']};
  --ss-footer-heading: {tokens['footer_heading']};
  --ss-footer-fg: {tokens['footer_fg']};
  --ss-footer-muted: {tokens['footer_muted']};
  --ss-footer-border: {tokens['footer_border']};
  --ss-footer-accent: {tokens['footer_accent']};
  --ss-drawer-bg: {tokens['drawer_bg']};
  --ss-drawer-fg: {tokens['drawer_fg']};
  --ss-drawer-muted: {tokens['drawer_muted']};
  --ss-drawer-border: {tokens['drawer_border']};
  --ss-drawer-hover-bg: {tokens['drawer_hover_bg']};
  --ss-brand-badge-bg: {tokens['brand_badge_bg']};
  --ss-brand-badge-fg: {tokens['brand_badge_fg']};
  --ss-shell-font-heading: {tokens['heading_font']};
  --ss-shell-font-body: {tokens['body_font']};
  --ss-shell-ease: cubic-bezier(0.16, 1, 0.3, 1);
}}

html {{
  scroll-padding-top: var(--ss-header-height);
}}

/* ---- HEADER / NAVBAR ---- */
.ss-header {{
  position: sticky;
  top: 0;
  z-index: 1000;
  width: 100%;
  background-color: var(--ss-header-bg);
  color: var(--ss-header-fg);
  border-bottom: 1px solid var(--ss-header-border);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  font-family: var(--ss-shell-font-body);
  transition: background-color 0.25s ease, box-shadow 0.25s ease, border-color 0.25s ease;
  box-sizing: border-box;
}}
.ss-header *, .ss-header *::before, .ss-header *::after,
.ss-drawer *, .ss-drawer *::before, .ss-drawer *::after,
.ss-footer *, .ss-footer *::before, .ss-footer *::after {{
  box-sizing: border-box;
}}
.ss-header.is-scrolled {{
  background-color: var(--ss-header-bg-scrolled);
  box-shadow: 0 10px 28px -12px rgba(15, 23, 42, 0.22);
}}
.ss-header-inner {{
  width: 100%;
  max-width: 1240px;
  min-height: var(--ss-header-height);
  margin: 0 auto;
  padding: 0 clamp(1rem, 3vw, 1.75rem);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
}}
.ss-brand {{
  display: inline-flex;
  align-items: center;
  gap: 0.6rem;
  min-height: 44px;
  color: var(--ss-header-fg);
  font-family: var(--ss-shell-font-heading);
  font-size: clamp(1.15rem, 1.6vw, 1.35rem);
  font-weight: 800;
  letter-spacing: -0.025em;
  text-decoration: none;
  white-space: nowrap;
  flex-shrink: 0;
  line-height: 1;
}}
.ss-brand:hover {{
  color: var(--ss-header-fg);
  opacity: 0.9;
}}
.ss-brand--footer,
.ss-brand--footer:hover {{
  color: var(--ss-footer-heading);
}}
.ss-brand--drawer,
.ss-brand--drawer:hover {{
  color: var(--ss-drawer-fg);
}}
.ss-brand-mark {{
  width: 34px;
  height: 34px;
  border-radius: 9px;
  background-color: var(--ss-brand-badge-bg);
  color: var(--ss-brand-badge-fg);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 0.98rem;
  font-weight: 900;
  flex-shrink: 0;
}}
.ss-brand-logo-img {{
  height: 36px;
  width: auto;
  max-width: 150px;
  object-fit: contain;
  display: block;
  border-radius: 6px;
}}
.ss-brand-text {{
  color: inherit;
  max-width: clamp(140px, 24vw, 280px);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}}
.ss-nav {{
  display: flex;
  align-items: center;
  min-width: 0;
  flex-shrink: 1;
}}
.ss-nav-list {{
  display: flex;
  align-items: center;
  gap: clamp(0.9rem, 1.6vw, 1.6rem);
  list-style: none;
  margin: 0;
  padding: 0;
}}
.ss-nav-list li {{
  margin: 0;
  padding: 0;
  list-style: none;
}}
.ss-header a.ss-nav-link {{
  position: relative;
  display: inline-flex;
  align-items: center;
  min-height: 44px;
  padding: 0 0.1rem;
  color: var(--ss-header-muted);
  font-size: 0.93rem;
  font-weight: 500;
  text-decoration: none;
  white-space: nowrap;
  transition: color 0.2s ease;
}}
.ss-header a.ss-nav-link:hover,
.ss-header a.ss-nav-link:focus-visible {{
  color: var(--ss-header-fg);
  outline: none;
}}
.ss-header a.ss-nav-link:focus-visible {{
  box-shadow: 0 0 0 2px var(--ss-header-accent);
  border-radius: 6px;
}}
.ss-header a.ss-nav-link.is-active {{
  color: var(--ss-header-fg);
  font-weight: 650;
}}
.ss-header a.ss-nav-link.is-active::after {{
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  bottom: 7px;
  height: 2px;
  border-radius: 999px;
  background-color: var(--ss-header-accent);
}}
.ss-header-actions {{
  display: flex;
  align-items: center;
  gap: 0.75rem;
  flex-shrink: 0;
}}
.ss-header a.ss-cta-btn,
.ss-drawer a.ss-cta-btn {{
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 44px;
  padding: 0 1.2rem;
  border-radius: 10px;
  background-color: var(--ss-cta-bg);
  color: var(--ss-cta-fg);
  font-family: var(--ss-shell-font-body);
  font-size: 0.92rem;
  font-weight: 650;
  line-height: 1;
  text-decoration: none;
  white-space: nowrap;
  border: 1px solid transparent;
  transition: transform 0.2s var(--ss-shell-ease), background-color 0.2s ease, color 0.2s ease, box-shadow 0.2s ease;
}}
.ss-header a.ss-cta-btn:hover,
.ss-drawer a.ss-cta-btn:hover {{
  background-color: var(--ss-cta-hover-bg);
  color: var(--ss-cta-hover-fg);
  transform: translateY(-1px);
  box-shadow: 0 8px 20px -8px rgba(15, 23, 42, 0.35);
}}
.ss-header a.ss-cta-btn.is-current-page,
.ss-drawer a.ss-cta-btn.is-current-page {{
  box-shadow: 0 0 0 2px var(--ss-header-accent);
}}
.ss-hamburger {{
  display: none;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 5px;
  width: 44px;
  height: 44px;
  padding: 10px;
  border-radius: 10px;
  border: 1px solid var(--ss-header-border);
  background-color: transparent;
  color: var(--ss-header-fg);
  cursor: pointer;
  flex-shrink: 0;
  min-height: 44px;
}}
.ss-hamburger:hover,
.ss-hamburger:focus-visible {{
  background-color: rgba(148, 163, 184, 0.14);
  outline: 2px solid var(--ss-header-accent);
  outline-offset: 2px;
}}
.ss-hamburger span {{
  display: block;
  width: 20px;
  height: 2px;
  border-radius: 2px;
  background-color: currentColor;
  transition: transform 0.25s var(--ss-shell-ease), opacity 0.2s ease;
}}
.ss-hamburger[aria-expanded="true"] span:nth-child(1) {{
  transform: translateY(7px) rotate(45deg);
}}
.ss-hamburger[aria-expanded="true"] span:nth-child(2) {{
  opacity: 0;
}}
.ss-hamburger[aria-expanded="true"] span:nth-child(3) {{
  transform: translateY(-7px) rotate(-45deg);
}}

/* ---- MOBILE DRAWER ---- */
.ss-drawer-overlay {{
  position: fixed;
  inset: 0;
  z-index: 1040;
  background-color: rgba(2, 6, 23, 0.56);
  backdrop-filter: blur(4px);
  -webkit-backdrop-filter: blur(4px);
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.25s ease;
}}
.ss-drawer-overlay.is-open {{
  opacity: 1;
  pointer-events: auto;
}}
.ss-drawer {{
  position: fixed;
  top: 0;
  right: 0;
  z-index: 1050;
  width: min(84vw, 340px);
  height: 100vh;
  height: 100dvh;
  background-color: var(--ss-drawer-bg);
  color: var(--ss-drawer-fg);
  border-left: 1px solid var(--ss-drawer-border);
  padding: 1.25rem;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 1.25rem;
  font-family: var(--ss-shell-font-body);
  transform: translateX(100%);
  visibility: hidden;
  transition: transform 0.3s var(--ss-shell-ease), visibility 0.3s ease;
  box-shadow: -16px 0 40px rgba(0, 0, 0, 0.32);
  overflow-y: auto;
}}
.ss-drawer.is-open {{
  transform: translateX(0);
  visibility: visible;
}}
.ss-drawer-head {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--ss-drawer-border);
}}
.ss-drawer-close {{
  width: 44px;
  height: 44px;
  min-height: 44px;
  border-radius: 10px;
  border: 1px solid var(--ss-drawer-border);
  background-color: transparent;
  color: var(--ss-drawer-fg);
  font-size: 1.5rem;
  line-height: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  padding: 0;
}}
.ss-drawer-close:hover,
.ss-drawer-close:focus-visible {{
  background-color: var(--ss-drawer-hover-bg);
  outline: 2px solid var(--ss-footer-accent);
  outline-offset: 2px;
}}
.ss-drawer-list {{
  list-style: none;
  margin: 1rem 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
}}
.ss-drawer-list li {{
  margin: 0;
  padding: 0;
  list-style: none;
}}
.ss-drawer a.ss-drawer-link {{
  display: flex;
  align-items: center;
  min-height: 46px;
  padding: 0 0.9rem;
  border-radius: 9px;
  color: var(--ss-drawer-muted);
  font-size: 1rem;
  font-weight: 500;
  text-decoration: none;
  border-left: 3px solid transparent;
  transition: background-color 0.2s ease, color 0.2s ease, border-color 0.2s ease;
}}
.ss-drawer a.ss-drawer-link:hover,
.ss-drawer a.ss-drawer-link.is-active {{
  background-color: var(--ss-drawer-hover-bg);
  color: var(--ss-drawer-fg);
}}
.ss-drawer a.ss-drawer-link.is-active {{
  border-left-color: var(--ss-footer-accent);
  font-weight: 650;
}}
.ss-drawer-footer {{
  padding-top: 1rem;
  border-top: 1px solid var(--ss-drawer-border);
}}
.ss-drawer a.ss-cta-btn {{
  width: 100%;
}}

/* ---- FOOTER ---- */
.ss-footer {{
  width: 100%;
  background-color: var(--ss-footer-bg);
  color: var(--ss-footer-fg);
  border-top: 1px solid var(--ss-footer-border);
  padding: clamp(2.75rem, 5vw, 4.5rem) 0 1.75rem;
  margin-top: 4rem;
  font-family: var(--ss-shell-font-body);
}}
.ss-footer-inner {{
  width: 100%;
  max-width: 1240px;
  margin: 0 auto;
  padding: 0 clamp(1rem, 3vw, 1.75rem);
}}
.ss-footer-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: clamp(1.75rem, 3vw, 2.75rem);
  margin-bottom: clamp(2rem, 4vw, 3rem);
}}
.ss-footer h4.ss-footer-heading {{
  color: var(--ss-footer-heading);
  font-family: var(--ss-shell-font-heading);
  font-size: 0.96rem;
  font-weight: 700;
  letter-spacing: 0.01em;
  margin: 0 0 1rem;
  line-height: 1.3;
}}
.ss-footer p.ss-footer-copy,
.ss-footer p.ss-footer-address {{
  color: var(--ss-footer-fg);
  font-size: 0.91rem;
  line-height: 1.65;
  margin: 0.75rem 0 0;
  max-width: 38ch;
}}
.ss-footer p.ss-footer-address {{
  color: var(--ss-footer-muted);
  font-size: 0.85rem;
}}
.ss-footer-links {{
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}}
.ss-footer-links li {{
  margin: 0;
  padding: 0;
  list-style: none;
  color: var(--ss-footer-fg);
}}
.ss-footer a.ss-footer-link {{
  display: inline-flex;
  align-items: center;
  min-height: 36px;
  color: var(--ss-footer-fg);
  font-size: 0.91rem;
  text-decoration: none;
  transition: color 0.2s ease, transform 0.2s ease;
}}
.ss-footer a.ss-footer-link:hover,
.ss-footer a.ss-footer-link.is-active {{
  color: var(--ss-footer-accent);
  transform: translateX(3px);
}}
.ss-footer-contact {{
  display: flex;
  flex-direction: column;
  gap: 0.7rem;
}}
.ss-footer-contact-item {{
  display: flex;
  align-items: flex-start;
  gap: 0.6rem;
  color: var(--ss-footer-fg);
  font-size: 0.9rem;
  line-height: 1.5;
}}
.ss-footer-contact-item svg {{
  color: var(--ss-footer-accent);
  flex-shrink: 0;
  margin-top: 3px;
}}
.ss-footer-contact-item a {{
  color: var(--ss-footer-fg);
  text-decoration: none;
  word-break: break-word;
  transition: color 0.2s ease;
}}
.ss-footer-contact-item a:hover {{
  color: var(--ss-footer-accent);
}}
.ss-footer-bottom {{
  padding-top: 1.5rem;
  border-top: 1px solid var(--ss-footer-border);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem 1.5rem;
}}
.ss-footer p.ss-footer-meta {{
  color: var(--ss-footer-muted);
  font-size: 0.84rem;
  margin: 0;
  line-height: 1.5;
}}

/* ---- RESPONSIVE BREAKPOINTS ---- */
@media (max-width: 1024px) {{
  .ss-header-inner {{
    gap: 0.75rem;
  }}
  .ss-nav-list {{
    gap: clamp(0.65rem, 1.2vw, 1.1rem);
  }}
  .ss-header a.ss-nav-link {{
    font-size: 0.88rem;
  }}
}}
@media (max-width: 960px) {{
  .ss-nav,
  .ss-header-actions .ss-cta-btn {{
    display: none;
  }}
  .ss-hamburger {{
    display: inline-flex;
  }}
  .ss-footer-grid {{
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }}
}}
@media (max-width: 768px) {{
  .ss-footer-grid {{
    grid-template-columns: 1fr;
    gap: 1.75rem;
  }}
  .ss-footer-bottom {{
    flex-direction: column;
    align-items: flex-start;
  }}
}}
@media (prefers-reduced-motion: reduce) {{
  .ss-header,
  .ss-drawer,
  .ss-drawer-overlay,
  .ss-hamburger span,
  .ss-header a.ss-cta-btn,
  .ss-drawer a.ss-cta-btn,
  .ss-footer a.ss-footer-link {{
    transition: none !important;
  }}
}}
"""


def _render_shell_js() -> str:
    return """/* AI Site Studio — Canonical Shared Shell Controller */
(function () {
  if (window.__STUDIO_SHARED_SHELL_INIT__) return;
  window.__STUDIO_SHARED_SHELL_INIT__ = true;

  function currentPageFile() {
    var path = (window.location.pathname || "").split("/").pop();
    return (path && path.indexOf(".") !== -1 ? path : "index.html").toLowerCase();
  }

  function syncActiveLinks() {
    var current = currentPageFile();
    document.querySelectorAll("[data-ss-nav-link]").forEach(function (link) {
      var target = (link.getAttribute("data-ss-page") || link.getAttribute("href") || "").split("#")[0].split("/").pop().toLowerCase();
      var isCurrent = target === current || (current === "index.html" && (target === "" || target === "./"));
      link.classList.toggle("is-active", isCurrent);
      if (isCurrent) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    });
    document.querySelectorAll("[data-ss-nav-cta]").forEach(function (btn) {
      var target = (btn.getAttribute("data-ss-page") || btn.getAttribute("href") || "").split("#")[0].split("/").pop().toLowerCase();
      btn.classList.toggle("is-current-page", Boolean(target) && target === current);
    });
  }

  function initShell() {
    var header = document.querySelector(".ss-header");
    var toggleBtn = document.getElementById("ssHamburgerBtn");
    var closeBtn = document.getElementById("ssDrawerCloseBtn");
    var drawer = document.getElementById("ssMobileDrawer");
    var overlay = document.getElementById("ssDrawerOverlay");

    function setDrawer(open) {
      if (!drawer || !overlay || !toggleBtn) return;
      drawer.classList.toggle("is-open", open);
      overlay.classList.toggle("is-open", open);
      toggleBtn.setAttribute("aria-expanded", open ? "true" : "false");
      drawer.setAttribute("aria-hidden", open ? "false" : "true");
      overlay.setAttribute("aria-hidden", open ? "false" : "true");
      document.body.style.overflow = open ? "hidden" : "";
      if (open && closeBtn) {
        closeBtn.focus();
      } else if (!open && document.activeElement && drawer.contains(document.activeElement)) {
        toggleBtn.focus();
      }
    }

    if (toggleBtn && drawer && overlay) {
      toggleBtn.addEventListener("click", function () {
        setDrawer(toggleBtn.getAttribute("aria-expanded") !== "true");
      });
      if (closeBtn) {
        closeBtn.addEventListener("click", function () { setDrawer(false); });
      }
      overlay.addEventListener("click", function () { setDrawer(false); });
      drawer.querySelectorAll("a").forEach(function (link) {
        link.addEventListener("click", function () { setDrawer(false); });
      });
      document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && toggleBtn.getAttribute("aria-expanded") === "true") {
          setDrawer(false);
        }
      });
    }

    if (header) {
      var updateScroll = function () {
        header.classList.toggle("is-scrolled", window.scrollY > 16);
      };
      updateScroll();
      window.addEventListener("scroll", updateScroll, { passive: true });
    }

    var yearEl = document.getElementById("ssCurrentYear");
    if (yearEl) {
      yearEl.textContent = String(new Date().getFullYear());
    }

    syncActiveLinks();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initShell);
  } else {
    initShell();
  }
})();
"""


DEFAULT_NAVBAR_SECTIONS = [
    "Brand logo & wordmark",
    "Page navigation links",
    "Active page indicator",
    "Primary CTA button",
    "Mobile hamburger drawer",
]

DEFAULT_FOOTER_SECTIONS = [
    "Brand summary & tagline",
    "Quick navigation links",
    "Contact details (phone, email, address)",
    "Copyright bar",
]

_REDUNDANT_SHELL_SECTION_RE = re.compile(
    r"^(?:site\s+|global\s+|sticky\s+|responsive\s+|shared\s+)?(?:footer|header|navbar|nav\s*bar|top\s*navigation|navigation\s*bar|main\s*navigation)\b",
    re.IGNORECASE,
)


def default_shared_shell_plan(page_structure: str = "multi_page") -> dict[str, dict[str, Any]]:
    """Return the default Navbar & Footer cards shown on the Studio 'Pages and sections' screen."""
    nav_sections = list(DEFAULT_NAVBAR_SECTIONS)
    return {
        "navbar": {
            "name": "Navbar",
            "filename": NAVBAR_PARTIAL_PATH,
            "purpose": (
                "Shared sticky navigation generated separately and embedded into every page."
                if page_structure != "single_page"
                else "Shared sticky top navigation generated separately and embedded into the page."
            ),
            "required": True,
            "is_shared_partial": True,
            "included": True,
            "sections": nav_sections,
            "selected_sections": list(nav_sections),
        },
        "footer": {
            "name": "Footer",
            "filename": FOOTER_PARTIAL_PATH,
            "purpose": "Shared responsive footer generated separately and embedded into every page.",
            "required": True,
            "is_shared_partial": True,
            "included": True,
            "sections": list(DEFAULT_FOOTER_SECTIONS),
            "selected_sections": list(DEFAULT_FOOTER_SECTIONS),
        },
    }


def filter_redundant_shell_sections(sections: list[str]) -> list[str]:
    """Remove duplicate 'Footer with quick links' / 'Navbar' chips from regular page cards."""
    if not sections:
        return []
    cleaned = [s for s in sections if not _REDUNDANT_SHELL_SECTION_RE.search(str(s).strip())]
    return cleaned if cleaned else list(sections)


def _resolve_shell_options(shell_config: dict[str, Any] | None) -> dict[str, bool]:
    """Convert selected Navbar/Footer section chips from the Studio plan into boolean render flags."""
    defaults = {
        "show_brand": True,
        "show_nav_links": True,
        "show_active_indicator": True,
        "show_cta": True,
        "show_mobile_drawer": True,
        "show_tagline": True,
        "show_quick_links": True,
        "show_contact": True,
        "show_copyright": True,
    }
    if not isinstance(shell_config, dict):
        return defaults

    def _selected_list(key: str) -> list[str] | None:
        part = shell_config.get(key)
        if not isinstance(part, dict):
            return None
        raw = part.get("selected_sections")
        if not isinstance(raw, list):
            return None
        return [str(item).strip().lower() for item in raw if str(item).strip()]

    nav_sel = _selected_list("navbar")
    if nav_sel is not None:
        nav_blob = " | ".join(nav_sel)
        defaults["show_brand"] = any(k in nav_blob for k in ("brand", "logo", "wordmark"))
        defaults["show_nav_links"] = any(k in nav_blob for k in ("navigation", "nav link", "links", "menu"))
        defaults["show_active_indicator"] = "active" in nav_blob or "indicator" in nav_blob
        defaults["show_cta"] = "cta" in nav_blob or "button" in nav_blob
        defaults["show_mobile_drawer"] = "mobile" in nav_blob or "drawer" in nav_blob or "hamburger" in nav_blob

    footer_sel = _selected_list("footer")
    if footer_sel is not None:
        footer_blob = " | ".join(footer_sel)
        defaults["show_tagline"] = any(k in footer_blob for k in ("tagline", "summary", "brand"))
        defaults["show_quick_links"] = any(k in footer_blob for k in ("quick", "link", "navigation"))
        defaults["show_contact"] = any(k in footer_blob for k in ("contact", "phone", "email", "address"))
        defaults["show_copyright"] = "copyright" in footer_blob or "legal" in footer_blob

    return defaults


def _render_navbar_html(
    brand_name: str,
    pages: list[dict[str, str]],
    *,
    is_single_page: bool,
    active_filename: str = "",
    cta_label: str = "",
    cta_href: str = "",
    logo_path: str = "",
    logo_alt: str = "",
    options: dict[str, bool] | None = None,
) -> str:
    opts = options or {}
    show_brand = opts.get("show_brand", True)
    show_nav_links = opts.get("show_nav_links", True)
    show_active = opts.get("show_active_indicator", True)
    show_cta = opts.get("show_cta", True)
    show_drawer = opts.get("show_mobile_drawer", True)

    active_l = active_filename.lower()
    desktop_items: list[str] = []
    drawer_items: list[str] = []

    for page in pages:
        href = page["href"]
        label = _html.escape(page["name"])
        target_file = page["filename"]
        is_current = show_active and (not is_single_page) and active_l == target_file.lower()
        active_cls = " is-active" if is_current else ""
        aria_attr = ' aria-current="page"' if is_current else ""
        nav_link_attr = ' data-ss-nav-link="true"' if show_active else ""
        desktop_items.append(
            f'          <li><a href="{_html.escape(href)}" class="ss-nav-link{active_cls}"'
            f'{nav_link_attr} data-ss-page="{_html.escape(target_file)}"{aria_attr}>{label}</a></li>'
        )
        drawer_items.append(
            f'        <li><a href="{_html.escape(href)}" class="ss-drawer-link{active_cls}"'
            f'{nav_link_attr} data-ss-page="{_html.escape(target_file)}"{aria_attr}>{label}</a></li>'
        )

    cta_is_current = show_active and (not is_single_page) and bool(cta_href) and active_l == cta_href.lower()
    cta_cur_cls = " is-current-page" if cta_is_current else ""
    cta_header = (
        f'        <a href="{_html.escape(cta_href)}" class="ss-cta-btn{cta_cur_cls}" '
        f'data-ss-nav-cta="true" data-ss-page="{_html.escape(cta_href)}">{_html.escape(cta_label)}</a>\n'
        if show_cta and cta_label and cta_href
        else ""
    )
    cta_drawer = (
        f'    <div class="ss-drawer-footer">\n'
        f'      <a href="{_html.escape(cta_href)}" class="ss-cta-btn{cta_cur_cls}" '
        f'data-ss-nav-cta="true" data-ss-page="{_html.escape(cta_href)}">{_html.escape(cta_label)}</a>\n'
        f'    </div>\n'
        if show_cta and cta_label and cta_href
        else ""
    )

    brand_header = _brand_markup(brand_name, logo_path, logo_alt, in_footer=False) if show_brand else '<span class="ss-brand-spacer" aria-hidden="true"></span>'
    brand_drawer = _brand_markup(brand_name, logo_path, logo_alt, in_footer=False).replace(
        'class="ss-brand"', 'class="ss-brand ss-brand--drawer"'
    )
    nav_block = (
        '    <nav class="ss-nav" aria-label="Main Navigation">\n'
        '      <ul class="ss-nav-list">\n'
        + "\n".join(desktop_items)
        + "\n      </ul>\n"
        "    </nav>\n"
        if show_nav_links
        else ""
    )
    hamburger_btn = (
        '      <button type="button" class="ss-hamburger" id="ssHamburgerBtn" '
        'aria-label="Toggle navigation menu" aria-expanded="false" aria-controls="ssMobileDrawer">\n'
        "        <span></span>\n"
        "        <span></span>\n"
        "        <span></span>\n"
        "      </button>\n"
        if show_drawer
        else ""
    )
    drawer_block = (
        '<div class="ss-drawer-overlay" id="ssDrawerOverlay" data-ss-shell="drawer-overlay" aria-hidden="true"></div>\n'
        '<aside class="ss-drawer" id="ssMobileDrawer" data-ss-shell="drawer" aria-label="Mobile Navigation" aria-hidden="true">\n'
        "  <div>\n"
        '    <div class="ss-drawer-head">\n'
        f"      {brand_drawer}\n"
        '      <button type="button" class="ss-drawer-close" id="ssDrawerCloseBtn" aria-label="Close navigation menu">&times;</button>\n'
        "    </div>\n"
        '    <nav aria-label="Mobile Menu Links">\n'
        '      <ul class="ss-drawer-list">\n'
        + "\n".join(drawer_items)
        + "\n      </ul>\n"
        "    </nav>\n"
        "  </div>\n"
        f"{cta_drawer}"
        "</aside>\n"
        if show_drawer
        else ""
    )

    return (
        '<!-- SITE_STUDIO_SHELL_HEADER_START -->\n'
        '<header class="ss-header" data-ss-shell="header">\n'
        '  <div class="ss-header-inner">\n'
        f"    {brand_header}\n"
        f"{nav_block}"
        '    <div class="ss-header-actions">\n'
        f"{cta_header}"
        f"{hamburger_btn}"
        "    </div>\n"
        "  </div>\n"
        "</header>\n"
        f"{drawer_block}"
        "<!-- SITE_STUDIO_SHELL_HEADER_END -->"
    )


def _render_footer_html(
    brand_name: str,
    pages: list[dict[str, str]],
    *,
    is_single_page: bool,
    active_filename: str = "",
    tagline: str = "",
    address: str = "",
    phone: str = "",
    email: str = "",
    copyright_text: str = "",
    logo_path: str = "",
    logo_alt: str = "",
    options: dict[str, bool] | None = None,
) -> str:
    opts = options or {}
    show_tagline = opts.get("show_tagline", True)
    show_quick_links = opts.get("show_quick_links", True)
    show_contact = opts.get("show_contact", True)
    show_copyright = opts.get("show_copyright", True)

    active_l = active_filename.lower()
    link_items: list[str] = []
    for page in pages:
        is_current = (not is_single_page) and active_l == page["filename"].lower()
        active_cls = " is-active" if is_current else ""
        link_items.append(
            f'          <li><a href="{_html.escape(page["href"])}" class="ss-footer-link{active_cls}" '
            f'data-ss-nav-link="true" data-ss-page="{_html.escape(page["filename"])}">{_html.escape(page["name"])}</a></li>'
        )

    contact_rows: list[str] = []
    if show_contact:
        if phone:
            tel_clean = re.sub(r"[^\d+]", "", phone)
            if tel_clean:
                contact_rows.append(
                    '        <div class="ss-footer-contact-item">\n'
                    '          <svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true">'
                    '<path d="M3 5a2 2 0 012-2h3.28a1 1 0 01.948.684l1.498 4.493a1 1 0 01-.502 1.21l-2.257 1.13a11.042 11.042 0 005.516 5.516l1.13-2.257a1 1 0 011.21-.502l4.493 1.498a1 1 0 01.684.949V19a2 2 0 01-2 2h-1C9.716 21 3 14.284 3 6V5z"></path></svg>\n'
                    f'          <a href="tel:{_html.escape(tel_clean)}">{_html.escape(phone)}</a>\n'
                    "        </div>"
                )
        if email and re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", email):
            contact_rows.append(
                '        <div class="ss-footer-contact-item">\n'
                '          <svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true">'
                '<path d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"></path></svg>\n'
                f'          <a href="mailto:{_html.escape(email)}">{_html.escape(email)}</a>\n'
                "        </div>"
            )
        if address:
            contact_rows.append(
                '        <div class="ss-footer-contact-item">\n'
                '          <svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true">'
                '<path d="M12 21s-6-5.33-6-10a6 6 0 1112 0c0 4.67-6 10-6 10z"></path><circle cx="12" cy="11" r="2.2"></circle></svg>\n'
                f'          <span>{_html.escape(address)}</span>\n'
                "        </div>"
            )

    nav_col = ""
    if show_quick_links:
        nav_col = (
            "      <div>\n"
            '        <h4 class="ss-footer-heading">Navigation</h4>\n'
            '        <ul class="ss-footer-links">\n'
            + "\n".join(link_items)
            + "\n        </ul>\n"
            "      </div>\n"
        )

    contact_col = ""
    if contact_rows:
        contact_col = (
            "      <div>\n"
            '        <h4 class="ss-footer-heading">Contact</h4>\n'
            '        <div class="ss-footer-contact">\n'
            + "\n".join(contact_rows)
            + "\n        </div>\n"
            "      </div>\n"
        )

    esc_brand = _html.escape(brand_name or "Studio")
    brand_footer = _brand_markup(brand_name, logo_path, logo_alt, in_footer=True)
    tagline_html = f'        <p class="ss-footer-copy">{_html.escape(tagline)}</p>\n' if (show_tagline and tagline) else ""
    safe_copy = copyright_text or f"© {resolved_brand_or_default(brand_name)}. All rights reserved."
    if "©" not in safe_copy:
        safe_copy = f"© {safe_copy}"
    safe_copy_html = re.sub(
        r"\b(20\d{2})\b",
        r'<span id="ssCurrentYear">\1</span>',
        _html.escape(safe_copy),
        count=1,
    )
    bottom_bar = (
        '    <div class="ss-footer-bottom">\n'
        f'      <p class="ss-footer-meta">{safe_copy_html}</p>\n'
        f'      <p class="ss-footer-meta">{esc_brand}</p>\n'
        "    </div>\n"
        if show_copyright
        else ""
    )

    return (
        '<!-- SITE_STUDIO_SHELL_FOOTER_START -->\n'
        '<footer class="ss-footer" data-ss-shell="footer">\n'
        '  <div class="ss-footer-inner">\n'
        '    <div class="ss-footer-grid">\n'
        "      <div>\n"
        f"        {brand_footer}\n"
        f"{tagline_html}"
        "      </div>\n"
        f"{nav_col}"
        f"{contact_col}"
        "    </div>\n"
        f"{bottom_bar}"
        "  </div>\n"
        "</footer>\n"
        "<!-- SITE_STUDIO_SHELL_FOOTER_END -->"
    )


def build_shared_shell(
    *,
    brand_name: str,
    page_list: list[dict[str, Any]],
    design_system: dict[str, Any] | None = None,
    answers: dict[str, Any] | None = None,
    plan: dict[str, Any] | None = None,
    content_dict: dict[str, Any] | None = None,
    manifest: dict[str, Any] | None = None,
    logo_assets: list[dict[str, str]] | None = None,
    available_assets: set[str] | None = None,
    shell_config: dict[str, Any] | None = None,
) -> SharedShellBundle:
    """Build the canonical default Navbar, Footer, CSS, and JS BEFORE page generation."""
    answers = answers or {}
    plan = plan or {}
    content_dict = content_dict or {}
    manifest = manifest or {}
    available_assets = {p.lstrip("/").replace("\\", "/") for p in (available_assets or set())}

    is_single_page = str(plan.get("architecture_type") or "").lower() == "single_page" or len(page_list) <= 1
    normalized_pages: list[dict[str, str]] = []
    if is_single_page:
        normalized_pages.append({"name": "Home", "filename": "index.html", "href": "#top"})
        sections = (page_list[0].get("sections") if page_list else None) or []
        for sec in sections[:5]:
            sec_label = _clean_text(sec, 28)
            if not sec_label:
                continue
            slug = re.sub(r"[^a-z0-9]+", "-", sec_label.lower()).strip("-")
            if slug:
                normalized_pages.append({"name": sec_label, "filename": f"index.html#{slug}", "href": f"#{slug}"})
    else:
        seen: set[str] = set()
        for idx, p in enumerate(page_list[:8]):
            if not isinstance(p, dict):
                continue
            fname = _safe_filename(p.get("filename", ""), idx)
            if fname in seen:
                continue
            seen.add(fname)
            label = _clean_text(p.get("name"), 30) or fname.rsplit(".", 1)[0].replace("-", " ").title()
            normalized_pages.append({"name": label, "filename": fname, "href": fname})

    if not normalized_pages:
        normalized_pages = [{"name": "Home", "filename": "index.html", "href": "index.html"}]

    shared_header_cfg = (manifest.get("shared_components") or {}).get("header") or {}
    shared_footer_cfg = (manifest.get("shared_components") or {}).get("footer") or {}
    brand_info = content_dict.get("brand") if isinstance(content_dict.get("brand"), dict) else {}

    raw_resolved_brand = _pick_first_clean(
        [brand_name, shared_header_cfg.get("brand_name"), brand_info.get("name"), plan.get("title")],
        max_len=100,
    ) or "Studio"
    resolved_brand = sanitize_brand_name(raw_resolved_brand) or "Studio"

    tagline = _pick_first_clean([brand_info.get("tagline"), plan.get("summary")], max_len=190)
    phone = _pick_first_clean([answers.get("phone"), answers.get("mobile"), answers.get("contact_phone"), brand_info.get("phone")], max_len=40)
    email = _pick_first_clean([answers.get("email"), answers.get("contact_email"), brand_info.get("email")], max_len=120)
    address = _pick_first_clean([answers.get("address"), answers.get("location"), brand_info.get("location")], max_len=180)
    copyright_text = _pick_first_clean([shared_footer_cfg.get("copyright_text")], max_len=140) or f"© 2026 {resolved_brand}. All rights reserved."

    # Only embed a logo <img> when the file genuinely exists in the package (or is HTTPS).
    logo_path = ""
    logo_alt = resolved_brand
    for asset in (logo_assets or []):
        if not isinstance(asset, dict):
            continue
        candidate = _normalize_asset_ref(str(asset.get("path") or asset.get("url") or ""), available_assets)
        if candidate:
            logo_path = candidate
            logo_alt = _clean_text(asset.get("alt"), 100) or resolved_brand
            break

    cta_label, cta_href = _select_cta(normalized_pages, is_single_page)
    tokens = derive_shell_tokens(design_system)
    options = _resolve_shell_options(shell_config)

    navbar_partial = _render_navbar_html(
        resolved_brand,
        normalized_pages,
        is_single_page=is_single_page,
        active_filename="index.html",
        cta_label=cta_label,
        cta_href=cta_href,
        logo_path=logo_path,
        logo_alt=logo_alt,
        options=options,
    )
    footer_partial = _render_footer_html(
        resolved_brand,
        normalized_pages,
        is_single_page=is_single_page,
        active_filename="index.html",
        tagline=tagline,
        address=address,
        phone=phone,
        email=email,
        copyright_text=copyright_text,
        logo_path=logo_path,
        logo_alt=logo_alt,
        options=options,
    )

    return SharedShellBundle(
        brand_name=resolved_brand,
        pages=normalized_pages,
        is_single_page=is_single_page,
        tokens=tokens,
        shell_css=_render_shell_css(tokens),
        shell_js=_render_shell_js(),
        navbar_partial=navbar_partial,
        footer_partial=footer_partial,
        cta_label=cta_label,
        cta_href=cta_href,
        logo_path=logo_path,
        logo_alt=logo_alt,
        tagline=tagline,
        address=address,
        phone=phone,
        email=email,
        copyright_text=copyright_text,
        options=options,
    )


def build_shell_prompt_contract(shell: SharedShellBundle) -> str:
    """Concise prompt contract informing every page-generating agent about the separate shared shell."""
    page_links = ", ".join(f'{p["name"]} -> {p["href"]}' for p in shell.pages)
    return f"""### SHARED DEFAULT NAVBAR & FOOTER SHELL CONTRACT (BINDING):
- The Navbar (with mobile drawer) and Footer are ALREADY generated separately as canonical files:
  * `{NAVBAR_PARTIAL_PATH}` (desktop header + `<aside>` mobile drawer + backdrop)
  * `{FOOTER_PARTIAL_PATH}` (responsive multi-column footer)
  * `{SHELL_CSS_PATH}` (scoped `.ss-header`, `.ss-drawer`, `.ss-footer` styles — contrast-verified)
  * `{SHELL_JS_PATH}` (drawer toggle, Escape close, scroll state, active-link highlight)
- Brand: "{shell.brand_name}" | Navigation items: {page_links}
- Header height: sticky `{SHELL_HEADER_HEIGHT}` (`var(--ss-header-height)`).
- EXACT MARKERS TO EMIT:
  * Place `{NAVBAR_MARKER}` right after `<body>` and `{FOOTER_MARKER}` right before `</body>`.
  * Wrap all page-specific content inside `<main id="main-content">...</main>`.
- STRICT DO-NOT-BREAK RULES:
  * Do NOT hand-code a custom `<header>`, `<aside class="mobile-drawer">`, or `<footer>` (the compiler injects the canonical partials automatically).
  * Do NOT type raw `SITE_STUDIO_SHELL_HEADER_START/END` or `FOOTER_START/END` markers yourself (emit ONLY `{NAVBAR_MARKER}` and `{FOOTER_MARKER}`).
  * Do NOT repeat the homepage's `<h1>` on interior pages — every page must have its own unique, page-specific `<h1>`.
  * Do NOT leave any `<img src="">` empty (use a valid asset or transparent 1×1 SVG data URI) and do NOT use generic `alt` phrases like `"Hero Background Image photo"`.
  * Do NOT define CSS classes starting with `.ss-` and do NOT write un-scoped global CSS targeting `header`, `nav`, `footer`, or `h4`/`p`/`a`/`button` colors that assume only light or only dark backgrounds.
  * In body CTAs, link to real sibling files ({", ".join(p["href"] for p in shell.pages)}). Never use `alert(...)` anywhere in JS (forms or validation) or invent placeholder emails/addresses."""


# ---------------------------------------------------------------------------
# HTML-parser-based deterministic shell injection (zero brittle regexes!)
# ---------------------------------------------------------------------------

_VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)


class _TopLevelBlockFinder(HTMLParser):
    """Finds exact character spans for top-level header/footer/drawer elements."""

    def __init__(self, source: str):
        super().__init__(convert_charrefs=False)
        self._source = source
        self._line_offsets = [0]
        for idx, ch in enumerate(source):
            if ch == "\n":
                self._line_offsets.append(idx + 1)
        self._stack: list[tuple[str, int, str]] = []
        self.spans: list[tuple[int, int, str]] = []

    def _offset(self) -> int:
        lineno, col = self.getpos()
        return self._line_offsets[lineno - 1] + col

    @staticmethod
    def _classify(tag: str, attrs: dict[str, str]) -> str | None:
        tag_l = tag.lower()
        ss_role = attrs.get("data-ss-shell", "").lower()
        cls = attrs.get("class", "").lower()
        el_id = attrs.get("id", "").lower()

        if ss_role == "header":
            return "shell_header"
        if ss_role in {"drawer", "drawer-overlay"}:
            return "shell_drawer"
        if ss_role == "footer":
            return "shell_footer"
        if tag_l == "header" and not any(k in cls for k in ("page-header", "card-header", "article-header", "section-header", "modal-header", "hero")):
            return "header"
        if tag_l == "footer" and not any(k in cls for k in ("card-footer", "article-footer", "modal-footer", "drawer-footer")):
            return "footer"
        if tag_l in {"div", "aside", "nav"} and (
            any(tok in cls.split() for tok in ("mobile-drawer", "mobile-nav", "mobile-menu", "drawer-overlay", "ss-drawer", "ss-drawer-overlay"))
            or el_id in {"mobiledrawer", "draweroverlay", "ssmobiledrawer", "ssdraweroverlay"}
        ):
            return "drawer"
        return None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if tag_l in _VOID_TAGS:
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        kind = self._classify(tag_l, attr_map) if not self._stack else None
        # Only track when entering a target block or already inside one
        if self._stack:
            self._stack.append((tag_l, self._offset(), ""))
        elif kind:
            # Skip <header> nested inside <main> or <article> or <section>
            if kind in {"header", "footer"} and self._inside_content_landmark(self._offset()):
                return
            self._stack.append((tag_l, self._offset(), kind))

    def _inside_content_landmark(self, start_pos: int) -> bool:
        prefix = self._source[:start_pos].lower()
        for landmark in ("article", "section", "blockquote"):
            opens = len(re.findall(rf"<{landmark}\b", prefix))
            closes = len(re.findall(rf"</{landmark}\s*>", prefix))
            if opens > closes:
                return True
        return False

    def handle_endtag(self, tag: str) -> None:
        if not self._stack:
            return
        tag_l = tag.lower()
        # Unwind matching tag
        match_idx = -1
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag_l:
                match_idx = i
                break
        if match_idx < 0:
            return
        # Find exact closing '>'
        start_pos = self._offset()
        close_gt = self._source.find(">", start_pos)
        end_pos = close_gt + 1 if close_gt >= 0 else start_pos
        popped = self._stack[match_idx:]
        del self._stack[match_idx:]
        if not self._stack and popped[0][2]:
            self.spans.append((popped[0][1], end_pos, popped[0][2]))


def _strip_existing_shell_comments(html: str) -> str:
    html = re.sub(
        r"<!--\s*SITE_STUDIO_SHELL_HEADER_START\s*-->.*?<!--\s*SITE_STUDIO_SHELL_HEADER_END\s*-->\s*",
        "",
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    html = re.sub(
        r"<!--\s*SITE_STUDIO_SHELL_FOOTER_START\s*-->.*?<!--\s*SITE_STUDIO_SHELL_FOOTER_END\s*-->\s*",
        "",
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return html


def _remove_spans(html: str, spans: list[tuple[int, int, str]]) -> str:
    if not spans:
        return html
    merged: list[tuple[int, int]] = []
    for start, end, _kind in sorted(spans, key=lambda x: x[0]):
        if not merged or start > merged[-1][1]:
            merged.append((start, end))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
    parts: list[str] = []
    cursor = 0
    for start, end in merged:
        parts.append(html[cursor:start])
        cursor = end
    parts.append(html[cursor:])
    return "".join(parts)


def inject_shared_shell_into_page(
    html: str,
    filename: str,
    shell: SharedShellBundle,
    *,
    available_assets: set[str] | None = None,
) -> str:
    """Deterministically inject the shared Navbar, Drawer, Footer, CSS, and JS into one page."""
    if not html or not isinstance(html, str):
        return html

    # Render page-specific active highlight from canonical data (never regex on old HTML!)
    navbar_html = _render_navbar_html(
        shell.brand_name,
        shell.pages,
        is_single_page=shell.is_single_page,
        active_filename=filename,
        cta_label=shell.cta_label,
        cta_href=shell.cta_href,
        logo_path=shell.logo_path,
        logo_alt=shell.logo_alt,
        options=shell.options,
    )
    footer_html = _render_footer_html(
        shell.brand_name,
        shell.pages,
        is_single_page=shell.is_single_page,
        active_filename=filename,
        tagline=shell.tagline,
        address=shell.address,
        phone=shell.phone,
        email=shell.email,
        copyright_text=shell.copyright_text,
        logo_path=shell.logo_path,
        logo_alt=shell.logo_alt,
        options=shell.options,
    )

    doc = _strip_existing_shell_comments(html)

    # Remove any LLM-emitted header/drawer/footer blocks cleanly via HTMLParser spans
    finder = _TopLevelBlockFinder(doc)
    try:
        finder.feed(doc)
        doc = _remove_spans(doc, finder.spans)
    except Exception:
        pass

    # Inject navbar right at marker, else right after <body>
    if NAVBAR_MARKER in doc:
        doc = re.sub(
            rf"\s*{re.escape(NAVBAR_MARKER)}\s*",
            lambda _m: f"\n{navbar_html}\n",
            doc,
            count=1,
        )
    elif re.search(r"<body\b[^>]*>", doc, flags=re.IGNORECASE):
        doc = re.sub(
            r"(<body\b[^>]*>)\s*",
            lambda m: f"{m.group(1)}\n{navbar_html}\n",
            doc,
            count=1,
            flags=re.IGNORECASE,
        )
    else:
        doc = f"{navbar_html}\n{doc}"

    # Inject footer right at marker, else before watermark or </body>
    if FOOTER_MARKER in doc:
        doc = re.sub(
            rf"\s*{re.escape(FOOTER_MARKER)}\s*",
            lambda _m: f"\n{footer_html}\n",
            doc,
            count=1,
        )
    elif "<!-- SITE_STUDIO_INSIDE_WATERMARK_START -->" in doc:
        doc = re.sub(
            r"\s*(<!--\s*SITE_STUDIO_INSIDE_WATERMARK_START\s*-->)",
            lambda m: f"\n{footer_html}\n{m.group(1)}",
            doc,
            count=1,
        )
    elif re.search(r"</body\s*>", doc, flags=re.IGNORECASE):
        doc = re.sub(
            r"\s*(</body\s*>)",
            lambda m: f"\n{footer_html}\n{m.group(1)}",
            doc,
            count=1,
            flags=re.IGNORECASE,
        )
    else:
        doc = f"{doc}\n{footer_html}"

    # Remove any old shell stylesheet/script links so cascade stays exact and idempotent
    doc = re.sub(
        rf'\s*<link\b[^>]*\bid=["\']{re.escape(SHELL_CSS_TAG_ID)}["\'][^>]*>\s*',
        "\n",
        doc,
        flags=re.IGNORECASE,
    )
    doc = re.sub(
        rf'\s*<script\b[^>]*\bid=["\']{re.escape(SHELL_JS_TAG_ID)}["\'][^>]*>\s*</script\s*>\s*',
        "\n",
        doc,
        flags=re.IGNORECASE,
    )

    rel_css = posixpath.relpath(SHELL_CSS_PATH, posixpath.dirname(filename) or ".")
    rel_js = posixpath.relpath(SHELL_JS_PATH, posixpath.dirname(filename) or ".")
    css_link = f'<link rel="stylesheet" id="{SHELL_CSS_TAG_ID}" href="{rel_css}">'
    js_tag = f'<script id="{SHELL_JS_TAG_ID}" src="{rel_js}" defer></script>'

    # Place shell.css RIGHT BEFORE </head> so it loads AFTER studio-approved-palette and page CSS
    if re.search(r"</head\s*>", doc, flags=re.IGNORECASE):
        doc = re.sub(r"\s*(</head\s*>)", lambda m: f"\n  {css_link}\n{m.group(1)}", doc, count=1, flags=re.IGNORECASE)
    else:
        doc = f"{css_link}\n{doc}"

    if re.search(r"</body\s*>", doc, flags=re.IGNORECASE):
        doc = re.sub(r"\s*(</body\s*>)", lambda m: f"\n  {js_tag}\n{m.group(1)}", doc, count=1, flags=re.IGNORECASE)
    else:
        doc = f"{doc}\n{js_tag}"

    # Strip leftover leading slash on local assets that genuinely exist in the package
    if available_assets:
        norm_assets = {p.lstrip("/").replace("\\", "/") for p in available_assets}

        def _fix_root_asset(match: re.Match[str]) -> str:
            attr, quote, raw_path = match.group(1), match.group(2), match.group(3)
            rel = posixpath.normpath(raw_path.lstrip("/"))
            if rel in norm_assets:
                return f"{attr}={quote}{rel}{quote}"
            return match.group(0)

        doc = re.sub(
            r'\b(src|href)\s*=\s*(["\'])(/assets/[^"\']+)\2',
            _fix_root_asset,
            doc,
            flags=re.IGNORECASE,
        )

    return doc


def inject_shared_shell_into_pages(
    pages: dict[str, str],
    shell: SharedShellBundle,
    *,
    available_assets: set[str] | None = None,
) -> dict[str, str]:
    """Apply the canonical shared shell across every HTML page in the package."""
    return {
        fname: (
            inject_shared_shell_into_page(html, fname, shell, available_assets=available_assets)
            if fname.lower().endswith(".html") and not fname.lower().startswith("partials/")
            else html
        )
        for fname, html in pages.items()
    }


def resolved_brand_or_default(brand_name: str) -> str:
    return (brand_name or "").strip() or "Studio"


# ---------------------------------------------------------------------------
# Static HTML & CSS quality inspectors shared by testing/release audits
# ---------------------------------------------------------------------------

def strip_css_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def inspect_css_integrity(css_source: str, source_name: str = "inline") -> list[dict[str, str]]:
    """Detect unbalanced braces and unwrapped mobile-only nav rules outside @media."""
    findings: list[dict[str, str]] = []
    if not css_source or not isinstance(css_source, str):
        return findings
    clean = strip_css_comments(css_source)

    # 1. Brace balance
    depth = 0
    for ch in clean:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                findings.append({
                    "severity": "critical",
                    "file": source_name,
                    "rule": "css_unbalanced_braces",
                    "message": f"CSS in '{source_name}' has an unexpected closing brace '}}'.",
                })
                return findings
    if depth != 0:
        findings.append({
            "severity": "critical",
            "file": source_name,
            "rule": "css_unbalanced_braces",
            "message": f"CSS in '{source_name}' has {depth} unclosed '{{' block(s).",
        })
        return findings

    # 2. Detect unwrapped top-level rules that accidentally hide desktop nav or show hamburger
    idx = 0
    length = len(clean)
    while idx < length:
        open_pos = clean.find("{", idx)
        if open_pos == -1:
            break
        selector = clean[idx:open_pos].strip()
        d = 1
        pos = open_pos + 1
        while pos < length and d > 0:
            if clean[pos] == "{":
                d += 1
            elif clean[pos] == "}":
                d -= 1
            pos += 1
        block = clean[open_pos + 1 : pos - 1]
        idx = pos
        sel_l = selector.lower()
        if sel_l.startswith("@"):
            continue
        if re.search(r"\.(?:nav-menu|ss-nav|header-actions\s+\.btn)\b", sel_l) and re.search(r"display\s*:\s*none", block, re.IGNORECASE):
            findings.append({
                "severity": "critical",
                "file": source_name,
                "rule": "css_unwrapped_media_nav_hide",
                "message": f"Selector '{selector[:80]}' hides desktop navigation outside a @media query.",
            })
        if re.search(r"(?:^|[,\s])(?:\.hamburger|\.ss-hamburger)\s*$", sel_l) and re.search(r"display\s*:\s*(?:inline-)?flex", block, re.IGNORECASE):
            findings.append({
                "severity": "high",
                "file": source_name,
                "rule": "css_unwrapped_media_hamburger",
                "message": f"Selector '{selector[:80]}' forces the mobile hamburger visible on desktop outside a @media query.",
            })
    return findings


class _DuplicateAttrAndControlParser(HTMLParser):
    """Finds duplicate HTML attributes, aria-controls targets, and email/mailto mismatches."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.duplicate_attrs: list[tuple[str, str]] = []
        self.ids: set[str] = set()
        self.aria_controls: list[tuple[str, str]] = []
        self.fake_handlers: list[str] = []
        self.cta_nav_collisions: list[str] = []
        self._current_mailto: tuple[str, list[str]] | None = None
        self.mailto_mismatches: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        seen: set[str] = set()
        attr_map: dict[str, str] = {}
        for k, v in attrs:
            kl = k.lower()
            if kl in seen:
                self.duplicate_attrs.append((tag.lower(), kl))
            seen.add(kl)
            attr_map[kl] = v or ""
        if attr_map.get("id"):
            self.ids.add(attr_map["id"])
        if attr_map.get("aria-controls"):
            self.aria_controls.append((tag.lower(), attr_map["aria-controls"]))
        for ev_key in ("onsubmit", "onclick"):
            ev_val = attr_map.get(ev_key, "")
            if ev_val and re.search(r"\balert\s*\(", ev_val, re.IGNORECASE):
                self.fake_handlers.append(f"<{tag.lower()} {ev_key}=...alert(...)>")
        cls = " ".join(v or "" for k, v in attrs if k.lower() == "class").lower()
        if tag.lower() == "a" and "nav-link" in cls and "active" in cls and "btn" in cls:
            self.cta_nav_collisions.append(attr_map.get("href", ""))
        if tag.lower() == "a" and attr_map.get("href", "").lower().startswith("mailto:"):
            addr = attr_map["href"][7:].split("?", 1)[0].strip()
            self._current_mailto = (addr, [])

    def handle_data(self, data: str) -> None:
        if self._current_mailto is not None:
            self._current_mailto[1].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._current_mailto is not None:
            href_email, parts = self._current_mailto
            self._current_mailto = None
            text = "".join(parts).strip()
            if re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text) and text.lower() != href_email.lower():
                self.mailto_mismatches.append((href_email, text))


_PLAN_SUFFIX_RE = re.compile(
    r"\s*(?:[-–—|:]\s*)?(?:premium\s+|modern\s+|custom\s+|enterprise\s+)?(?:corporate\s+|business\s+|agency\s+|saas\s+)?(?:website|web\s*app|site|landing\s*page)(?:\s+redesign)?(?:\s+plan|\s+blueprint|\s+specification)?\s*$",
    re.IGNORECASE,
)
_GENERIC_ALT_RE = re.compile(
    r"^(?:hero\s+background(?:\s+image)?(?:\s+photo)?|background\s+(?:image|photo)|image(?:\s+photo)?|photo|picture|screenshot(?:\s+photo)?|banner(?:\s+image)?|untitled|placeholder)$",
    re.IGNORECASE,
)
_EMPTY_IMG_SVG_URI = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='1' height='1'/%3E"


def sanitize_brand_name(raw_name: str, max_len: int = 60) -> str:
    """Strip plan-title suffixes (e.g. 'Premium Corporate Website Plan') from a brand name."""
    cleaned = _clean_text(raw_name, max_len * 2)
    if not cleaned:
        return ""
    stripped = _PLAN_SUFFIX_RE.sub("", cleaned).strip(" -–—|:")
    return (stripped or cleaned)[:max_len].strip()


def _hex_luminance(hex_color: str) -> float | None:
    h = str(hex_color or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) not in (6, 8) or not re.fullmatch(r"[0-9a-fA-F]+", h):
        return None
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    def _lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def _page_first_section_has_light_bg(html: str, css_files: dict[str, str] | None = None) -> bool:
    """Best-effort check whether a page's first <section> under <main> uses a light background."""
    if not css_files:
        return False
    m_sec = re.search(r"<main\b[^>]*>[\s\S]*?<section\b([^>]*)>", html, flags=re.IGNORECASE)
    if not m_sec:
        return False
    cls_m = re.search(r'\bclass\s*=\s*(["\'])(.*?)\1', m_sec.group(1), flags=re.IGNORECASE)
    classes = [c.strip() for c in (cls_m.group(2).split() if cls_m else []) if c.strip()]
    if not classes:
        return False
    linked_css = "\n".join(
        css_files.get(href.lstrip("./").lstrip("/"), "")
        for href in re.findall(r'<link\b[^>]*\bhref=["\']([^"\']+\.css)["\']', html, flags=re.IGNORECASE)
    )
    if not linked_css:
        return False
    for cls in classes:
        for rule_m in re.finditer(rf"\.{re.escape(cls)}\s*\{{([^}}]*)\}}", linked_css):
            body = rule_m.group(1)
            bg_m = re.search(r"background(?:-color|-image)?\s*:\s*([^;]+)", body, flags=re.IGNORECASE)
            if not bg_m:
                continue
            bg_val = bg_m.group(1)
            hexes = re.findall(r"#[0-9a-fA-F]{3,8}\b", bg_val)
            if hexes:
                lums = [lum for lum in (_hex_luminance(hx) for hx in hexes) if lum is not None]
                if lums and all(lum > 0.65 for lum in lums):
                    return True
    return False


def _has_white_hero_heading_override(html: str) -> bool:
    cc_m = re.search(r'<style\b[^>]*\bid=["\']studio-custom-colors["\'][^>]*>([\s\S]*?)</style\s*>', html, flags=re.IGNORECASE)
    if not cc_m:
        return False
    inner = cc_m.group(1)
    return bool(
        re.search(
            r"main\s*>\s*section:first-of-type\)?\s+h[12][^{]*\{[^}]*color\s*:\s*#(?:fff|ffffff)\b",
            inner,
            flags=re.IGNORECASE,
        )
    )


def inspect_html_quality(
    html: str,
    filename: str,
    *,
    css_files: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    """Inspect a single HTML document for real bugs that slip past LLM reviewers."""
    findings: list[dict[str, str]] = []
    parser = _DuplicateAttrAndControlParser()
    try:
        parser.feed(html)
    except Exception:
        pass

    for tag, attr in parser.duplicate_attrs:
        findings.append({
            "severity": "high",
            "file": filename,
            "rule": "duplicate_html_attribute",
            "message": f"Tag <{tag}> contains duplicate '{attr}' attribute.",
        })
    for tag, target_id in parser.aria_controls:
        for tid in target_id.split():
            if tid and tid not in parser.ids:
                findings.append({
                    "severity": "high",
                    "file": filename,
                    "rule": "missing_aria_controls_target",
                    "message": f"<{tag} aria-controls=\"{tid}\"> references missing element id='{tid}' (broken mobile drawer/toggle).",
                })
    for handler in parser.fake_handlers:
        findings.append({
            "severity": "high",
            "file": filename,
            "rule": "fake_alert_handler",
            "message": f"Placeholder alert() handler found: {handler}.",
        })
    for href in parser.cta_nav_collisions:
        findings.append({
            "severity": "high",
            "file": filename,
            "rule": "cta_active_nav_collision",
            "message": f"CTA button linking to '{href}' was corrupted with active nav-link classes.",
        })
    for href_email, text_email in parser.mailto_mismatches:
        findings.append({
            "severity": "high",
            "file": filename,
            "rule": "mailto_text_mismatch",
            "message": f"mailto:{href_email} does not match visible email '{text_email}'.",
        })

    # Visible placeholder text check (ignore code/comments)
    text_only = re.sub(r"<(script|style)\b[^>]*>.*?</\1\s*>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    text_only = re.sub(r"<!--.*?-->", " ", text_only, flags=re.DOTALL)
    low_text = re.sub(r"<[^>]+>", " ", text_only).lower()
    for pat in ("lorem ipsum", "123 serenity avenue", "contact@studio.local", "info@example.com"):
        if pat in low_text:
            findings.append({
                "severity": "high",
                "file": filename,
                "rule": "placeholder_content_leak",
                "message": f"Placeholder text '{pat}' leaked into '{filename}'.",
            })

    # Detect white-on-white hero heading override leaked onto light interior pages
    if _has_white_hero_heading_override(html) and _page_first_section_has_light_bg(html, css_files):
        findings.append({
            "severity": "high",
            "file": filename,
            "rule": "invisible_white_hero_heading",
            "message": f"'{filename}' forces white #ffffff heading text inside a light-background first section.",
        })

    # Detect plan-title suffix leaking into shared-shell brand text
    for bm in re.finditer(r'class=["\'][^"\']*\bss-brand-text\b[^"\']*["\'][^>]*>(.*?)</', html, flags=re.IGNORECASE | re.DOTALL):
        btxt = _clean_text(re.sub(r"<[^>]+>", "", bm.group(1)), 120)
        if btxt and re.search(r"\b(?:website|landing\s+page)(?:\s+redesign)?\s+plan\b", btxt, flags=re.IGNORECASE):
            findings.append({
                "severity": "high",
                "file": filename,
                "rule": "plan_title_in_brand",
                "message": f"Shared brand wordmark '{btxt}' contains a planning title suffix instead of the company name.",
            })
            break

    # Detect empty <img src=""> tags (trigger bogus self-requests) & generic alt text
    for img_m in re.finditer(r"<img\b[^>]*>", html, flags=re.IGNORECASE):
        tag = img_m.group(0)
        if re.search(r'\bsrc\s*=\s*(?:""|\'\')', tag, flags=re.IGNORECASE):
            findings.append({
                "severity": "medium",
                "file": filename,
                "rule": "empty_image_src",
                "message": f"Empty <img> src attribute in '{filename}': {tag[:90]}",
            })
        alt_m = re.search(r'\balt\s*=\s*(["\'])(.*?)\1', tag, flags=re.IGNORECASE)
        if alt_m and _GENERIC_ALT_RE.match(alt_m.group(2).strip()):
            findings.append({
                "severity": "warning",
                "file": filename,
                "rule": "generic_image_alt",
                "message": f"Generic image alt text '{alt_m.group(2).strip()}' found in '{filename}'.",
            })
    # Detect bare visible shell marker text leaked outside HTML comments
    no_comments = re.sub(r"<!--[\s\S]*?-->", "", html)
    if re.search(r"SITE_STUDIO_SHELL_(?:HEADER|FOOTER)_(?:START|END)", no_comments, flags=re.IGNORECASE):
        findings.append({
            "severity": "critical",
            "file": filename,
            "rule": "leaked_shell_marker_text",
            "message": f"Visible shell marker text leaked into '{filename}' outside HTML comments.",
        })
    return findings


_UNGUARDED_DOM_LISTENER_RE = re.compile(
    r"(document\.(?:getElementById|querySelector)\s*\((?:[^()'\"\n]|'[^'\n]*'|\"[^\n\"]*\"|\([^()\n]*\))+\))\s*\.addEventListener\s*\("
)


def inspect_js_quality(js_code: str, filename: str) -> list[dict[str, str]]:
    """Inspect external JS assets for blocking dialogs, unguarded DOM listeners, and placeholder leaks."""
    findings: list[dict[str, str]] = []
    if not js_code or "site-studio-runtime" in filename.lower():
        return findings
    # Strip single-line and block comments before scanning
    stripped = re.sub(r"/\*[\s\S]*?\*/", "", js_code)
    stripped = re.sub(r"(?m)^\s*//.*$", "", stripped)
    if re.search(r"(?<![.\w$])alert\s*\(", stripped):
        findings.append({
            "severity": "high",
            "file": filename,
            "rule": "blocking_alert_call",
            "message": f"Blocking native alert() dialog found in '{filename}' (use inline UI feedback instead).",
        })
    if re.search(r"(?<![.\w$])(?:confirm|prompt)\s*\(", stripped):
        findings.append({
            "severity": "high",
            "file": filename,
            "rule": "blocking_confirm_prompt",
            "message": f"Blocking native confirm()/prompt() dialog found in '{filename}' (use inline UI controls instead).",
        })
    if _UNGUARDED_DOM_LISTENER_RE.search(stripped):
        findings.append({
            "severity": "warning",
            "file": filename,
            "rule": "unguarded_dom_listener",
            "message": f"Unguarded getElementById()/querySelector().addEventListener() found in '{filename}' (can throw TypeError on pages missing that element).",
        })
    return findings


def heal_common_static_js_bugs(js_code: str) -> str:
    """Replace blocking alert(...) calls and guard unguarded DOM addEventListener() calls in generated JS."""
    if not js_code:
        return js_code

    def _replace_alert(match: re.Match[str]) -> str:
        arg = match.group(1).strip()
        return (
            f"(function(_msg){{ var _fb=document.getElementById('formFeedback')||document.querySelector('.form-feedback,[role=\"alert\"]'); "
            f"if(_fb){{ _fb.textContent=String(_msg); _fb.className='form-feedback error'; _fb.style.display='block'; }} "
            f"else {{ console.warn(_msg); }} }})({arg})"
        )

    if "alert(" in js_code:
        js_code = re.sub(
            r"(?<![.\w$])alert\s*\(([^;\n)]+)\)",
            _replace_alert,
            js_code,
        )

    if "addEventListener(" in js_code:
        js_code = _UNGUARDED_DOM_LISTENER_RE.sub(r"\1?.addEventListener(", js_code)

    return js_code


def heal_common_static_html_bugs(
    html: str,
    available_assets: set[str] | None = None,
    *,
    css_files: dict[str, str] | None = None,
) -> str:
    """Safely fix deterministic HTML defects without altering legitimate layout/copy."""
    if not html:
        return html

    # 1. Remove fake onsubmit="alert(...); return false;" on any <form> (double- or single-quoted)
    html = re.sub(
        r'(<form\b[^>]*?)\s+onsubmit\s*=\s*"[^"]*\balert\s*\([^"]*"',
        r"\1",
        html,
        flags=re.IGNORECASE,
    )
    html = re.sub(
        r"(<form\b[^>]*?)\s+onsubmit\s*=\s*'[^']*\balert\s*\([^']*'",
        r"\1",
        html,
        flags=re.IGNORECASE,
    )

    # 2. Collapse duplicate class="..." attributes on a single opening tag cleanly
    def _merge_dup_classes(match: re.Match[str]) -> str:
        tag = match.group(0)
        classes = re.findall(r'\bclass\s*=\s*(["\'])(.*?)\1', tag, flags=re.IGNORECASE)
        if len(classes) <= 1:
            return tag
        merged: list[str] = []
        for _q, val in classes:
            for tok in val.split():
                if tok not in merged:
                    merged.append(tok)
        first_seen = False

        def _replace_class(_cm: re.Match[str]) -> str:
            nonlocal first_seen
            if not first_seen:
                first_seen = True
                return f' class="{" ".join(merged)}"'
            return ""

        tag = re.sub(r'\s*\bclass\s*=\s*(["\']).*?\1', _replace_class, tag, flags=re.IGNORECASE)
        return re.sub(r"\s{2,}", " ", tag)

    html = re.sub(r"<[a-zA-Z][a-zA-Z0-9:-]*\b[^>]*>", _merge_dup_classes, html)

    # 3. Rebase leading-slash /assets/... paths to relative assets/... when present in package
    if available_assets:
        norm_assets = {p.lstrip("/").replace("\\", "/") for p in available_assets}

        def _fix_slash(match: re.Match[str]) -> str:
            attr, quote, raw = match.group(1), match.group(2), match.group(3)
            rel = posixpath.normpath(raw.lstrip("/"))
            if rel in norm_assets:
                return f"{attr}={quote}{rel}{quote}"
            return match.group(0)

        html = re.sub(
            r'\b(src|href)\s*=\s*(["\'])(/assets/[^"\']+)\2',
            _fix_slash,
            html,
            flags=re.IGNORECASE,
        )

    # 4. Prevent empty <img src=""> from issuing duplicate requests to the HTML page URL
    html = re.sub(
        r'(<img\b[^>]*?)\bsrc\s*=\s*(?:""|\'\')',
        rf'\1src="{_EMPTY_IMG_SVG_URI}" data-placeholder="true"',
        html,
        flags=re.IGNORECASE,
    )

    # 5. Strip white-on-white hero heading overrides leaked onto light-background interior pages
    if _has_white_hero_heading_override(html) and _page_first_section_has_light_bg(html, css_files):
        html = re.sub(
            r'\s*/\*\s*\[sec:hero\]\s*\*/[\s\S]*?/\*\s*\[/sec:hero\]\s*\*/\s*',
            "\n",
            html,
            flags=re.IGNORECASE,
        )

    # 6. Replace generic alt phrases like "Hero Background Image photo" with clean contextual alt
    title_m = re.search(r"<title[^>]*>(.*?)</title>", html, flags=re.IGNORECASE | re.DOTALL)
    fallback_alt = _clean_text(re.sub(r"[–—|-].*$", "", title_m.group(1)), 60) if title_m else "Section visual"

    def _clean_generic_alt(match: re.Match[str]) -> str:
        prefix, quote, alt_val = match.group(1), match.group(2), match.group(3)
        if _GENERIC_ALT_RE.match(alt_val.strip()):
            return f"{prefix}{quote}{_html.escape(fallback_alt)}{quote}"
        return match.group(0)

    html = re.sub(
        r'(<img\b[^>]*?\balt\s*=\s*)(["\'])(.*?)\2',
        _clean_generic_alt,
        html,
        flags=re.IGNORECASE,
    )

    # 7. Strip any bare visible SITE_STUDIO_SHELL_* marker text leaked outside HTML comments
    html = strip_leaked_shell_marker_text(html)

    # 8. Sync mismatched mailto: hrefs to match their visible email text (preserving ?query strings)
    def _sync_mailto_href(match: re.Match[str]) -> str:
        pre, quote, old_email, query, post, inner = (
            match.group(1),
            match.group(2),
            match.group(3),
            match.group(4) or "",
            match.group(5),
            match.group(6),
        )
        vis_text = re.sub(r"<[^>]+>", "", inner).strip()
        if (
            re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", vis_text)
            and vis_text.lower() != old_email.strip().lower()
        ):
            return f"<a{pre}href={quote}mailto:{vis_text}{query}{quote}{post}>{inner}</a>"
        return match.group(0)

    html = re.sub(
        r'<a\b([^>]*?)\bhref\s*=\s*(["\'])mailto:([^"\'?]+)(\?[^"\']*)?\2([^>]*)>((?:(?!</a>)[\s\S])*?)</a>',
        _sync_mailto_href,
        html,
        flags=re.IGNORECASE,
    )

    # 9. Remove missing favicon.ico <link rel="icon"> tags when asset inventory is supplied
    if available_assets is not None:
        norm_assets_lower = {p.lstrip("./").lstrip("/").replace("\\", "/").lower() for p in available_assets}
        if "favicon.ico" not in norm_assets_lower:
            def _drop_missing_favicon(match: re.Match[str]) -> str:
                tag = match.group(0)
                rel_m = re.search(r'\brel\s*=\s*(?:(["\'])(.*?)\1|([^\s>]+))', tag, flags=re.IGNORECASE)
                href_m = re.search(r'\bhref\s*=\s*(?:(["\'])(.*?)\1|([^\s>]+))', tag, flags=re.IGNORECASE)
                if not rel_m or not href_m:
                    return tag
                rel_val = (rel_m.group(2) if rel_m.group(2) is not None else rel_m.group(3) or "").lower()
                href_val = (href_m.group(2) if href_m.group(2) is not None else href_m.group(3) or "").split("?", 1)[0].strip()
                href_norm = href_val.lstrip("./").lstrip("/").replace("\\", "/").lower()
                if "icon" in rel_val.split() and href_norm == "favicon.ico":
                    return ""
                return tag

            html = re.sub(r"[ \t]*<link\b[^>]*>[ \t]*\r?\n?", _drop_missing_favicon, html, flags=re.IGNORECASE)

    # 10. Close missing </body> / </html> tags (and pull back markup appended after </html>) on full HTML docs only
    low_html = html.lower()
    if ("<!doctype" in low_html or "<html" in low_html) and not is_shared_shell_partial_content(html):
        close_matches = list(re.finditer(r"(?:</body\s*>\s*)?</html\s*>", html, flags=re.IGNORECASE))
        relocated_trailing = False
        if close_matches:
            last_close = close_matches[-1]
            before_low = low_html[: last_close.start()]
            in_script = before_low.count("<script") > before_low.count("</script")
            trailing = html[last_close.end() :].strip()
            if trailing and not in_script:
                html = html[: last_close.start()].rstrip() + "\n" + trailing + "\n</body>\n</html>\n"
                relocated_trailing = True
        if not relocated_trailing:
            if "<body" in low_html and "</body>" not in low_html:
                if "</html>" in low_html:
                    html = re.sub(r"(</html\s*>)", r"\n</body>\n\1", html, count=1, flags=re.IGNORECASE)
                else:
                    html = html.rstrip() + "\n</body>"
                low_html = html.lower()
            if "</html>" not in low_html:
                html = html.rstrip() + "\n</html>\n"

    return html


_BARE_SHELL_MARKER_RE = re.compile(r"\s*SITE_STUDIO_SHELL_(?:HEADER|FOOTER)_(?:START|END)\s*", re.IGNORECASE)


def strip_leaked_shell_marker_text(html: str) -> str:
    """Remove bare visible SITE_STUDIO_SHELL_* marker tokens while preserving valid <!-- ... --> comments."""
    if not html or "SITE_STUDIO_SHELL_" not in html:
        return html
    # Preserve real HTML comments by splitting around <!-- ... -->
    parts = re.split(r"(<!--[\s\S]*?-->)", html)
    for i in range(0, len(parts), 2):
        if "SITE_STUDIO_SHELL_" in parts[i]:
            parts[i] = _BARE_SHELL_MARKER_RE.sub("\n", parts[i])
    return "".join(parts)


def _strip_shell_comments_and_markers_from_soup(soup: Any) -> str:
    """Serialize a BeautifulSoup shell block with zero duplicate comments or bare marker text."""
    from bs4 import Comment

    for node in list(soup.find_all(string=lambda t: isinstance(t, Comment))):
        if "SITE_STUDIO_SHELL_" in str(node):
            node.extract()
    for text_node in list(soup.find_all(string=lambda t: not isinstance(t, Comment))):
        if "SITE_STUDIO_SHELL_" in str(text_node):
            cleaned_txt = _BARE_SHELL_MARKER_RE.sub("", str(text_node))
            if cleaned_txt.strip():
                text_node.replace_with(cleaned_txt)
            else:
                text_node.extract()
    inner = "".join(str(node) for node in soup.contents if str(node).strip() != "")
    inner = re.sub(r"<!--\s*SITE_STUDIO_SHELL_(?:HEADER|FOOTER)_(?:START|END)\s*-->", "", inner, flags=re.IGNORECASE)
    inner = _BARE_SHELL_MARKER_RE.sub("", inner)
    return inner.strip()


# ---------------------------------------------------------------------------
# Live Editor integration: partial detection, extraction, preview wrap & sync
# ---------------------------------------------------------------------------

_SHELL_HEADER_BLOCK_RE = re.compile(
    r"<!--\s*SITE_STUDIO_SHELL_HEADER_START\s*-->[\s\S]*?<!--\s*SITE_STUDIO_SHELL_HEADER_END\s*-->",
    re.IGNORECASE,
)
_SHELL_FOOTER_BLOCK_RE = re.compile(
    r"<!--\s*SITE_STUDIO_SHELL_FOOTER_START\s*-->[\s\S]*?<!--\s*SITE_STUDIO_SHELL_FOOTER_END\s*-->",
    re.IGNORECASE,
)
_STUDIO_CUSTOM_COLORS_RE = re.compile(
    r'\s*<style\b[^>]*\bid=["\']studio-custom-colors["\'][^>]*>[\s\S]*?</style\s*>\s*',
    re.IGNORECASE,
)


def is_shared_shell_partial_path(path: str) -> bool:
    """Return True if path points to a standalone shared navbar/footer HTML partial."""
    norm = str(path or "").replace("\\", "/").strip().lstrip("/").lower()
    if not norm:
        return False
    base = posixpath.basename(norm)
    if "/partials/" in f"/{norm}" and base in ("navbar.html", "footer.html", "header.html"):
        return True
    return False


def is_shared_shell_partial_content(html: str, path: str = "") -> bool:
    """Return True when HTML is a shared-shell partial fragment rather than a full page."""
    if is_shared_shell_partial_path(path):
        return True
    if not html:
        return False
    low = html.lower()
    if "<!doctype" in low or "<html" in low:
        return False
    return bool(
        _SHELL_HEADER_BLOCK_RE.search(html)
        or _SHELL_FOOTER_BLOCK_RE.search(html)
        or 'data-ss-shell="header"' in low
        or 'data-ss-shell="footer"' in low
    )


def strip_studio_custom_colors_block(html: str) -> str:
    """Remove accidentally injected <style id='studio-custom-colors'> blocks from fragments."""
    if not html or "studio-custom-colors" not in html.lower():
        return html
    return _STUDIO_CUSTOM_COLORS_RE.sub("\n", html).strip() + "\n"


def has_shared_shell_markers(files_dict: dict[str, str]) -> bool:
    """Return True if any HTML file in the archive uses AI Site Studio shared shell markers."""
    for fname, content in (files_dict or {}).items():
        if not str(fname).lower().endswith((".html", ".htm")):
            continue
        if isinstance(content, str) and (
            "SITE_STUDIO_SHELL_HEADER_START" in content
            or "SITE_STUDIO_SHELL_FOOTER_START" in content
            or is_shared_shell_partial_path(fname)
        ):
            return True
    return False


def _clean_ws(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def extract_shared_shell_header_fields(html: str) -> dict[str, Any]:
    """Extract accurate Navbar/Header fields from shared-shell markup without gluing monogram + name."""
    if not html or ("ss-header" not in html and "data-ss-shell=\"header\"" not in html):
        return {}
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    header = soup.find("header", class_=re.compile(r"\bss-header\b")) or soup.find(attrs={"data-ss-shell": "header"})
    if not header:
        return {}

    brand_text_el = header.select_one(".ss-brand-text")
    brand_mark_el = header.select_one(".ss-brand-mark")
    brand_name = _clean_ws(brand_text_el.get_text()) if brand_text_el else ""
    logo_text = _clean_ws(brand_mark_el.get_text()) if brand_mark_el else ""

    if not brand_name:
        brand_el = header.select_one("[data-ss-brand]") or header.select_one(".ss-brand")
        if brand_el:
            clone_parts = [
                _clean_ws(child.get_text())
                for child in brand_el.find_all(recursive=False)
                if "ss-brand-mark" not in (child.get("class") or [])
            ]
            brand_name = _clean_ws(" ".join(p for p in clone_parts if p))

    nav_links: list[str] = []
    for a in header.select("nav .ss-nav-link, nav [data-ss-nav-link], .ss-nav-list a"):
        txt = _clean_ws(a.get_text())
        if txt:
            nav_links.append(txt)

    cta_el = header.select_one("[data-ss-nav-cta], .ss-cta-btn")
    cta_text = _clean_ws(cta_el.get_text()) if cta_el else ""
    cta_link = (cta_el.get("href") or "").strip() if cta_el else ""
    sticky_glass = header.get("data-ss-sticky") != "false"

    return {
        "has_shell_header": True,
        "brandName": brand_name,
        "logoText": logo_text,
        "navLinks": nav_links,
        "ctaText": cta_text,
        "ctaLink": cta_link,
        "stickyGlass": sticky_glass,
    }


def extract_shared_shell_footer_fields(html: str) -> dict[str, Any]:
    """Extract accurate Footer fields from shared-shell markup."""
    if not html or ("ss-footer" not in html and "data-ss-shell=\"footer\"" not in html):
        return {}
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    footer = soup.find("footer", class_=re.compile(r"\bss-footer\b")) or soup.find(attrs={"data-ss-shell": "footer"})
    if not footer:
        return {}

    brand_text_el = footer.select_one(".ss-brand-text")
    copy_el = footer.select_one(".ss-footer-copy")
    meta_els = footer.select(".ss-footer-bottom .ss-footer-meta")
    phone_el = footer.select_one('a[href^="tel:"]')
    email_el = footer.select_one('a[href^="mailto:"]')

    copyright_text = _clean_ws(meta_els[0].get_text()) if meta_els else ""
    return {
        "has_shell_footer": True,
        "brandName": _clean_ws(brand_text_el.get_text()) if brand_text_el else "",
        "tagline": _clean_ws(copy_el.get_text()) if copy_el else "",
        "copyright": copyright_text,
        "phone": _clean_ws(phone_el.get_text()) if phone_el else "",
        "email": _clean_ws(email_el.get_text()) if email_el else "",
    }


def wrap_shell_partial_for_preview(partial_html: str, rel_path: str = "", index_html: str = "") -> str:
    """Wrap a standalone navbar/footer partial fragment so it previews with shell.css & shell.js."""
    clean_fragment = strip_studio_custom_colors_block(partial_html)
    is_footer = "ss-footer" in clean_fragment or "footer" in posixpath.basename(rel_path or "").lower()
    title = "Footer Preview" if is_footer else "Navbar Preview"

    # Pull page palette & custom color styles from index.html so the partial matches the site theme
    extra_styles = ""
    if index_html:
        pal_m = re.search(
            r'<link\b[^>]*id=["\']studio-approved-palette["\'][^>]*>',
            index_html,
            flags=re.IGNORECASE,
        )
        if pal_m:
            extra_styles += f"\n  {pal_m.group(0)}"
        cc_m = re.search(
            r'<style\b[^>]*id=["\']studio-custom-colors["\'][^>]*>[\s\S]*?</style\s*>',
            index_html,
            flags=re.IGNORECASE,
        )
        if cc_m:
            extra_styles += f"\n  {cc_m.group(0)}"

    hint_text = (
        "Shared Footer Partial — changes saved here automatically update every page on your site."
        if is_footer
        else "Shared Navbar Partial — changes saved here automatically update every page on your site."
    )
    spacer = (
        '<div style="padding: 48px 24px; text-align: center; color: #64748b; font-size: 14px;">'
        f"{_html.escape(hint_text)}</div>"
    )
    body_inner = f"{spacer}\n{clean_fragment}" if is_footer else f"{clean_fragment}\n{spacer}"

    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="UTF-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f"  <title>{title}</title>\n"
        '  <link rel="preconnect" href="https://fonts.googleapis.com">\n'
        '  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
        '  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Manrope:wght@600;700;800&display=swap" rel="stylesheet">'
        f"{extra_styles}\n"
        f'  <link rel="stylesheet" id="{SHELL_CSS_TAG_ID}" href="{SHELL_CSS_PATH}">\n'
        '  <style>body.ss-partial-preview { margin: 0; min-height: 100vh; background: #f8fafc; font-family: Inter, system-ui, sans-serif; display: flex; flex-direction: column; justify-content: flex-start; }</style>\n'
        "</head>\n"
        '<body class="ss-partial-preview">\n'
        f"{body_inner}\n"
        f'  <script id="{SHELL_JS_TAG_ID}" src="{SHELL_JS_PATH}" defer></script>\n'
        "</body>\n"
        "</html>\n"
    )


def _sync_active_state_in_shell_block(block_html: str, target_filename: str, is_header: bool) -> str:
    """Update is-active / aria-current on [data-ss-nav-link] for a specific page without touching CTAs."""
    if not block_html:
        return block_html
    from bs4 import BeautifulSoup

    page_base = posixpath.basename(str(target_filename or "index.html").replace("\\", "/")).lower()
    if not page_base or page_base in ("navbar.html", "footer.html", "header.html"):
        page_base = "index.html"

    soup = BeautifulSoup(block_html, "html.parser")
    for link in soup.select("[data-ss-nav-link]"):
        raw_target = (link.get("data-ss-page") or link.get("href") or "").split("#")[0].split("?")[0]
        target_base = posixpath.basename(raw_target.replace("\\", "/")).lower()
        is_current = bool(target_base) and target_base == page_base
        cls = [c for c in (link.get("class") or []) if c != "is-active"]
        if is_current:
            cls.append("is-active")
            if is_header:
                link["aria-current"] = "page"
        else:
            link.attrs.pop("aria-current", None)
        link["class"] = cls

    for cta in soup.select("[data-ss-nav-cta]"):
        raw_target = (cta.get("data-ss-page") or cta.get("href") or "").split("#")[0].split("?")[0]
        target_base = posixpath.basename(raw_target.replace("\\", "/")).lower()
        is_current = bool(target_base) and target_base == page_base
        cls = [c for c in (cta.get("class") or []) if c not in ("is-active", "is-current-page")]
        if is_current:
            cls.append("is-current-page")
        cta.attrs.pop("aria-current", None)
        cta["class"] = cls

    marker_start = "<!-- SITE_STUDIO_SHELL_HEADER_START -->" if is_header else "<!-- SITE_STUDIO_SHELL_FOOTER_START -->"
    marker_end = "<!-- SITE_STUDIO_SHELL_HEADER_END -->" if is_header else "<!-- SITE_STUDIO_SHELL_FOOTER_END -->"
    inner = _strip_shell_comments_and_markers_from_soup(soup)
    return f"{marker_start}\n{inner}\n{marker_end}"


def _sync_nav_ul_links(ul_tag: Any, new_labels: list[str], link_class: str, soup: Any, *, include_aria_current: bool) -> None:
    """Update, add, or remove <li><a> items inside a shared-shell nav list while preserving hrefs/pages."""
    if not ul_tag:
        return
    existing_items = ul_tag.find_all("li", recursive=False)
    existing_meta: list[tuple[str, str, bool]] = []
    for li in existing_items:
        a = li.find("a")
        if not a:
            continue
        href = (a.get("href") or "#").strip()
        page = (a.get("data-ss-page") or href.split("#")[0]).strip()
        is_active = "is-active" in (a.get("class") or [])
        existing_meta.append((href, page, is_active))

    # Build lookup by normalized label so deleting/reordering links keeps exact hrefs/pages
    label_to_meta: dict[str, tuple[str, str, bool]] = {}
    for li in existing_items:
        a = li.find("a")
        if not a:
            continue
        lbl_key = _clean_ws(a.get_text()).lower()
        href = (a.get("href") or "#").strip()
        page = (a.get("data-ss-page") or href.split("#")[0]).strip()
        is_active = "is-active" in (a.get("class") or [])
        if lbl_key and lbl_key not in label_to_meta:
            label_to_meta[lbl_key] = (href, page, is_active)

    used_indices: set[int] = set()
    ul_tag.clear()
    for idx, raw_label in enumerate(new_labels):
        label = str(raw_label or "").strip()
        if not label:
            continue
        lbl_key = label.lower()
        if lbl_key in label_to_meta:
            href, page, is_active = label_to_meta[lbl_key]
            for m_idx, meta in enumerate(existing_meta):
                if meta[0] == href and meta[1] == page and m_idx not in used_indices:
                    used_indices.add(m_idx)
                    break
        elif idx < len(existing_meta) and idx not in used_indices:
            href, page, is_active = existing_meta[idx]
            used_indices.add(idx)
        else:
            slug = re.sub(r"[^a-z0-9]+", "-", lbl_key).strip("-") or f"page-{idx + 1}"
            href = f"#{slug}"
            page = ""
            is_active = False
        li = soup.new_tag("li")
        a = soup.new_tag("a", href=href)
        cls = [link_class]
        if is_active:
            cls.append("is-active")
        a["class"] = cls
        a["data-ss-nav-link"] = "true"
        if page:
            a["data-ss-page"] = page
        if include_aria_current and is_active:
            a["aria-current"] = "page"
        a.string = label
        li.append(a)
        ul_tag.append(li)


def _apply_header_edits_to_block(
    block_html: str,
    *,
    brand_name: str | None = None,
    logo_text: str | None = None,
    nav_links: list[str] | None = None,
    cta_text: str | None = None,
    cta_link: str | None = None,
    sticky_glass: bool | None = None,
) -> tuple[str, bool, set[str]]:
    """Apply deterministic DOM edits to a shared-shell header+drawer block."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(block_html, "html.parser")
    changed = False
    handled: set[str] = set()

    if brand_name is not None:
        new_bn = brand_name.strip()
        if new_bn:
            for el in soup.select(".ss-brand-text"):
                if _clean_ws(el.get_text()) != new_bn:
                    el.string = new_bn
                    changed = True
            for brand_a in soup.select("[data-ss-brand], .ss-brand"):
                target_aria = f"{new_bn} Home"
                if brand_a.get("aria-label") != target_aria:
                    brand_a["aria-label"] = target_aria
                    changed = True
            handled.add("brandName")

    if logo_text is not None:
        new_lt = logo_text.strip()
        if new_lt:
            for el in soup.select(".ss-brand-mark"):
                if _clean_ws(el.get_text()) != new_lt:
                    el.string = new_lt
                    changed = True
            handled.add("logoText")

    if isinstance(nav_links, list) and any(str(x or "").strip() for x in nav_links):
        clean_labels = [str(x or "").strip() for x in nav_links if str(x or "").strip()]
        desk_ul = soup.select_one("header .ss-nav-list")
        draw_ul = soup.select_one("#ssMobileDrawer .ss-drawer-list")
        if desk_ul:
            old_labels = [_clean_ws(a.get_text()) for a in desk_ul.select("a")]
            if old_labels != clean_labels:
                _sync_nav_ul_links(desk_ul, clean_labels, "ss-nav-link", soup, include_aria_current=True)
                changed = True
        if draw_ul:
            old_d_labels = [_clean_ws(a.get_text()) for a in draw_ul.select("a")]
            if old_d_labels != clean_labels:
                _sync_nav_ul_links(draw_ul, clean_labels, "ss-drawer-link", soup, include_aria_current=True)
                changed = True
        handled.add("navLinks")

    if cta_text is not None:
        new_ct = cta_text.strip()
        if new_ct:
            ctas = soup.select("[data-ss-nav-cta], .ss-cta-btn")
            for el in ctas:
                if _clean_ws(el.get_text()) != new_ct:
                    el.string = new_ct
                    changed = True
            if ctas:
                handled.add("ctaText")

    if cta_link is not None:
        new_cl = cta_link.strip()
        if new_cl:
            ctas = soup.select("[data-ss-nav-cta], .ss-cta-btn")
            page_attr = posixpath.basename(new_cl.split("#")[0].split("?")[0]) if not new_cl.startswith("#") else ""
            for el in ctas:
                if el.get("href") != new_cl:
                    el["href"] = new_cl
                    changed = True
                if page_attr and el.get("data-ss-page") != page_attr:
                    el["data-ss-page"] = page_attr
                    changed = True
                elif not page_attr and el.get("data-ss-page"):
                    el.attrs.pop("data-ss-page", None)
                    changed = True
            if ctas:
                handled.add("ctaLink")

    if sticky_glass is not None:
        header = soup.select_one("header.ss-header, [data-ss-shell='header']")
        if header:
            want_attr = "true" if sticky_glass else "false"
            if header.get("data-ss-sticky") != want_attr:
                header["data-ss-sticky"] = want_attr
                if not sticky_glass:
                    header["style"] = "position: relative !important; backdrop-filter: none !important; -webkit-backdrop-filter: none !important;"
                else:
                    header.attrs.pop("style", None)
                changed = True
            handled.add("stickyGlass")

    inner = _strip_shell_comments_and_markers_from_soup(soup)
    updated_block = f"<!-- SITE_STUDIO_SHELL_HEADER_START -->\n{inner}\n<!-- SITE_STUDIO_SHELL_HEADER_END -->"
    return updated_block, changed, handled


def _apply_footer_edits_to_block(
    block_html: str,
    *,
    brand_name: str | None = None,
    tagline: str | None = None,
    copyright_text: str | None = None,
    nav_links: list[str] | None = None,
    phone: str | None = None,
    email: str | None = None,
) -> tuple[str, bool, set[str]]:
    """Apply deterministic DOM edits to a shared-shell footer block."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(block_html, "html.parser")
    changed = False
    handled: set[str] = set()

    if brand_name is not None:
        new_bn = brand_name.strip()
        if new_bn:
            for el in soup.select(".ss-brand-text"):
                if _clean_ws(el.get_text()) != new_bn:
                    el.string = new_bn
                    changed = True
            for brand_a in soup.select("[data-ss-brand], .ss-brand"):
                target_aria = f"{new_bn} Home"
                if brand_a.get("aria-label") != target_aria:
                    brand_a["aria-label"] = target_aria
                    changed = True
            meta_els = soup.select(".ss-footer-bottom .ss-footer-meta")
            if len(meta_els) >= 2 and _clean_ws(meta_els[1].get_text()) != new_bn:
                meta_els[1].string = new_bn
                changed = True
            handled.add("footer_brandName")

    if tagline is not None:
        new_tg = tagline.strip()
        if new_tg:
            copy_el = soup.select_one(".ss-footer-copy")
            if copy_el:
                if _clean_ws(copy_el.get_text()) != new_tg:
                    copy_el.string = new_tg
                    changed = True
                handled.add("footer_tagline")

    if copyright_text is not None:
        new_cp = copyright_text.strip()
        if new_cp:
            meta_els = soup.select(".ss-footer-bottom .ss-footer-meta")
            if meta_els:
                if _clean_ws(meta_els[0].get_text()) != new_cp:
                    meta_els[0].clear()
                    ym = re.search(r"\b(20\d{2})\b", new_cp)
                    if ym:
                        meta_els[0].append(new_cp[:ym.start()])
                        yr_span = soup.new_tag("span", id="ssCurrentYear")
                        yr_span.string = ym.group(1)
                        meta_els[0].append(yr_span)
                        meta_els[0].append(new_cp[ym.end():])
                    else:
                        meta_els[0].string = new_cp
                    changed = True
                handled.add("footer_copyright")

    if isinstance(nav_links, list) and any(str(x or "").strip() for x in nav_links):
        clean_labels = [str(x or "").strip() for x in nav_links if str(x or "").strip()]
        ftr_ul = soup.select_one(".ss-footer-links")
        if ftr_ul:
            old_labels = [_clean_ws(a.get_text()) for a in ftr_ul.select("a")]
            if old_labels != clean_labels:
                _sync_nav_ul_links(ftr_ul, clean_labels, "ss-footer-link", soup, include_aria_current=False)
                changed = True

    if phone is not None:
        new_ph = phone.strip()
        if new_ph:
            tel_clean = re.sub(r"[^\d+]", "", new_ph)
            for a in soup.select('a[href^="tel:"]'):
                if _clean_ws(a.get_text()) != new_ph:
                    a.string = new_ph
                    changed = True
                if tel_clean and a.get("href") != f"tel:{tel_clean}":
                    a["href"] = f"tel:{tel_clean}"
                    changed = True
                handled.add("footer_phone")

    if email is not None:
        new_em = email.strip()
        if new_em:
            for a in soup.select('a[href^="mailto:"]'):
                if _clean_ws(a.get_text()) != new_em:
                    a.string = new_em
                    changed = True
                if a.get("href") != f"mailto:{new_em}":
                    a["href"] = f"mailto:{new_em}"
                    changed = True
                handled.add("footer_email")

    inner = _strip_shell_comments_and_markers_from_soup(soup)
    updated_block = f"<!-- SITE_STUDIO_SHELL_FOOTER_START -->\n{inner}\n<!-- SITE_STUDIO_SHELL_FOOTER_END -->"
    return updated_block, changed, handled


def apply_shared_shell_edits_and_sync(
    files_dict: dict[str, str],
    *,
    business_name: str | None = None,
    navbar_edits: dict[str, Any] | None = None,
    footer_edits: dict[str, Any] | None = None,
    contact_email: str | None = None,
    contact_phone: str | None = None,
) -> tuple[set[str], set[str]]:
    """Edit canonical shared navbar/footer partials and propagate them to every HTML page."""
    if not has_shared_shell_markers(files_dict):
        return set(), set()

    updated_files: set[str] = set()
    handled_fields: set[str] = set()

    nav_partial_key = next(
        (k for k in files_dict if is_shared_shell_partial_path(k) and posixpath.basename(k.replace("\\", "/")).lower() == "navbar.html"),
        None,
    )
    ftr_partial_key = next(
        (k for k in files_dict if is_shared_shell_partial_path(k) and posixpath.basename(k.replace("\\", "/")).lower() == "footer.html"),
        None,
    )

    # First, heal any accidentally leaked <style id="studio-custom-colors"> on partial fragments
    # AND remove any bare visible SITE_STUDIO_SHELL_* marker text across every HTML file.
    for p_key in (nav_partial_key, ftr_partial_key):
        if p_key and p_key in files_dict:
            cleaned = strip_leaked_shell_marker_text(strip_studio_custom_colors_block(files_dict[p_key]))
            if cleaned != files_dict[p_key]:
                files_dict[p_key] = cleaned
                updated_files.add(p_key)
    for fk in list(files_dict):
        if str(fk).lower().endswith((".html", ".htm")) and "SITE_STUDIO_SHELL_" in str(files_dict[fk]):
            cleaned_fk = strip_leaked_shell_marker_text(files_dict[fk])
            if cleaned_fk != files_dict[fk]:
                files_dict[fk] = cleaned_fk
                updated_files.add(fk)

    full_html_keys = sorted(
        k for k in files_dict
        if str(k).lower().endswith((".html", ".htm"))
        and not is_shared_shell_partial_path(k)
        and posixpath.basename(str(k).replace("\\", "/")).lower() not in ("watermark-license.html", "commercial-license.html", "license.html")
    )

    # Locate canonical header block
    header_block = None
    if nav_partial_key and nav_partial_key in files_dict:
        hm = _SHELL_HEADER_BLOCK_RE.search(files_dict[nav_partial_key])
        if hm:
            header_block = hm.group(0)
    if not header_block:
        for fk in full_html_keys:
            hm = _SHELL_HEADER_BLOCK_RE.search(files_dict[fk])
            if hm:
                header_block = hm.group(0)
                break

    # Locate canonical footer block
    footer_block = None
    if ftr_partial_key and ftr_partial_key in files_dict:
        fm = _SHELL_FOOTER_BLOCK_RE.search(files_dict[ftr_partial_key])
        if fm:
            footer_block = fm.group(0)
    if not footer_block:
        for fk in full_html_keys:
            fm = _SHELL_FOOTER_BLOCK_RE.search(files_dict[fk])
            if fm:
                footer_block = fm.group(0)
                break

    nav_d = navbar_edits if isinstance(navbar_edits, dict) else {}
    ftr_d = footer_edits if isinstance(footer_edits, dict) else {}
    nav_brand = (nav_d.get("brandName") or business_name or "").strip() or None if (nav_d.get("brandName") or business_name) else None
    nav_logo = (nav_d.get("logoText") or nav_d.get("logo_text") or "").strip() or None if ("logoText" in nav_d or "logo_text" in nav_d) else None
    nav_links = nav_d.get("navLinks") or nav_d.get("nav_links") if ("navLinks" in nav_d or "nav_links" in nav_d) else None
    nav_cta_text = (nav_d.get("ctaText") or nav_d.get("cta_text") or "").strip() or None if ("ctaText" in nav_d or "cta_text" in nav_d) else None
    nav_cta_link = (nav_d.get("ctaLink") or nav_d.get("cta_link") or "").strip() or None if ("ctaLink" in nav_d or "cta_link" in nav_d) else None
    nav_sticky = nav_d.get("stickyGlass") if "stickyGlass" in nav_d else None

    header_changed = False
    if header_block and (nav_d or business_name):
        new_hdr, h_chg, h_handled = _apply_header_edits_to_block(
            header_block,
            brand_name=nav_brand,
            logo_text=nav_logo,
            nav_links=nav_links if isinstance(nav_links, list) else None,
            cta_text=nav_cta_text,
            cta_link=nav_cta_link,
            sticky_glass=bool(nav_sticky) if nav_sticky is not None else None,
        )
        handled_fields.update(h_handled)
        if h_chg:
            header_block = new_hdr
            header_changed = True
            if nav_partial_key:
                p_synced = _sync_active_state_in_shell_block(header_block, "index.html", is_header=True)
                files_dict[nav_partial_key] = p_synced + "\n"
                updated_files.add(nav_partial_key)

    ftr_brand = (ftr_d.get("brandName") or ("" if ftr_d else business_name) or "").strip() or None
    ftr_tagline = (ftr_d.get("tagline") or "").strip() or None if "tagline" in ftr_d else None
    ftr_copy = (ftr_d.get("copyright") or "").strip() or None if "copyright" in ftr_d else None
    ftr_phone = (ftr_d.get("phone") or contact_phone or "").strip() or None if ("phone" in ftr_d or contact_phone) else None
    ftr_email = (ftr_d.get("email") or contact_email or "").strip() or None if ("email" in ftr_d or contact_email) else None

    footer_changed = False
    if footer_block and (ftr_d or business_name or contact_phone or contact_email or (isinstance(nav_links, list) and nav_links)):
        new_ftr, f_chg, f_handled = _apply_footer_edits_to_block(
            footer_block,
            brand_name=ftr_brand,
            tagline=ftr_tagline,
            copyright_text=ftr_copy,
            nav_links=nav_links if (header_changed and isinstance(nav_links, list)) else None,
            phone=ftr_phone,
            email=ftr_email,
        )
        handled_fields.update(f_handled)
        if f_chg:
            footer_block = new_ftr
            footer_changed = True
            if ftr_partial_key:
                p_synced = _sync_active_state_in_shell_block(footer_block, "index.html", is_header=False)
                files_dict[ftr_partial_key] = p_synced + "\n"
                updated_files.add(ftr_partial_key)

    # Propagate any updated header/footer block to EVERY full HTML page with per-page active links
    if header_changed or footer_changed:
        for fk in full_html_keys:
            src = files_dict[fk]
            page_name = posixpath.basename(str(fk).replace("\\", "/"))
            updated = src
            if header_changed and header_block and _SHELL_HEADER_BLOCK_RE.search(updated):
                page_hdr = _sync_active_state_in_shell_block(header_block, page_name, is_header=True)
                updated = _SHELL_HEADER_BLOCK_RE.sub(lambda _m: page_hdr, updated, count=1)
            if footer_changed and footer_block and _SHELL_FOOTER_BLOCK_RE.search(updated):
                page_ftr = _sync_active_state_in_shell_block(footer_block, page_name, is_header=False)
                updated = _SHELL_FOOTER_BLOCK_RE.sub(lambda _m: page_ftr, updated, count=1)
            if updated != src:
                files_dict[fk] = updated
                updated_files.add(fk)

    return updated_files, handled_fields
