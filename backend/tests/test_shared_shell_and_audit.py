"""Regression tests for shared default Navbar/Footer shell and hardened audits."""

import io
import pytest

from app.services.package_integrity import ProjectZipFile, package_reference_issues
from app.services.release_audit_agent import ReleaseAuditAgent
from app.services.shared_shell import (
    FOOTER_MARKER,
    NAVBAR_MARKER,
    SHELL_CSS_PATH,
    SHELL_JS_PATH,
    build_shared_shell,
    build_shell_prompt_contract,
    contrast_ratio,
    derive_shell_tokens,
    heal_common_static_html_bugs,
    inject_shared_shell_into_pages,
    inspect_css_integrity,
)
from app.services.site_compiler import normalize_multi_page_navigation, run_comprehensive_audit
from app.services.studio_service import _enforce_design_palette, _enforce_multipage_navigation


SAMPLE_PAGES_PLAN = [
    {"name": "Home", "filename": "index.html"},
    {"name": "About Us", "filename": "about.html"},
    {"name": "Services", "filename": "services.html"},
    {"name": "Careers", "filename": "careers.html"},
    {"name": "Contact", "filename": "contact.html"},
]


@pytest.mark.parametrize(
    "ds",
    [
        {"background": "#FFFFFF", "surface": "#F8FAFC", "primary": "#0F172A", "accent": "#14B8A6"},
        {"background": "#0B0D13", "surface": "#131620", "primary": "#6366F1", "accent": "#38BDF8", "aesthetic_direction": "dark_luxe"},
        {"background": "#FFFFFF", "surface": "#F8FAFC", "primary": "#2563EB", "accent": "#4F46E5"},
        {"background": "#FAF7F2", "surface": "#F1ECE2", "primary": "#9A3412", "accent": "#C2410C"},
    ],
)
def test_shell_tokens_guarantee_wcag_contrast(ds):
    tokens = derive_shell_tokens(ds)
    assert contrast_ratio(tokens["header_fg"], tokens["canvas"]) >= 4.5
    assert contrast_ratio(tokens["header_muted"], tokens["canvas"]) >= 4.5
    assert contrast_ratio(tokens["cta_fg"], tokens["cta_bg"]) >= 4.5
    assert contrast_ratio(tokens["footer_heading"], tokens["footer_bg"]) >= 4.5
    assert contrast_ratio(tokens["footer_fg"], tokens["footer_bg"]) >= 4.5
    assert contrast_ratio(tokens["footer_muted"], tokens["footer_bg"]) >= 4.5
    assert contrast_ratio(tokens["drawer_fg"], tokens["drawer_bg"]) >= 4.5
    assert inspect_css_integrity(build_shared_shell(
        brand_name="Fynbosys",
        page_list=SAMPLE_PAGES_PLAN,
        design_system=ds,
    ).shell_css, SHELL_CSS_PATH) == []


