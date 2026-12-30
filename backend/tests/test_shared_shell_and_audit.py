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
    healed_pages, *_, report = await agent.audit_and_fix_before_packaging(
        is_framework=False,
        pages=pages,
        backend_files={},
        react_files={},
        asset_paths=set(),
        css_files={"assets/css/index.css": ".nav-menu { display: none; }"},
    )
    assert "mailto:info@fynbosys.com" in healed_pages["index.html"]
    assert report["passed"] is False
    assert {f["rule"] for f in report["findings"]} == {
        "missing_aria_controls_target",
        "css_unwrapped_media_nav_hide",
    }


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


def test_d2fccd9b_regressions_fixed():
    from app.services.studio_service import (
        _extract_prompt_details,
        _sanitize_alt_text,
        _strip_broken_cross_page_fragments,
    )

    # 1. Pricing must NOT match "rs\n7" inside "careers\n7."; address must NOT match prose headings
    prompt = """
    Build a website for FYNBOSYS that will address the evolving needs of enterprises.
    Include pages: Home, Services, Careers
    7. Careers page should show openings.
    13. FINAL QUALITY EXPECTATION
    The finished website should look and feel like an established international enterprise software company.
    Email: sales@fynbosys.com
    Phone: +1-916-776-6010
    """
    facts = _extract_prompt_details(prompt)
    assert "pricing" not in facts
    assert "address" not in facts
    assert facts["contact_email"] == "sales@fynbosys.com"
    assert facts["contact_phone"] == "+1-916-776-6010"

    real_addr_facts = _extract_prompt_details("HQ Address: 4208 N Freeway Blvd, Suite 106, Sacramento, CA 95834")
    assert "4208 N Freeway Blvd" in real_addr_facts["address"]

    real_price_facts = _extract_prompt_details("Plans start at Rs. 1,499 per month or $29.")
    assert "Rs. 1,499 per month" in real_price_facts["pricing"]
    assert "$29" in real_price_facts["pricing"]

    # 2. Inline SVG data-URI fragment refs (%23wmGrad) must NOT be flagged as missing local files
    with ProjectZipFile(io.BytesIO(), "w") as zf:
        zf.writestr("index.html", '<link rel="stylesheet" href="assets/css/core.css">')
        zf.writestr(
            "assets/css/core.css",
            ".wm { background-image: url(\"data:image/svg+xml,%3Csvg%3E%3Ctext fill='url(%23wmGrad)'/%3E%3C/svg%3E\"); }",
        )
        assert package_reference_issues(zf) == []

    # 3. Same-page anchors on interior pages stay intact (careers.html -> #openings)
    pages = {
        "index.html": '<!DOCTYPE html><html><head></head><body><section id="hero">Hi</section></body></html>',
        "careers.html": (
            '<!DOCTYPE html><html><head></head><body>'
            '<a href="#openings">View Openings</a>'
            '<a href="#nonexistent">Missing</a>'
            '<section id="openings">Open</section>'
            '</body></html>'
        ),
        "services.html": '<!DOCTYPE html><html><head></head><body><a href="products.html#software-development">Dev</a><a href="products.html#real-id">Real</a></body></html>',
        "products.html": '<!DOCTYPE html><html><head></head><body><section id="real-id">OK</section></body></html>',
    }
    norm, _ = normalize_multi_page_navigation(pages)
    assert 'href="#openings"' in norm["careers.html"]
    assert 'href="index.html#nonexistent"' in norm["careers.html"]

    # 4. Dead cross-page #fragments are stripped cleanly while valid ones remain
    stripped = _strip_broken_cross_page_fragments(norm)
    assert 'href="products.html"' in stripped["services.html"]
    assert 'href="products.html#real-id"' in stripped["services.html"]

    # 5. Raw camera/WhatsApp/hash filenames in alt text get sanitized cleanly
    assert _sanitize_alt_text("WhatsApp Image 2026 12 18 at 3.21.45 PM", role="logo", brand_name="FYNBOSYS") == "FYNBOSYS logo"
    assert _sanitize_alt_text("mluvlrnosasxcea4gpgku9ry6", role="gallery", brand_name="FYNBOSYS") == "FYNBOSYS gallery"
    assert _sanitize_alt_text("FYNBOSYS enterprise dashboard", role="product", brand_name="FYNBOSYS") == "FYNBOSYS enterprise dashboard"


