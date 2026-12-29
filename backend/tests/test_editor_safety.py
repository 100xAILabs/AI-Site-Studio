import io
import logging
import zipfile

import pytest

from app.services.editor_safety import replace_editor_text, validate_editor_archive
from app.core.persistent_logging import RedactedFormatter


def test_replace_text_across_markup_without_backtracking():
    code = "<h1>Welcome <strong>to</strong> our studio</h1>"
    result, changed = replace_editor_text(code, "Welcome to our studio", "Visit us")
    assert changed
    assert result == "<h1>Visit us</h1>"
    long_text = "word " + " " * 100_000 + "different"
    assert replace_editor_text(long_text, "word missing value", "new") == (long_text, False)


def test_archive_validation():
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("index.html", "<h1>Hello</h1>")
    validate_editor_archive(output.getvalue())
    with pytest.raises(zipfile.BadZipFile):
        validate_editor_archive(b"not a zip")


def test_persistent_log_format_redacts_credentials():
    record = logging.LogRecord("app.editor_save", logging.WARNING, "", 1,
                               "Failed for %s", ("person@example.com",), None)
    assert "person@example.com" not in RedactedFormatter("%(message)s").format(record)


def test_celery_and_terminal_logs_include_timestamps_and_persist(tmp_path, monkeypatch):
    import re
    from types import SimpleNamespace
    from app.core.persistent_logging import configure_celery_logging, configure_terminal_logging
    from app.core import celery_app as celery_mod

    monkeypatch.setenv("APP_LOG_DIR", str(tmp_path))

    # Simulate a Uvicorn stream handler without asctime before configuration
    uv_logger = logging.getLogger("uvicorn.access")
    uv_stream = logging.StreamHandler(io.StringIO())
    uv_stream.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    uv_logger.addHandler(uv_stream)
    try:
        configure_terminal_logging()
        # Terminal keeps clean Uvicorn `INFO:` prefix (date & time go to studio.log / log page)
        assert uv_stream.formatter._fmt.startswith("%(levelname)s:")
        assert "%(asctime)s" not in uv_stream.formatter._fmt

        log_path = configure_celery_logging()
        assert log_path is not None
        assert log_path.name.startswith("celery-") and log_path.name.endswith(".log")

        fake_task = SimpleNamespace(name="app.tasks.ai_tasks.demo_task", request=SimpleNamespace(retries=0))
        celery_mod._log_task_prerun(task_id="task-xyz", task=fake_task, args=("hello@example.com",), kwargs={})
        celery_mod._log_task_postrun(task_id="task-xyz", task=fake_task, state="SUCCESS")

        # Flush rotating file handlers attached during test
        for name in ("celery", "app"):
            for h in list(logging.getLogger(name).handlers):
                if getattr(h, "_studio_celery_persistent", False):
                    h.flush()

        content = log_path.read_text(encoding="utf-8")
        assert "TASK STARTED" in content
        assert "TASK FINISHED" in content
        assert "duration=" in content
        assert "hello@example.com" not in content
        assert re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", content)
        # Child logger (app.celery.tasks) must emit exactly once per lifecycle event
        assert content.count("TASK STARTED  | id=task-xyz") == 1
        assert content.count("TASK FINISHED | id=task-xyz") == 1
    finally:
        uv_logger.removeHandler(uv_stream)
        for name in ("celery", "app"):
            lgr = logging.getLogger(name)
            for h in list(lgr.handlers):
                if getattr(h, "_studio_celery_persistent", False):
                    h.close()
                    lgr.removeHandler(h)