def test_shared_shell_injection_idempotent_and_preserves_cta():
    shell = build_shared_shell(
        brand_name="Fynbosys",
        page_list=SAMPLE_PAGES_PLAN,
        design_system={"background": "#FFFFFF", "primary": "#0F172A", "accent": "#14B8A6"},
        answers={"email": "info@fynbosys.com", "phone": "+1 916 776 6010", "address": "4208 N Freeway Blvd, Sacramento, CA"},
        logo_assets=[{"path": "/assets/logo.png", "alt": "Fynbosys"}],
        available_assets={"assets/hero.jpg"},  # logo.png intentionally absent!
    )
    contract = build_shell_prompt_contract(shell)
    assert NAVBAR_MARKER in contract
    assert FOOTER_MARKER in contract
    assert "partials/navbar.html" in contract
    assert "assets/css/shell.css" in contract
    # Missing logo must fall back cleanly to SVG mark + wordmark, NEVER broken /assets/logo.png
    assert shell.logo_path == ""
    assert "/assets/logo.png" not in shell.navbar_partial

    raw_pages = {
        "index.html": _enforce_design_palette(
            f"<!DOCTYPE html><html><head><title>Home</title><style>main{{padding:1rem}}</style></head>"
            f"<body>{NAVBAR_MARKER}<main><h1>Welcome</h1><img src=\"/assets/hero.jpg\" alt=\"Hero\"><p>{'X' * 500}</p></main>"
            f"{FOOTER_MARKER}</body></html>",
            {"background": "#FFFFFF", "primary": "#0F172A", "accent": "#14B8A6"},
        ),
        "about.html": _enforce_design_palette(
            f"<!DOCTYPE html><html><head><title>About</title></head><body>{NAVBAR_MARKER}<main><h1>About</h1><p>{'A' * 500}</p></main>{FOOTER_MARKER}</body></html>",
            {"background": "#FFFFFF", "primary": "#0F172A", "accent": "#14B8A6"},
        ),
        "services.html": _enforce_design_palette(
            f"<!DOCTYPE html><html><head><title>Services</title></head><body>{NAVBAR_MARKER}<main><h1>Services</h1><p>{'S' * 500}</p></main>{FOOTER_MARKER}</body></html>",
            {"background": "#FFFFFF", "primary": "#0F172A", "accent": "#14B8A6"},
        ),
        "careers.html": _enforce_design_palette(
            f"<!DOCTYPE html><html><head><title>Careers</title></head><body>{NAVBAR_MARKER}<main><h1>Careers</h1><p>{'C' * 500}</p></main>{FOOTER_MARKER}</body></html>",
            {"background": "#FFFFFF", "primary": "#0F172A", "accent": "#14B8A6"},
        ),
        "contact.html": _enforce_design_palette(
            "<!DOCTYPE html><html><head><title>Contact</title><style>main{padding:1rem}</style></head>"
            f"<body><header><nav><a href='index.html'>Stale</a></nav></header><aside class='mobile-drawer'></aside>"
            f"<main><h1>Contact</h1><p>{'Y' * 500}</p></main><footer>Old Footer</footer></body></html>",
            {"background": "#FFFFFF", "primary": "#0F172A", "accent": "#14B8A6"},
        ),
    }

    injected = inject_shared_shell_into_pages(raw_pages, shell, available_assets={"assets/hero.jpg"})
    injected_twice = inject_shared_shell_into_pages(injected, shell, available_assets={"assets/hero.jpg"})
    assert injected == injected_twice

    # Shell CSS loads AFTER studio-approved-palette so global rules never override shell colors
    assert injected["index.html"].index("studio-approved-palette") < injected["index.html"].index("studio-shared-shell-css")
    assert injected["index.html"].count("studio-shared-shell-css") == 1
    assert injected["index.html"].count("studio-shared-shell-js") == 1
    assert 'src="assets/hero.jpg"' in injected["index.html"]
    assert "Stale" not in injected["contact.html"]
    assert "Old Footer" not in injected["contact.html"]

    # Contact CTA button must stay a CTA button, NOT get nav-link active!
    assert 'class="ss-cta-btn is-current-page" data-ss-nav-cta="true" data-ss-page="contact.html"' in injected["contact.html"]
    assert 'class="ss-nav-link is-active" data-ss-nav-link="true" data-ss-page="contact.html" aria-current="page"' in injected["contact.html"]
    assert 'id="ssMobileDrawer"' in injected["contact.html"]

    # Passing through normalize_multi_page_navigation must NOT break shell markup
    normalized, _ = normalize_multi_page_navigation(injected)
    assert 'class="ss-cta-btn is-current-page"' in normalized["contact.html"]

    # Full audit with strict_shell + asset_paths + css_files must pass cleanly
    shell_files = shell.as_files()
    all_assets = {"assets/hero.jpg", *shell_files.keys()}
    css_files = {k: v for k, v in shell_files.items() if k.endswith(".css")}
    audit = run_comprehensive_audit(
        normalized,
        [p["filename"] for p in SAMPLE_PAGES_PLAN],
        asset_paths=all_assets,
        css_files=css_files,
        strict_shell=True,
    )
    assert audit["status"] == "passed", audit["findings"]

    # Package ZIP reference check must resolve partials/navbar.html relative to package root
    with ProjectZipFile(io.BytesIO(), "w") as zf:
        for fname, doc in normalized.items():
            zf.writestr(fname, doc)
        for p in SAMPLE_PAGES_PLAN:
            if p["filename"] not in normalized:
                zf.writestr(p["filename"], "<html></html>")
        for sp, sc in shell_files.items():
            zf.writestr(sp, sc)
        zf.writestr("assets/hero.jpg", b"jpg")
        assert package_reference_issues(zf) == []