def test_shared_shell_editor_extract_wrap_and_sync_across_pages():
    from app.services.shared_shell import (
        apply_shared_shell_edits_and_sync,
        extract_shared_shell_footer_fields,
        extract_shared_shell_header_fields,
        inspect_html_quality,
        is_shared_shell_partial_content,
        wrap_shell_partial_for_preview,
    )

    sample_design = {"background": "#FFFFFF", "surface": "#F8FAFC", "primary": "#0F172A", "accent": "#14B8A6"}
    shell = build_shared_shell(
        brand_name="FYNBOSYS",
        page_list=SAMPLE_PAGES_PLAN,
        design_system=sample_design,
        answers={"cta": "Contact Us"},
        content_dict={"brand": {"phone": "+1-916-776-6010", "email": "sales@fynbosys.com", "tagline": "Enterprise software & consulting"}},
    )
    pages = {
        "index.html": '<!DOCTYPE html><html><head><title>Home</title><style id="studio-custom-colors">h1{color:#fff !important;}</style></head><body><!-- SITE_STUDIO_NAVBAR --><main><h1>Technology That Moves Businesses Forward.</h1></main><!-- SITE_STUDIO_FOOTER --></body></html>',
        "about.html": '<!DOCTYPE html><html><head><title>About</title></head><body><!-- SITE_STUDIO_NAVBAR --><main><h1>Who We Are</h1></main><!-- SITE_STUDIO_FOOTER --></body></html>',
        "services.html": '<!DOCTYPE html><html><head><title>Services</title></head><body><!-- SITE_STUDIO_NAVBAR --><main><h1>Enterprise Services</h1></main><!-- SITE_STUDIO_FOOTER --></body></html>',
        "portfolio.html": '<!DOCTYPE html><html><head><title>Portfolio</title></head><body><!-- SITE_STUDIO_NAVBAR --><main><h1>Work</h1></main><!-- SITE_STUDIO_FOOTER --></body></html>',
        "contact.html": '<!DOCTYPE html><html><head><title>Contact</title></head><body><!-- SITE_STUDIO_NAVBAR --><main><h1>Let us talk</h1></main><!-- SITE_STUDIO_FOOTER --></body></html>',
    }
    injected = inject_shared_shell_into_pages(pages, shell)

    files_dict = {
        **injected,
        # Simulate the leaked <style id="studio-custom-colors"> bug on partial fragments
        "partials/navbar.html": shell.navbar_partial + '\n<style id="studio-custom-colors">h1{color:#fff !important;}</style>\n',
        "partials/footer.html": shell.footer_partial + '\n<style id="studio-custom-colors">h1{color:#fff !important;}</style>\n',
    }

    # 1. Extraction separates monogram from brand name and preserves CTA link + tagline
    hdr_fields = extract_shared_shell_header_fields(files_dict["about.html"])
    assert hdr_fields["brandName"] == "FYNBOSYS"
    assert hdr_fields["logoText"] == "F"
    assert "Contact" in hdr_fields["navLinks"]
    assert hdr_fields["ctaText"] == "Contact Us"
    assert hdr_fields["ctaLink"] == "contact.html"

    ftr_fields = extract_shared_shell_footer_fields(files_dict["partials/footer.html"])
    assert ftr_fields["brandName"] == "FYNBOSYS"
    assert ftr_fields["tagline"] == "Enterprise software & consulting"
    assert ftr_fields["phone"] == "+1-916-776-6010"
    assert ftr_fields["email"] == "sales@fynbosys.com"

    # 2. Standalone partial detection & preview wrapping loads shell.css + shell.js + custom colors
    assert is_shared_shell_partial_content(files_dict["partials/navbar.html"], "navbar.html") is True
    assert is_shared_shell_partial_content(files_dict["index.html"], "index.html") is False
    wrapped = wrap_shell_partial_for_preview(files_dict["partials/navbar.html"], "partials/navbar.html", files_dict["index.html"])
    assert "assets/css/shell.css" in wrapped
    assert "assets/js/shell.js" in wrapped
    assert 'id="studio-custom-colors"' in wrapped
    assert wrapped.count("studio-custom-colors") == 1

    # 3. Editing navbar + footer syncs partials AND every full HTML page without leaking styles or breaking per-page active links
    updated, handled = apply_shared_shell_edits_and_sync(
        files_dict,
        business_name="NovaCore Systems",
        navbar_edits={
            "brandName": "NovaCore Systems",
            "logoText": "NC",
            "navLinks": ["Home", "Company", "Services", "Work", "Contact", "Blog"],
            "ctaText": "Book Demo",
            "ctaLink": "contact.html#demo",
            "stickyGlass": False,
        },
        footer_edits={
            "brandName": "NovaCore Systems",
            "tagline": "Modern cloud platforms for enterprise teams.",
            "copyright": "© 2027 NovaCore Systems. All rights reserved.",
            "phone": "+1-555-010-9999",
            "email": "hello@novacore.io",
        },
    )
    assert {"partials/navbar.html", "partials/footer.html", "index.html", "about.html", "services.html", "portfolio.html", "contact.html"}.issubset(updated)
    assert {"brandName", "logoText", "navLinks", "ctaText", "ctaLink", "stickyGlass", "footer_tagline", "footer_copyright", "footer_phone", "footer_email"}.issubset(handled)

    # Partials must NOT contain leaked <style id="studio-custom-colors">
    assert "studio-custom-colors" not in files_dict["partials/navbar.html"]
    assert "studio-custom-colors" not in files_dict["partials/footer.html"]

    # Every full page has the new brand, monogram, links, CTA, footer copy, phone, email, and correct active link
    for pg in ("index.html", "about.html", "services.html", "portfolio.html", "contact.html"):
        html_pg = files_dict[pg]
        assert "NovaCore Systems" in html_pg
        assert '<span aria-hidden="true" class="ss-brand-mark">NC</span>' in html_pg or '<span class="ss-brand-mark" aria-hidden="true">NC</span>' in html_pg
        assert ">Company<" in html_pg
        assert ">Blog<" in html_pg
        assert "Book Demo" in html_pg
        assert 'href="contact.html#demo"' in html_pg
        assert "Modern cloud platforms for enterprise teams." in html_pg
        assert "NovaCore Systems. All rights reserved." in html_pg
        assert "hello@novacore.io" in html_pg
        assert 'data-ss-sticky="false"' in html_pg
        assert inspect_html_quality(html_pg, pg) == []

    # Per-page active link preserved strictly on [data-ss-nav-link] (CTA never has is-active / aria-current)
    assert 'data-ss-page="about.html"' in files_dict["about.html"]
    assert 'aria-current="page"' in files_dict["about.html"]
    assert 'is-active" data-ss-nav-link="true" data-ss-page="about.html" aria-current="page"' in files_dict["about.html"] or 'aria-current="page" class="ss-nav-link is-active" data-ss-nav-link="true" data-ss-page="about.html"' in files_dict["about.html"]
    # <h1> on about.html must stay untouched!
    assert "<h1>Who We Are</h1>" in files_dict["about.html"]
    # Deleting a nav link preserves hrefs on untouched links
    updated2, _ = apply_shared_shell_edits_and_sync(
        files_dict,
        navbar_edits={"navLinks": ["Home", "Services", "Work", "Contact"]},
    )
    assert "about.html" in updated2
    assert ">Company<" not in files_dict["index.html"]
    assert 'href="services.html"' in files_dict["index.html"]
    assert 'href="careers.html"' in files_dict["index.html"]
    assert 'href="contact.html"' in files_dict["index.html"]

    # Repeated saves must NEVER leak bare visible SITE_STUDIO_SHELL_* marker text
    for i in range(3):
        apply_shared_shell_edits_and_sync(
            files_dict,
            navbar_edits={"brandName": f"NovaCore v{i}"},
            footer_edits={"tagline": f"Tagline v{i}"},
        )
    for key in ("partials/navbar.html", "partials/footer.html", "index.html", "about.html"):
        html_out = files_dict[key]
        assert inspect_html_quality(html_out, key) == []
        assert html_out.count("SITE_STUDIO_SHELL_HEADER_START") <= 1
        assert html_out.count("SITE_STUDIO_SHELL_HEADER_END") <= 1
        assert html_out.count("SITE_STUDIO_SHELL_FOOTER_START") <= 1
        assert html_out.count("SITE_STUDIO_SHELL_FOOTER_END") <= 1

    # Already-corrupted leaked marker text self-heals on save
    corrupted = files_dict["index.html"].replace(
        "<!-- SITE_STUDIO_SHELL_HEADER_START -->",
        "<!-- SITE_STUDIO_SHELL_HEADER_START -->\nSITE_STUDIO_SHELL_HEADER_START\nSITE_STUDIO_SHELL_HEADER_START",
    )
    files_dict["index.html"] = corrupted
    assert any(f["rule"] == "leaked_shell_marker_text" for f in inspect_html_quality(corrupted, "index.html"))
    apply_shared_shell_edits_and_sync(files_dict, navbar_edits={"brandName": "NovaCore Clean"})
    assert inspect_html_quality(files_dict["index.html"], "index.html") == []
    assert files_dict["index.html"].count("SITE_STUDIO_SHELL_HEADER_START") == 1


