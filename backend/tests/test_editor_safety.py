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
