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