def test_generation_time_audit_and_auto_heal_catches_b2c1c8ec_defects():
    from app.services.shared_shell import (
        heal_common_static_js_bugs,
        inspect_html_quality,
        inspect_js_quality,
        sanitize_brand_name,
    )

    # 1. Brand name sanitizer strips plan-title suffixes
    assert sanitize_brand_name("FYNBOSYS Premium Corporate Website Plan") == "FYNBOSYS"
    assert sanitize_brand_name("NovaCore - Website Redesign Plan") == "NovaCore"
    shell = build_shared_shell(
        brand_name="FYNBOSYS Premium Corporate Website Plan",
        page_list=SAMPLE_PAGES_PLAN,
        design_system={"background": "#FFFFFF", "surface": "#F8FAFC", "primary": "#0A1F44", "accent": "#00AEEF"},
    )
    assert shell.brand_name == "FYNBOSYS"
    assert "Website Plan" not in shell.navbar_partial
    assert "Website Plan" not in shell.footer_partial

    # 2. Blocking alert() in split external JS asset is detected and healed cleanly
    bad_js = "if (file.size > max) { alert('File size exceeds 5MB limits.'); return; }"
    assert any(f["rule"] == "blocking_alert_call" for f in inspect_js_quality(bad_js, "assets/js/careers-1.js"))
    healed_js = heal_common_static_js_bugs(bad_js)
    assert inspect_js_quality(healed_js, "assets/js/careers-1.js") == []
    assert "formFeedback" in healed_js

    # 3. White-on-white hero override, empty img src, generic alt, and plan-title brand leak detected & healed
    light_css = {"assets/css/clients.css": ".hero-section { background: linear-gradient(180deg, #F8FAFC 0%, #FFFFFF 100%); }"}
    bad_html = (
        '<!DOCTYPE html><html><head><title>Clients – FYNBOSYS</title>'
        '<link rel="stylesheet" href="assets/css/clients.css">'
        '<style id="studio-custom-colors">'
        '/* [sec:hero] */\n'
        ':is(#hero, main > section:first-of-type) h1 { color: #ffffff !important; }\n'
        '/* [/sec:hero] */'
        '</style></head><body>'
        '<header><span class="ss-brand-text">FYNBOSYS</span></header>'
        '<main><section class="hero-section"><h1>Technology That Moves Businesses Forward.</h1>'
        '<img src="assets/hero.jpg" alt="Hero Background Image photo">'
        '<img id="modalProductImg" src="" alt=""></section></main>'
        '<footer>Footer</footer></body></html>'
    )
    findings = inspect_html_quality(bad_html, "clients.html", css_files=light_css)
    rules = {f["rule"] for f in findings}
    assert "invisible_white_hero_heading" in rules
    assert "empty_image_src" in rules
    assert "generic_image_alt" in rules

    healed_html = heal_common_static_html_bugs(bad_html, css_files=light_css)
    after_rules = {f["rule"] for f in inspect_html_quality(healed_html, "clients.html", css_files=light_css)}
    assert "invisible_white_hero_heading" not in after_rules
    assert "empty_image_src" not in after_rules
    assert "generic_image_alt" not in after_rules
    assert "data:image/svg+xml" in healed_html

    # 4. Duplicate H1 across homepage and interior page is flagged by run_comprehensive_audit
    audit = run_comprehensive_audit(
        {
            "index.html": '<!DOCTYPE html><html><head><title>Home</title></head><body><header><a href="index.html">Home</a></header><main><h1>Technology That Moves Businesses Forward.</h1></main><footer>F</footer></body></html>',
            "clients.html": '<!DOCTYPE html><html><head><title>Clients</title></head><body><header><a href="index.html">Home</a></header><main><h1>Technology That Moves Businesses Forward.</h1></main><footer>F</footer></body></html>',
        },
        ["index.html", "clients.html"],
        css_files=light_css,
        js_files={"assets/js/careers-1.js": bad_js},
        strict_shell=True,
    )
    audit_rules = {f.get("rule") for f in audit["findings"]}
    assert "duplicate_page_h1" in audit_rules
    assert "blocking_alert_call" in audit_rules
    assert audit["status"] != "passed"