def test_design_palette_scopes_out_shared_shell():
    out = _enforce_design_palette(
        "<html><head></head><body></body></html>",
        {"background": "#FFFFFF", "primary": "#0F172A", "accent": "#14B8A6"},
    )
    assert ":not([data-ss-shell] *)" in out
    assert ":where(footer:not([data-ss-shell]))" in out


def test_audit_and_release_agent_catch_real_fynbosys_bugs():
    broken_html = """<!DOCTYPE html>
<html>
<head><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Careers</title></head>
<body>
<header>
  <img src="/assets/logo.png" alt="Logo">
  <nav><a class="nav-link active" aria-current="page" href="careers.html" class="nav-link">Careers</a></nav>
  <a class="nav-link active" href="contact.html" class="btn btn-primary">Contact Us</a>
  <button class="hamburger" aria-controls="mobileDrawer">Menu</button>
</header>
<main>
  <form data-studio-contact-form="true" onsubmit="alert('Demo Mode'); return false;"></form>
  <a href="mailto:sales@fynbosysssss.com">sales@fynbosys.com</a>
  <p>123 Serenity Avenue, Luxury District</p>
</main>
<footer>Footer</footer>
</body>
</html>"""
    broken_css = """
.nav-menu, .header-actions .btn { display: none; }
.hamburger { display: flex; }
"""
    audit = run_comprehensive_audit(
        {"careers.html": broken_html},
        ["careers.html"],
        asset_paths={"assets/css/careers.css"},
        css_files={"assets/css/careers.css": broken_css},
        strict_shell=True,
    )
    rules = {f["rule"] for f in audit["findings"]}
    assert audit["status"] == "warning"
    assert "duplicate_html_attribute" in rules
    assert "missing_aria_controls_target" in rules
    assert "fake_alert_handler" in rules
    assert "cta_active_nav_collision" in rules
    assert "mailto_text_mismatch" in rules
    assert "placeholder_content_leak" in rules
    assert "broken_local_reference" in rules
    assert "css_unwrapped_media_nav_hide" in rules
    assert "css_unwrapped_media_hamburger" in rules

    # ReleaseAuditAgent must auto-heal safe defects AND still fail on unhealed blockers
    healed = heal_common_static_html_bugs(broken_html, available_assets={"assets/logo.png"})
    assert 'onsubmit="alert' not in healed
    assert 'src="assets/logo.png"' in healed
    assert healed.count('class="') == 3  # 2 merged <a> tags + 1 <button> tag
    assert 'class="nav-link active"' in healed
    assert 'class="nav-link active btn btn-primary"' in healed


@pytest.mark.asyncio
async def test_release_audit_fails_on_broken_css_and_missing_drawer():
    agent = ReleaseAuditAgent()
    pages = {
        "index.html": (
            "<!DOCTYPE html><html><head><meta name='viewport' content='width=device-width,initial-scale=1.0'></head>"
            "<body><button aria-controls='missingDrawer'>Menu</button>"
            "<a href='mailto:wrong@fynbosysssss.com'>info@fynbosys.com</a></body></html>"
        )
    }
    *_, report = await agent.audit_and_fix_before_packaging(
        is_framework=False,
        pages=pages,
        backend_files={},
        react_files={},
        asset_paths=set(),
        css_files={"assets/css/index.css": ".nav-menu { display: none; }"},
    )
    assert report["passed"] is False
    assert len(report["findings"]) >= 3