def test_collect_code_image_assets_flags_missing_and_placeholders_and_roundtrips(tmp_path):
    from app.api.v1.routes.preview import (
        _collect_code_image_assets,
        _replace_placeholder_img_in_html,
        _restore_placeholder_img_in_html,
    )
    from app.core.local_project_manager import LocalProjectManager

    existing = [
        {
            "filename": "hero-banner-01.jpg",
            "rel_path": "assets/hero-banner-01.jpg",
            "size_bytes": 1234,
            "size_str": "1.2 KB",
            "extension": ".jpg",
            "role": "Hero / Banner Image",
        }
    ]
    index_html = """
    <html><body>
      <!-- <img src="ignored-comment.jpg" alt="ignored" /> -->
      <script>const x = '<img src="ignored-script.jpg" />';</script>
      <img src="assets/hero-banner-01.jpg" alt="Writer Portrait" />
      <img src="profile.jpg" alt="Alex Rivera" />
      <img src="" alt="Empty avatar" />
    </body></html>
    """
    products_html = (
        '<html><body>'
        '<img id="modalProductImg" alt="" data-placeholder="true" '
        'src="data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' width=\'1\' height=\'1\'/%3E" />'
        '</body></html>'
    )
    merged = _collect_code_image_assets(
        existing,
        [("index.html", index_html), ("products.html", products_html)],
    )
    by_rel = {item["rel_path"]: item for item in merged}

    assert "ignored-comment.jpg" not in by_rel
    assert "ignored-script.jpg" not in by_rel
    assert by_rel["assets/hero-banner-01.jpg"]["status"] == "ok"
    assert by_rel["assets/hero-banner-01.jpg"]["alt"] == "Writer Portrait"
    assert by_rel["profile.jpg"]["status"] == "missing"
    assert by_rel["profile.jpg"]["is_missing"] is True

    ph_items = [item for item in merged if item.get("is_placeholder")]
    assert len(ph_items) == 2
    modal_ph = next(item for item in ph_items if item.get("element_id") == "modalProductImg")
    assert modal_ph["status"] == "placeholder"
    assert modal_ph["found_in"] == "products.html"
    # Missing & placeholder slots sort before existing images
    statuses = [item["status"] for item in merged]
    assert statuses.index("missing") < statuses.index("ok")
    assert statuses.index("placeholder") < statuses.index("ok")

    updated, changed, old_tag = _replace_placeholder_img_in_html(
        products_html,
        modal_ph["rel_path"],
        element_id="modalProductImg",
    )
    assert changed is True
    assert old_tag is not None
    assert "data-placeholder" not in updated
    assert f'src="{modal_ph["rel_path"]}"' in updated

    reverted, reverted_ok = _restore_placeholder_img_in_html(
        updated,
        modal_ph["rel_path"],
        old_tag,
        element_id="modalProductImg",
    )
    assert reverted_ok is True
    assert reverted == products_html

    # LocalProjectManager allow_create keeps strict mode intact and creates missing files when enabled
    mgr = LocalProjectManager(base_dir=tmp_path)
    mgr.save_initial_project("tid-1", "demo-proj", {"index.html": index_html})
    with pytest.raises(FileNotFoundError):
        mgr.replace_project_asset("demo-proj", "profile.jpg", b"imgdata")
    mgr.replace_project_asset("demo-proj", "profile.jpg", b"imgdata", allow_create=True)
    assert (tmp_path / "demo-proj" / "latest" / "profile.jpg").read_bytes() == b"imgdata"


def test_phone_email_and_backend_file_sync_across_js_and_backend():
    from app.api.v1.routes.preview import _read_editable_files_from_zip
    from app.services.editor_safety import (
        is_email_like,
        is_phone_like,
        replace_email_in_code,
        replace_key_text_in_code,
        replace_phone_in_code,
    )

    assert is_phone_like("+91 98765 43210")
    assert not is_phone_like("2026")
    assert is_email_like("hello@fynbosys.com")
    assert not is_email_like("not an email")

    html_sample = (
        '<a href="tel:+919876543210">+91&nbsp;98765&nbsp;43210</a> '
        '<a href="https://wa.me/919876543210">WhatsApp</a> '
        '<a href="https://api.whatsapp.com/send?phone=919876543210">Chat</a> '
        '<a href="sms:+919876543210">SMS</a> '
        '<span>Order 12391987654321099</span> <path d="M9876543210 0"/>'
    )
    updated_html, hits = replace_phone_in_code(html_sample, "+91 98765 43210", "+91 90000 11111")
    assert hits == 5
    assert 'href="tel:+919000011111"' in updated_html
    assert ">+91 90000 11111</a>" in updated_html
    assert "https://wa.me/919000011111" in updated_html
    assert "send?phone=919000011111" in updated_html
    assert "sms:+919000011111" in updated_html
    assert "12391987654321099" in updated_html
    assert "M9876543210" in updated_html

    js_sample = 'export const SITE = { phone: "+91-98765-43210", raw: "919876543210", local: "9876543210" };'
    updated_js, js_hits = replace_phone_in_code(js_sample, "+91 98765 43210", "+91 90000 11111")
    assert js_hits == 3
    assert 'phone: "+91 90000 11111"' in updated_js
    assert 'raw: "919000011111"' in updated_js
    assert 'local: "9000011111"' in updated_js

    py_sample = 'SUPPORT_PHONE = "+919876543210"\nDISPLAY_PHONE = "98765 43210"\nYEAR = 2026\n'
    updated_py, py_hits = replace_phone_in_code(py_sample, "+91 98765 43210", "+91 90000 11111")
    assert py_hits == 2
    assert 'SUPPORT_PHONE = "+919000011111"' in updated_py
    assert 'DISPLAY_PHONE = "+91 90000 11111"' in updated_py
    assert "YEAR = 2026" in updated_py

    updated_em, em_hits = replace_email_in_code(
        'EMAIL = "Hello@Acme.com" # ignore xhello@acme.com and hello@acme.company',
        "hello@acme.com",
        "sales@newco.io",
    )
    assert em_hits == 1
    assert 'EMAIL = "sales@newco.io"' in updated_em
    assert "xhello@acme.com" in updated_em
    assert "hello@acme.company" in updated_em

    updated_brand, brand_hits = replace_key_text_in_code(
        'class AcmeRouter: pass\nBRAND = "Acme"\n',
        "Acme",
        "Nova",
        word_boundary=True,
    )
    assert brand_hits == 1
    assert "class AcmeRouter" in updated_brand
    assert 'BRAND = "Nova"' in updated_brand

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("index.html", "<h1>Hi</h1>")
        zf.writestr("assets/config.mjs", 'export const phone = "9876543210";')
        zf.writestr("data/site.json", '{"phone": "+91 98765 43210"}')
        zf.writestr("backend/app/main.py", 'PHONE = "+919876543210"')
        zf.writestr("backend/.env.example", 'SUPPORT_PHONE="+91 98765 43210"')
        zf.writestr("backend/seed.sql", "INSERT INTO info VALUES ('+91 98765 43210');")
        zf.writestr("package-lock.json", '{"lockfileVersion": 3}')
        zf.writestr("backend/.venv/lib.py", "IGNORED = True")
        zf.writestr("node_modules/pkg/index.js", "module.exports = {};")
        zf.writestr(".studio_trash/removed_sections.json", "{}")
    loaded_default, _ = _read_editable_files_from_zip(buf.getvalue())
    assert "backend/app/main.py" not in loaded_default
    loaded_full, _ = _read_editable_files_from_zip(buf.getvalue(), include_backend_and_data=True)
    for expected in ("index.html", "assets/config.mjs", "data/site.json", "backend/app/main.py", "backend/.env.example", "backend/seed.sql"):
        assert expected in loaded_full
    for skipped in ("package-lock.json", "backend/.venv/lib.py", "node_modules/pkg/index.js", ".studio_trash/removed_sections.json"):
        assert skipped not in loaded_full