def test_independent_footer_brand_and_safe_replace_all_contract():
    from app.services.shared_shell import (
        apply_shared_shell_edits_and_sync,
        extract_shared_shell_footer_fields,
        extract_shared_shell_header_fields,
    )

    shell = build_shared_shell(
        brand_name="NovaCorp",
        page_list=SAMPLE_PAGES_PLAN,
        design_system={"background": "#FFFFFF", "surface": "#F8FAFC", "primary": "#0A1F44", "accent": "#00AEEF"},
    )
    pages = {
        "index.html": '<!DOCTYPE html><html><head><title>Home</title></head><body><!-- SITE_STUDIO_NAVBAR --><main><h1>Welcome</h1></main><!-- SITE_STUDIO_FOOTER --></body></html>',
        "about.html": '<!DOCTYPE html><html><head><title>About</title></head><body><!-- SITE_STUDIO_NAVBAR --><main><h1>About</h1></main><!-- SITE_STUDIO_FOOTER --></body></html>',
    }
    files = {
        **inject_shared_shell_into_pages(pages, shell),
        "partials/navbar.html": shell.navbar_partial,
        "partials/footer.html": shell.footer_partial,
    }

    # Editing ONLY footer.brandName (with business_name=None) must NOT clobber navbar.brandName and vice versa
    updated, _ = apply_shared_shell_edits_and_sync(
        files,
        business_name=None,
        navbar_edits={"brandName": "NovaCorp"},
        footer_edits={"brandName": "NovaCorp Holdings LLC"},
    )
    assert "partials/footer.html" in updated
    assert extract_shared_shell_header_fields(files["index.html"])["brandName"] == "NovaCorp"
    assert extract_shared_shell_footer_fields(files["index.html"])["brandName"] == "NovaCorp Holdings LLC"
    assert extract_shared_shell_footer_fields(files["about.html"])["brandName"] == "NovaCorp Holdings LLC"

    # Also verify single-pass regex brand replacement never loops when new name contains old name
    import re
    sample = "<title>Nova</title><header>Nova</header><footer>Nova</footer>"
    out, count = re.subn(re.escape("Nova"), lambda _m: "Nova Technologies", sample)
    assert count == 3
    assert out == "<title>Nova Technologies</title><header>Nova Technologies</header><footer>Nova Technologies</footer>"


def test_cross_project_scan_defects_prevented_and_auto_healed():
    from app.services.shared_shell import (
        heal_common_static_js_bugs,
        inspect_html_quality,
        inspect_js_quality,
    )

    # 1. mailto_text_mismatch auto-healed while preserving ?subject=... query string
    html_mailto = (
        '<!DOCTYPE html><html><head><title>Contact</title></head><body>'
        '<a class="mail" href="mailto:sales@fynbosysssss.com?subject=Hello%20Team">sales@fynbosys.com</a>'
        '<a href="mailto:keep@example.org">Email Us</a>'
        '</body></html>'
    )
    assert any(f["rule"] == "mailto_text_mismatch" for f in inspect_html_quality(html_mailto, "contact.html"))
    healed_mailto = heal_common_static_html_bugs(html_mailto)
    assert 'href="mailto:sales@fynbosys.com?subject=Hello%20Team"' in healed_mailto
    assert 'href="mailto:keep@example.org">Email Us</a>' in healed_mailto
    assert inspect_html_quality(healed_mailto, "contact.html") == []

    # 2. onsubmit="alert(...)" stripped on ANY <form>, even without data-studio-contact-form
    html_form = (
        '<!DOCTYPE html><html><head><title>C</title></head><body>'
        '<form id="lead" onsubmit="alert(\'Thanks!\'); return false;"><button>Go</button></form>'
        '<form id="lead2" onsubmit=\'alert("Hi!"); return false;\'><button>Go</button></form>'
        '</body></html>'
    )
    assert len([f for f in inspect_html_quality(html_form, "contact.html") if f["rule"] == "fake_alert_handler"]) == 2
    healed_form = heal_common_static_html_bugs(html_form)
    assert not any(f["rule"] == "fake_alert_handler" for f in inspect_html_quality(healed_form, "contact.html"))

    # 3. Missing favicon.ico <link> removed only when absent from available_assets
    html_fav = (
        '<!DOCTYPE html><html><head>'
        '  <link rel="icon" href="favicon.ico" type="image/x-icon">\n'
        '  <link href="./favicon.ico?v=1" rel="shortcut icon">\n'
        '  <link rel="stylesheet" href="assets/css/site.css">\n'
        '</head><body></body></html>'
    )
    healed_no_fav = heal_common_static_html_bugs(html_fav, available_assets={"assets/css/site.css"})
    assert "favicon.ico" not in healed_no_fav
    assert "assets/css/site.css" in healed_no_fav
    healed_with_fav = heal_common_static_html_bugs(html_fav, available_assets={"favicon.ico", "assets/css/site.css"})
    assert "favicon.ico" in healed_with_fav

    # 4. Unclosed full HTML documents closed cleanly; partial fragments stay untouched
    truncated_full = "<!DOCTYPE html><html><head><title>X</title></head><body><main><h1>Hi</h1></main>"
    healed_full = heal_common_static_html_bugs(truncated_full)
    assert healed_full.rstrip().endswith("</html>")
    assert "</body>" in healed_full

    partial_frag = '<!-- SITE_STUDIO_SHELL_HEADER_START --><header data-ss-shell="header">Nav</header><!-- SITE_STUDIO_SHELL_HEADER_END -->'
    healed_partial = heal_common_static_html_bugs(partial_frag)
    assert "</html>" not in healed_partial
    assert "</body>" not in healed_partial

    # Also relocate markup accidentally appended after </body></html> back inside <body>
    after_html = "<!DOCTYPE html><html><head><title>Y</title></head><body><main>Hi</main></body></html>\n<section id='contact'>Contact</section></footer>"
    healed_after = heal_common_static_html_bugs(after_html)
    assert healed_after.rstrip().endswith("</html>")
    assert healed_after.index("id='contact'") < healed_after.index("</body>")

    # 5. JS confirm()/prompt() detected and unguarded getElementById/querySelector listeners healed to ?.
    raw_js = (
        "document.getElementById('contactForm').addEventListener('submit', onSubmit);\n"
        "document.querySelector('.cta:not(.disabled)').addEventListener('click', onClick);\n"
        "document.getElementById('alreadySafe')?.addEventListener('click', noop);\n"
        "if (confirm('Delete item?')) { doIt(); }\n"
    )
    js_rules = {f["rule"] for f in inspect_js_quality(raw_js, "assets/js/app.js")}
    assert "blocking_confirm_prompt" in js_rules
    assert "unguarded_dom_listener" in js_rules

    healed_js = heal_common_static_js_bugs(raw_js)
    assert "document.getElementById('contactForm')?.addEventListener(" in healed_js
    assert "document.querySelector('.cta:not(.disabled)')?.addEventListener(" in healed_js
    assert "document.getElementById('alreadySafe')?.addEventListener(" in healed_js
    assert "??." not in healed_js
    after_js_rules = {f["rule"] for f in inspect_js_quality(healed_js, "assets/js/app.js")}
    assert "unguarded_dom_listener" not in after_js_rules
    assert "blocking_confirm_prompt" in after_js_rules  # confirm() must still be flagged, not silently swallowed

    # 6. Single-page portfolio #about/#contact nav is NOT flagged; dead same-page & cross-page anchors ARE flagged
    single_audit = run_comprehensive_audit(
        {
            "index.html": (
                '<!DOCTYPE html><html><head><title>Portfolio</title></head><body>'
                '<header><nav><a href="#about">About</a><a href="#missing">Oops</a></nav></header>'
                '<main><section id="about"><h1>Work</h1></section></main>'
                '<footer>F</footer></body></html>'
            )
        },
        ["index.html"],
        strict_shell=True,
    )
    single_rules = {f["rule"] for f in single_audit["findings"]}
    assert "navigation_hash_anchor" not in single_rules
    assert "dead_same_page_anchor" in single_rules

    multi_audit = run_comprehensive_audit(
        {
            "index.html": (
                '<!DOCTYPE html><html><head><title>Home</title></head><body>'
                '<header><nav><a href="index.html">Home</a><a href="about.html">About</a></nav></header>'
                '<main><h1>Home</h1><a href="about.html#ghost">Ghost</a><a href="about.html#team">Team</a></main>'
                '<footer>F</footer></body></html>'
            ),
            "about.html": (
                '<!DOCTYPE html><html><head><title>About</title></head><body>'
                '<header><nav><a href="index.html">Home</a><a href="about.html">About</a></nav></header>'
                '<main><h1>About</h1><section id="team">Team</section></main>'
                '<footer>F</footer></body></html>'
            ),
        },
        ["index.html", "about.html"],
        strict_shell=True,
    )
    dead_cross = [f for f in multi_audit["findings"] if f["rule"] == "dead_cross_page_anchor"]
    assert len(dead_cross) == 1
    assert "about.html#ghost" in dead_cross[0]["message"]