def test_shared_shell_plan_cards_and_section_toggles():
    from app.services.shared_shell import default_shared_shell_plan, filter_redundant_shell_sections

    shell_plan = default_shared_shell_plan("multi_page")
    assert shell_plan["navbar"]["filename"] == "partials/navbar.html"
    assert shell_plan["footer"]["filename"] == "partials/footer.html"
    assert shell_plan["navbar"]["is_shared_partial"] is True
    assert shell_plan["footer"]["is_shared_partial"] is True

    # Redundant footer/navbar chips are stripped from regular page cards
    cleaned = filter_redundant_shell_sections([
        "Hero with mission statement",
        "Who We Are description",
        "Footer with quick links",
        "Sticky Navbar",
    ])
    assert cleaned == ["Hero with mission statement", "Who We Are description"]

    # Toggling off CTA, mobile drawer, tagline, and copyright must be respected in rendered output
    custom_config = {
        "navbar": {"selected_sections": ["Brand logo & wordmark", "Page navigation links"]},
        "footer": {"selected_sections": ["Quick navigation links"]},
    }
    shell = build_shared_shell(
        brand_name="Fynbosys",
        page_list=SAMPLE_PAGES_PLAN,
        design_system={"background": "#FFFFFF", "primary": "#0F172A", "accent": "#14B8A6"},
        answers={"email": "info@fynbosys.com", "phone": "+1 916 776 6010"},
        content_dict={"brand": {"tagline": "Enterprise software engineering."}},
        shell_config=custom_config,
    )
    assert "ss-cta-btn" not in shell.navbar_partial
    assert "ssMobileDrawer" not in shell.navbar_partial
    assert 'aria-current="page"' not in shell.navbar_partial
    assert "Enterprise software engineering." not in shell.footer_partial
    assert "info@fynbosys.com" not in shell.footer_partial
    assert "ss-footer-bottom" not in shell.footer_partial
    assert "ss-footer-links" in shell.footer_partial


def test_legacy_enforce_multipage_preserves_media_queries_and_aside_drawer():
    pages = {
        "index.html": """<!DOCTYPE html><html><head><style>
.nav-menu { display: flex; }
/* RESPONSIVE BREAKPOINTS */
@media (max-width: 768px) {
  .nav-menu { display: none; }
  .hamburger { display: flex; }
}
</style></head><body>
<header><nav><a href="index.html" class="nav-link active">Home</a><a href="contact.html" class="nav-link">Contact</a></nav>
<a href="contact.html" class="btn btn-primary">Contact Us</a></header>
<aside class="mobile-drawer"><a href="index.html" class="drawer-link active">Home</a><a href="contact.html" class="drawer-link">Contact</a></aside>
<footer>F</footer></body></html>""",
        "contact.html": """<!DOCTYPE html><html><head><style>body{margin:0}</style></head><body>
<header></header><aside class="mobile-drawer"></aside><footer>Old</footer></body></html>""",
    }
    synced = _enforce_multipage_navigation(pages, [{"name": "Home", "filename": "index.html"}, {"name": "Contact", "filename": "contact.html"}])
    # @media wrapper MUST stay intact!
    assert "@media (max-width: 768px)" in synced["contact.html"]
    assert inspect_css_integrity(
        synced["contact.html"].split("<style>")[1].split("</style>")[0],
        "contact.html",
    ) == []
    # CTA button must stay untouched and no duplicate class attributes
    assert 'class="btn btn-primary"' in synced["contact.html"]
    assert 'class="nav-link active" aria-current="page" href="contact.html" class=' not in synced["contact.html"]
    # Drawer synced even when it's an <aside>
    assert 'drawer-link active' in synced["contact.html"]