def test_clearing_navbar_footer_and_content_text_persists_across_pages():
    from app.services.shared_shell import (
        apply_shared_shell_edits_and_sync,
        extract_shared_shell_footer_fields,
        extract_shared_shell_header_fields,
    )

    nav_partial = (
        '<!-- SITE_STUDIO_SHELL_HEADER_START -->\n'
        '<header class="ss-header" data-ss-shell="header">'
        '<a class="ss-brand" data-ss-brand="true" aria-label="FYNBOSYS Home" href="index.html">'
        '<img class="ss-brand-logo-img" src="assets/logo.jpg" alt="logo"/>'
        '<span class="ss-brand-text">FYNBOSYS</span></a>'
        '<nav class="ss-nav"><ul class="ss-nav-list">'
        '<li><a class="ss-nav-link is-active" data-ss-nav-link="true" data-ss-page="index.html" href="index.html">Home</a></li>'
        '<li><a class="ss-nav-link" data-ss-nav-link="true" data-ss-page="about.html" href="about.html">About</a></li>'
        '</ul></nav>'
        '<a class="ss-cta-btn" data-ss-nav-cta="true" href="contact.html">Contact Us</a>'
        '</header>\n<!-- SITE_STUDIO_SHELL_HEADER_END -->'
    )
    ftr_partial = (
        '<!-- SITE_STUDIO_SHELL_FOOTER_START -->\n'
        '<footer class="ss-footer" data-ss-shell="footer">'
        '<a class="ss-brand" data-ss-brand="true" aria-label="FYNBOSYS Home" href="index.html">'
        '<span class="ss-brand-text">FYNBOSYS</span></a>'
        '<p class="ss-footer-copy">Innovative enterprise software.</p>'
        '<div class="ss-footer-bottom">'
        '<p class="ss-footer-meta">© <span id="ssCurrentYear">2026</span> FYNBOSYS. All rights reserved.</p>'
        '<p class="ss-footer-meta">FYNBOSYS</p>'
        '</div></footer>\n<!-- SITE_STUDIO_SHELL_FOOTER_END -->'
    )
    files = {
        "partials/navbar.html": nav_partial,
        "partials/footer.html": ftr_partial,
        "index.html": f"<html><body>{nav_partial}<main><h1>Hello World</h1></main>{ftr_partial}</body></html>",
        "about.html": f"<html><body>{nav_partial}<main><h1>About Us</h1></main>{ftr_partial}</body></html>",
    }

    updated, handled = apply_shared_shell_edits_and_sync(
        files,
        business_name="",
        navbar_edits={"brandName": "", "ctaText": ""},
        footer_edits={"brandName": "", "tagline": "", "copyright": ""},
    )
    assert {"partials/navbar.html", "partials/footer.html", "index.html", "about.html"}.issubset(updated)
    assert {"brandName", "ctaText", "footer_brandName", "footer_tagline", "footer_copyright"}.issubset(handled)

    for page in ("index.html", "about.html"):
        hdr_fields = extract_shared_shell_header_fields(files[page])
        ftr_fields = extract_shared_shell_footer_fields(files[page])
        assert hdr_fields["brandName"] == ""
        assert hdr_fields["ctaText"] == ""
        assert 'src="assets/logo.jpg"' in files[page]
        assert ftr_fields["brandName"] == ""
        assert ftr_fields["tagline"] == ""
        assert ftr_fields["copyright"] == ""

    # Clearing text inside HTML never corrupts attributes or tag names
    cleared_html, changed = replace_editor_text(
        '<div class="hero"><h1>FYNBOSYS</h1><a href="/fynbosys/page">Read</a></div>',
        "FYNBOSYS",
        "",
    )
    assert changed is True
    assert "<h1></h1>" in cleared_html
    assert 'href="/fynbosys/page"' in cleared_html