def test_permanent_section_and_card_deletion():
    from app.services.shared_shell import (
        inspect_html_quality,
        remove_cards_from_html_files,
        remove_sections_from_html_files,
    )

    sample_design = {"background": "#FFFFFF", "surface": "#F8FAFC", "primary": "#0F172A", "accent": "#14B8A6"}
    shell = build_shared_shell(
        brand_name="NovaCorp",
        page_list=SAMPLE_PAGES_PLAN,
        design_system=sample_design,
    )
    index_html = (
        '<!DOCTYPE html><html><head><title>Home</title>'
        '<style id="studio-custom-colors">\n'
        '/* AI Site Studio Custom Text & Element Colors */\n'
        '/* [sec:services] */\n#services h2 { color: #ff0000 !important; }\n/* [/sec:services] */\n'
        '/* [sec:hero] */\n#hero h1 { color: #111111 !important; }\n/* [/sec:hero] */\n'
        '/* [studio-color-meta] {"services": {"titleColor": "#ff0000"}, "hero": {"headlineColor": "#111111"}} [/studio-color-meta] */\n'
        '</style></head><body><!-- SITE_STUDIO_NAVBAR -->'
        '<main>'
        '<div class="page-wrapper">'
        '<section id="hero"><h1>Welcome Home</h1></section>'
        '<section id="services"><h2>Our Services</h2>'
        '<div class="cards-grid">'
        '<article class="service-card"><h3>Cloud Architecture</h3><p>Scalable cloud infrastructure.</p></article>'
        '<article class="service-card"><h3>AI Engineering</h3><p>Applied machine learning systems.</p></article>'
        '</div></section>'
        '<section class="band-04"><h2>Customer Stories</h2><p>Trusted by global teams.</p></section>'
        '</div></main><!-- SITE_STUDIO_FOOTER --></body></html>'
    )
    about_html = (
        '<!DOCTYPE html><html><head><title>About</title></head><body><!-- SITE_STUDIO_NAVBAR -->'
        '<main><section id="services"><h2>About Services</h2></section></main>'
        '<!-- SITE_STUDIO_FOOTER --></body></html>'
    )
    files = {
        **inject_shared_shell_into_pages({"index.html": index_html, "about.html": about_html}, shell),
        "partials/navbar.html": shell.navbar_partial,
        "partials/footer.html": shell.footer_partial,
    }

    # 1. Remove a single card from services section — sibling card stays intact
    updated_cards = remove_cards_from_html_files(
        files,
        [{"section_id": "services", "title": "Cloud Architecture", "desc": "Scalable cloud infrastructure."}],
        active_page="index.html",
    )
    assert updated_cards == {"index.html"}
    assert "Cloud Architecture" not in files["index.html"]
    assert "AI Engineering" in files["index.html"]

    # 2. Delete regular section 'services' ONLY on index.html (+ strip its custom color block & meta)
    updated_sec = remove_sections_from_html_files(
        files,
        ["services", "stories_band"],
        active_page="index.html",
        section_meta={"stories_band": {"title": "Customer Stories"}},
    )
    assert updated_sec == {"index.html"}
    assert 'id="services"' not in files["index.html"]
    assert "Customer Stories" not in files["index.html"]
    assert "Welcome Home" in files["index.html"]
    assert "[sec:services]" not in files["index.html"]
    assert '"services"' not in files["index.html"]
    assert "[sec:hero]" in files["index.html"]
    # Other page's section with same id stays untouched
    assert 'id="services"' in files["about.html"]

    # 3. Safety guard: never delete a wrapper containing > 2 nested <section> tags
    files_guard = {
        "index.html": (
            '<!DOCTYPE html><html><body><main>'
            '<div class="custom-wrap" data-section="custom-wrap"><section>1</section><section>2</section><section>3</section></div>'
            '</main></body></html>'
        )
    }
    assert remove_sections_from_html_files(files_guard, ["custom-wrap"], active_page="index.html") == set()
    assert "<section>1</section>" in files_guard["index.html"]
    assert "<section>3</section>" in files_guard["index.html"]

    # 4. Delete shared navbar and footer across ALL pages + partials cleanly (zero leaked markers)
    updated_shell = remove_sections_from_html_files(
        files,
        ["navbar", "footer"],
        active_page="index.html",
    )
    assert {"partials/navbar.html", "partials/footer.html", "index.html", "about.html"}.issubset(updated_shell)
    for fk in ("index.html", "about.html"):
        assert "<header" not in files[fk].lower()
        assert "<footer" not in files[fk].lower()
        assert inspect_html_quality(files[fk], fk) == []
    assert "<header" not in files["partials/navbar.html"].lower()
    assert "<footer" not in files["partials/footer.html"].lower()


def test_section_and_card_trash_roundtrip_and_restore():
    import zipfile
    from app.api.v1.routes.preview import _rebuild_zip_bytes_fast
    from app.services.shared_shell import (
        TRASH_MANIFEST_PATH,
        dump_section_trash,
        inspect_html_quality,
        list_removed_items_for_page,
        load_section_trash,
        remove_cards_from_html_files,
        remove_sections_from_html_files,
        restore_card_from_trash,
        restore_section_from_trash,
    )

    shell = build_shared_shell(
        brand_name="NovaCorp",
        page_list=SAMPLE_PAGES_PLAN,
        design_system={"background": "#FFFFFF", "surface": "#F8FAFC", "primary": "#0F172A", "accent": "#14B8A6"},
    )
    index_html = (
        '<!DOCTYPE html><html><head><title>Home</title>'
        '<style id="studio-custom-colors">\n'
        '/* AI Site Studio Custom Text & Element Colors */\n'
        '/* [sec:services] */\n#services h2 { color: #ff0000 !important; }\n/* [/sec:services] */\n'
        '/* [sec:navbar] */\nheader { background-color: #112233 !important; }\n/* [/sec:navbar] */\n'
        '/* [studio-color-meta] {"services": {"titleColor": "#ff0000"}, "navbar": {"headerBgColor": "#112233"}} [/studio-color-meta] */\n'
        '</style></head><body><!-- SITE_STUDIO_NAVBAR -->'
        '<main>'
        '<section id="hero"><h1>Welcome</h1></section>'
        '<section id="services"><h2>Our Services</h2>'
        '<div class="cards-grid">'
        '<article class="service-card"><h3>Cloud</h3><p>Cloud ops.</p></article>'
        '<article class="service-card"><h3>AI</h3><p>Applied AI.</p></article>'
        '</div></section>'
        '<section id="contact"><h2>Contact</h2></section>'
        '</main><!-- SITE_STUDIO_FOOTER --></body></html>'
    )
    about_html = (
        '<!DOCTYPE html><html><head><title>About</title></head><body><!-- SITE_STUDIO_NAVBAR -->'
        '<main><h1>About Us</h1></main><!-- SITE_STUDIO_FOOTER --></body></html>'
    )
    files = {
        **inject_shared_shell_into_pages({"index.html": index_html, "about.html": about_html}, shell),
        "partials/navbar.html": shell.navbar_partial,
        "partials/footer.html": shell.footer_partial,
    }

    # Build initial ZIP
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for k, v in files.items():
            zf.writestr(k, v)
    base_zip = buf.getvalue()

    trash = load_section_trash(base_zip)
    assert trash == {"sections": [], "cards": []}

    # 1. Delete one card + services section + navbar + footer (archiving snapshots into trash)
    upd = set()
    upd.update(remove_cards_from_html_files(
        files,
        [{"section_id": "services", "title": "Cloud", "desc": "Cloud ops."}],
        active_page="index.html",
        trash_store=trash,
    ))
    upd.update(remove_sections_from_html_files(
        files,
        ["services", "navbar", "footer"],
        active_page="index.html",
        section_names={"services": "Our Services", "navbar": "Navigation Header", "footer": "Website Footer"},
        trash_store=trash,
    ))
    files[TRASH_MANIFEST_PATH] = dump_section_trash(trash)
    upd.add(TRASH_MANIFEST_PATH)

    rebuilt_zip = _rebuild_zip_bytes_fast(base_zip, files, upd, strip_build_dirs=True)
    reloaded_trash = load_section_trash(rebuilt_zip)

    rem_secs_home, rem_cards_home = list_removed_items_for_page(reloaded_trash, "index.html")
    rem_secs_about, rem_cards_about = list_removed_items_for_page(reloaded_trash, "about.html")
    assert {s["id"] for s in rem_secs_home} == {"services", "navbar", "footer"}
    assert {s["id"] for s in rem_secs_about} == {"navbar", "footer"}  # shared only on about.html
    assert len(rem_cards_home) == 1 and rem_cards_home[0]["title"] == "Cloud"
    assert rem_cards_about == []
    # Raw HTML must never be leaked in lightweight list metadata
    assert "html" not in rem_secs_home[0]
    assert "html" not in rem_cards_home[0]

    # 2. Restore services back between hero and contact, with custom colors intact
    r_files, r_meta = restore_section_from_trash(files, reloaded_trash, "services", active_page="index.html")
    assert r_files == {"index.html"} and r_meta["name"] == "Our Services"
    idx_hero = files["index.html"].index('id="hero"')
    idx_services = files["index.html"].index('id="services"')
    idx_contact = files["index.html"].index('id="contact"')
    assert idx_hero < idx_services < idx_contact
    assert "[sec:services]" in files["index.html"]
    assert '"services"' in files["index.html"]

    # 3. Restore deleted Cloud card back inside services before AI
    c_files, c_meta = restore_card_from_trash(files, reloaded_trash, rem_cards_home[0]["id"], active_page="index.html")
    assert c_files == {"index.html"} and c_meta["title"] == "Cloud"
    assert files["index.html"].index("<h3>Cloud</h3>") < files["index.html"].index("<h3>AI</h3>")

    # 4. Restore navbar & footer across ALL pages + partials cleanly (zero leaked markers)
    n_files, _ = restore_section_from_trash(files, reloaded_trash, "navbar", active_page="index.html")
    f_files, _ = restore_section_from_trash(files, reloaded_trash, "footer", active_page="index.html")
    assert {"partials/navbar.html", "index.html", "about.html"}.issubset(n_files)
    assert {"partials/footer.html", "index.html", "about.html"}.issubset(f_files)
    for fk in ("index.html", "about.html"):
        assert "<header" in files[fk].lower()
        assert "<footer" in files[fk].lower()
        assert inspect_html_quality(files[fk], fk) == []
    assert "[sec:navbar]" in files["index.html"]
    assert reloaded_trash == {"sections": [], "cards": []}

    # 5. Emptied trash manifest is removed from the ZIP on rebuild
    clean_zip = _rebuild_zip_bytes_fast(rebuilt_zip, files, n_files | f_files, strip_build_dirs=True, delete_filenames={TRASH_MANIFEST_PATH})
    with zipfile.ZipFile(io.BytesIO(clean_zip), "r") as zf:
        assert TRASH_MANIFEST_PATH not in zf.namelist()


def test_2bc7a8cf_prevention_guards():
    from app.services.shared_shell import (
        heal_common_static_js_bugs,
        inspect_html_quality,
        inspect_js_quality,
    )
    from app.services.studio_service import _sanitize_alt_text, _strip_broken_cross_page_fragments

    # 1. Junk/raw-filename alt texts & placeholder form attrs detected & healed
    bad_html = (
        '<!DOCTYPE html><html><head><title>Clients – FYNBOSYS</title></head><body>'
        '<main>'
        '<img src="assets/a.jpg" alt="WhatsApp Image 2026 12 18 at 3.21.45 PM">'
        '<img src="assets/b.jpg" alt="mlUvLRNosaSXCEa4gpGKu9ry6550wfH wdr c4NPwMJex">'
        '<img src="assets/c.jpg" alt="images">'
        '<img src="assets/d.jpg" alt="Product Screenshot photo showcasing enterprise tech">'
        '<img src="assets/e.jpg" alt="Team Photo photo">'
        '<img src="assets/logo.jpg" alt="logo">'
        '<img src="assets/logo.jpg" alt="logo">'
        '<img src="assets/logo.jpg" alt="logo">'
        '<input type="email" placeholder="name@example.com">'
        '<input type="tel" placeholder="+1 (916) 000-0000">'
        '</main></body></html>'
    )
    rules = {f["rule"] for f in inspect_html_quality(bad_html, "clients.html")}
    assert "generic_image_alt" in rules
    assert "placeholder_attribute_leak" in rules
    assert "repeated_logo_in_gallery" in rules

    healed = heal_common_static_html_bugs(bad_html)
    assert "WhatsApp Image" not in healed
    assert "mlUvLRNosaSXCE" not in healed
    assert 'alt="images"' not in healed
    assert 'alt="Team Photo photo"' not in healed
    assert 'placeholder="you@company.com"' in healed
    assert 'placeholder="Your phone number"' in healed
    after_rules = {f["rule"] for f in inspect_html_quality(healed, "clients.html")}
    assert "generic_image_alt" not in after_rules
    assert "placeholder_attribute_leak" not in after_rules

    # 2. _sanitize_alt_text also rejects standalone "images" and "Team Photo photo"
    assert _sanitize_alt_text("images", role="gallery", brand_name="FYNBOSYS") == "FYNBOSYS gallery"
    assert _sanitize_alt_text("Team Photo photo", role="team", brand_name="FYNBOSYS") == "FYNBOSYS team"

    # 3. Unguarded DOM assignments & classList/method calls detected & safely healed (no invalid optional chaining on LHS)
    bad_js = (
        "document.getElementById('currentYear').textContent = new Date().getFullYear();\n"
        "document.getElementById('siteHeader').style.boxShadow = '0 4px 20px rgba(0,0,0,0.08)';\n"
        "document.getElementById('mobileDrawer').classList.add('open');\n"
    )
    assert any(f["rule"] == "unguarded_dom_access" for f in inspect_js_quality(bad_js, "assets/js/products-1.js"))
    healed_js = heal_common_static_js_bugs(bad_js)
    assert "?.textContent =" not in healed_js
    assert "?.style.boxShadow =" not in healed_js
    assert "(function(_el){ if(_el) _el.textContent =" in healed_js
    assert "document.getElementById('mobileDrawer')?.classList.add('open');" in healed_js
    assert not any(f["rule"] == "unguarded_dom_access" for f in inspect_js_quality(healed_js, "assets/js/products-1.js"))

    # 4. Broken cross-page anchor redirects locally when the id exists on the current page
    pages = {
        "index.html": '<!DOCTYPE html><html><body><main><h1>Home</h1></main></body></html>',
        "careers.html": '<!DOCTYPE html><html><body><main><a href="index.html#openings">Openings</a><section id="openings">Jobs</section></main></body></html>',
    }
    fixed_pages = _strip_broken_cross_page_fragments(pages)
    assert 'href="#openings"' in fixed_pages["careers.html"]

    # 5. CSS broken url(...) asset reference & conflicting street address flagged by run_comprehensive_audit
    audit = run_comprehensive_audit(
        {
            "index.html": '<!DOCTYPE html><html><head><title>Home</title></head><body><header><a href="index.html">Home</a></header><main><h1>Home</h1><p>4208 N Freeway Blvd, Sacramento, CA</p></main><footer>F</footer></body></html>',
            "contact.html": '<!DOCTYPE html><html><head><title>Contact</title></head><body><header><a href="index.html">Home</a></header><main><h1>Contact</h1><p>1127 11th St, Suite 400, Sacramento, CA</p></main><footer>F</footer></body></html>',
        },
        ["index.html", "contact.html"],
        asset_paths={"assets/css/careers.css"},
        css_files={"assets/css/careers.css": ".hero { background: url('../team-photo-photo-07.jpg'); }"},
        strict_shell=True,
    )
    audit_rules = {f["rule"] for f in audit["findings"]}
    assert "css_broken_asset_reference" in audit_rules
    assert "conflicting_street_address" in audit_rules
    assert audit["status"] != "passed"


@pytest.mark.asyncio
async def test_single_page_omits_shared_shell_while_multipage_keeps_it():
    from unittest.mock import AsyncMock, patch
    from app.services.studio_service import StudioService, _enforce_single_page_navigation

    svc = StudioService()

    single_fb = svc._build_fallback_plan("One page portfolio for Maya", "Portfolio", "Designer", "single_page")
    assert single_fb["architecture_type"] == "single_page"
    assert single_fb["shared_shell"] is None
    assert [p["filename"] for p in single_fb["pages"]] == ["index.html"]

    multi_fb = svc._build_fallback_plan("Multi page studio site for Maya", "Business", "Agency", "multi_page")
    assert multi_fb["architecture_type"] == "multi_page"
    assert multi_fb["shared_shell"] is not None
    assert set(multi_fb["shared_shell"].keys()) == {"navbar", "footer"}

    fake_plan_json = (
        '{"title": "Maya Studio", "summary": "Portfolio site", "architecture_type": "single_page", '
        '"pages": ['
        '{"name": "Home", "filename": "index.html", "purpose": "Intro", "required": true, "sections": ["Hero", "About", "Navbar"]},'
        '{"name": "Work", "filename": "work.html", "purpose": "Projects", "required": false, "sections": ["Projects", "Footer"]}'
        '], "questions": []}'
    )
    with patch("app.services.studio_service.ai_service._generate_content", new=AsyncMock(return_value=fake_plan_json)):
        planned_single = await svc.plan(
            prompt="Build a single page portfolio for Maya",
            category="Portfolio",
            genre="Designer",
            page_structure="single_page",
        )
        planned_multi = await svc.plan(
            prompt="Build a multi page site for Maya",
            category="Business",
            genre="Agency",
            page_structure="multi_page",
        )

    assert planned_single["architecture_type"] == "single_page"
    assert planned_single["shared_shell"] is None
    assert [p["filename"] for p in planned_single["pages"]] == ["index.html"]
    assert "Navbar" not in planned_single["pages"][0]["sections"]
    assert "Footer" not in planned_single["pages"][0]["sections"]

    assert planned_multi["architecture_type"] == "multi_page"
    assert planned_multi["shared_shell"] is not None
    assert set(planned_multi["shared_shell"].keys()) == {"navbar", "footer"}

    standalone_html = """<!DOCTYPE html>
<html lang="en">
<head><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Maya Studio</title></head>
<body>
  <header><nav><a href="#hero">Home</a><a href="#work">Work</a><a href="#contact">Contact</a></nav></header>
  <main id="main-content">
    <section id="hero"><h1>Maya Studio</h1><p>Creative design work for modern brands and products.</p></section>
    <section id="work"><h2>Selected Work</h2><p>Case studies crafted for clients around the world.</p></section>
    <section id="contact"><h2>Contact</h2><p>Reach out via email to start a new project together.</p></section>
  </main>
  <footer><p>© 2026 Maya Studio</p></footer>
</body>
</html>"""
    localized = _enforce_single_page_navigation({"index.html": standalone_html})
    audit = run_comprehensive_audit(localized, ["index.html"], strict_shell=False)
    assert audit["status"] == "passed", audit["findings"]


@pytest.mark.asyncio
async def test_responsive_css_healer_and_mobile_watermark_guards():
    from app.services.release_audit_agent import release_audit_agent
    from app.services.shared_shell import heal_responsive_css_rules
    from app.services.watermark_service import generate_core_css

    raw_css = """
    @media (min-width: 992px) {
      .wide-grid { grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); }
      .brand-text { min-width: 300px; }
    }
    @media (max-width: 960px) {
      .ss-header-actions .ss-cta-btn { display: none; }
    }
    .values-grid { grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); }
    """
    healed = heal_responsive_css_rules(raw_css)
    assert "@media (min-width: 992px)" in healed
    assert ".ss-header a.ss-cta-btn," in healed
    assert "minmax(min(100%, 380px), 1fr)" in healed
    assert "minmax(min(100%, 320px), 1fr)" in healed
    assert "min-width: min(100%, 300px);" in healed
    # Idempotent
    assert heal_responsive_css_rules(healed) == healed

    # Release audit auto-heals both inline <style> and external CSS files before packaging
    pages = {
        "index.html": (
            '<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0">'
            "<style>.cards{grid-template-columns:repeat(auto-fit,minmax(340px,1fr));}</style></head>"
            "<body><header><nav><a href='index.html'>Home</a></nav></header><main><h1>Studio</h1><p>Welcome home.</p></main><footer><p>Footer</p></footer></body></html>"
        )
    }
    css_files = {"assets/css/about.css": ".values-grid { grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); }\n"}
    fixed_pages, _, _, report = await release_audit_agent.audit_and_fix_before_packaging(
        is_framework=False,
        pages=pages,
        backend_files={},
        react_files={},
        css_files=css_files,
    )
    assert "minmax(min(100%, 340px),1fr)" in fixed_pages["index.html"]
    assert "minmax(min(100%, 300px), 1fr)" in css_files["assets/css/about.css"]
    assert report["fixes_count"] >= 2

    # Mobile watermark stays bounded inside narrow phone screens
    wm_css = generate_core_css()
    assert "max-width: calc(100vw - 16px)" in wm_css
    assert "@media (max-width: 440px)" in wm_css

    # MOTION_CSS protects overlay buttons from min-height:44px rules and guarantees select option legibility
    from app.services.site_compiler import MOTION_CSS
    assert "[data-studio-overlay], [data-studio-overlay] *" in MOTION_CSS
    assert ":where(select option, select optgroup)" in MOTION_CSS









