"""Tests for unified all-logs capture, terminal tee preservation, and admin logs API."""

import io
import logging
import re

import pytest

from app.core.persistent_logging import (
    _OnceAllLogFilter,
    _TerminalTeeStream,
    format_logs_for_download,
    read_all_logs,
)
from logging.handlers import RotatingFileHandler


def test_terminal_tee_preserves_terminal_and_persists_timestamped_line(tmp_path):
    log_path = tmp_path / "all-test.log"
    sink = RotatingFileHandler(log_path, maxBytes=1024 * 1024, backupCount=1, encoding="utf-8")
    terminal_buf = io.StringIO()
    tee = _TerminalTeeStream(terminal_buf, sink, "terminal.stdout", "INFO")

    try:
        tee.write("[AI Service] Ready for alice@example.com\n")
        tee.write("2026-12-21 20:40:00 | INFO    | app.test | already formatted\n")
        tee.flush()

        # Terminal sees exact original text unchanged
        assert terminal_buf.getvalue() == (
            "[AI Service] Ready for alice@example.com\n"
            "2026-12-21 20:40:00 | INFO    | app.test | already formatted\n"
        )
        # Persistent file gets timestamped & redacted print line, without duplicating logger-formatted lines
        saved = log_path.read_text(encoding="utf-8")
        assert re.search(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \| INFO    \| terminal\.stdout \| \[AI Service\] Ready for \[REDACTED_EMAIL\]$", saved, re.M)
        assert "alice@example.com" not in saved
        assert "already formatted" not in saved
    finally:
        sink.close()


def test_once_filter_prevents_duplicate_all_log_writes():
    filt = _OnceAllLogFilter()
    rec = logging.LogRecord("app.services.studio", logging.INFO, "", 1, "hello", (), None)
    assert filt.filter(rec) is True
    assert filt.filter(rec) is False


def test_studio_log_and_terminal_info_format(tmp_path, monkeypatch):
    from app.core.persistent_logging import (
        _ensure_handler_terminal_style_and_redaction,
        _get_studio_log_path,
        _wrap_handler_emit_for_tee,
        configure_persistent_logging,
    )

    monkeypatch.setenv("APP_LOG_DIR", str(tmp_path))
    monkeypatch.delenv("STUDIO_LOG_FILE", raising=False)

    # 1. Existing timestamped stream handler gets restored to clean `INFO:     ...` format
    term_buf = io.StringIO()
    term_handler = logging.StreamHandler(term_buf)
    term_handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"))
    _ensure_handler_terminal_style_and_redaction(term_handler)
    assert term_handler.formatter._fmt.startswith("%(levelname)s:")
    assert "%(asctime)s" not in term_handler.formatter._fmt

    # 2. _wrap_handler_emit_for_tee skips duplicate stdout tee while still writing to terminal
    log_path = _get_studio_log_path()
    assert log_path == tmp_path / "studio.log"
    sink = RotatingFileHandler(log_path, maxBytes=1024 * 1024, backupCount=1, encoding="utf-8")
    tee_buf = io.StringIO()
    tee = _TerminalTeeStream(tee_buf, sink, "terminal.stdout", "INFO")
    wrapped_handler = logging.StreamHandler(tee)
    wrapped_handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
    _wrap_handler_emit_for_tee(wrapped_handler)
    try:
        wrapped_handler.emit(logging.LogRecord("uvicorn.access", logging.INFO, "", 1, 'GET /health 200', (), None))
        tee.write("[REDIS OK] connected\n")
        tee.flush()
        # Terminal receives BOTH lines, logger line starting with INFO:
        assert tee_buf.getvalue() == "INFO:     GET /health 200\n[REDIS OK] connected\n"
        # studio.log receives only the print() line via tee (logger line goes via studio.log file handler)
        content = log_path.read_text(encoding="utf-8")
        assert "[REDIS OK] connected" in content
        assert "GET /health 200" not in content
        assert re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \| INFO    \| terminal\.stdout \|", content)
    finally:
        sink.close()

    # 3. read_all_logs reads studio.log and labels source="studio"
    res = read_all_logs(source="studio", directory=tmp_path)
    assert res["total_matched"] == 1
    assert res["entries"][0]["file"] == "studio.log"
    assert res["entries"][0]["source"] == "studio"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", res["entries"][0]["date"])
    assert re.fullmatch(r"\d{2}:\d{2}:\d{2}", res["entries"][0]["time"])
    assert callable(configure_persistent_logging)


def test_read_all_logs_parses_dedupes_filters_and_redacts(tmp_path):
    (tmp_path / "all-100.log").write_text(
        "2026-12-20 10:00:01 | INFO    | app.startup | Boot complete for bob@example.com\n"
        "2026-12-21 20:15:30 | ERROR   | app.services.studio | Build failed\n"
        "Traceback (most recent call last):\n"
        "  File \"app.py\", line 12, in run\n"
        "ValueError: bad token\n"
        "2026-12-21 20:20:00 | WARNING | app.tasks | Retry triggered\n",
        encoding="utf-8",
    )
    (tmp_path / "api-100.log").write_text(
        # Exact duplicate of all-100.log line must be deduped
        "2026-12-21 20:20:00 | WARNING | app.tasks | Retry triggered\n",
        encoding="utf-8",
    )
    (tmp_path / "server-stdout.log").write_text(
        'INFO:     127.0.0.1:62235 - "GET /api/v1/auth/me HTTP/1.1" 200 OK\n',
        encoding="utf-8",
    )

    all_res = read_all_logs(directory=tmp_path, limit=50)
    assert all_res["total_matched"] == 4
    assert all_res["counts_by_level"]["INFO"] == 2
    assert all_res["counts_by_level"]["WARNING"] == 1
    assert all_res["counts_by_level"]["ERROR"] == 1
    # PII redacted even on legacy/unredacted lines
    assert all("bob@example.com" not in e["message"] for e in all_res["entries"])
    assert all("127.0.0.1" not in e["message"] for e in all_res["entries"])
    # Traceback stays attached to the ERROR row
    err_entry = next(e for e in all_res["entries"] if e["level"] == "ERROR")
    assert "Traceback" in err_entry["message"]
    assert "ValueError: bad token" in err_entry["message"]
    assert err_entry["date"] == "2026-12-21"
    assert err_entry["time"] == "20:15:30"
    # Legacy Uvicorn line still receives date & time from file mtime
    uv_entry = next(e for e in all_res["entries"] if e["logger"] == "uvicorn.access")
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", uv_entry["date"])
    assert re.fullmatch(r"\d{2}:\d{2}:\d{2}", uv_entry["time"])
    assert uv_entry["timestamp_source"] == "file_mtime"

    # Date filter
    filtered_date = read_all_logs(directory=tmp_path, date_from="2026-12-21", date_to="2026-12-21")
    assert all(e["date"] == "2026-12-21" for e in filtered_date["entries"])

    # Level filter + search
    filtered_err = read_all_logs(directory=tmp_path, level="ERROR", search="bad token")
    assert filtered_err["total_matched"] == 1
    assert "bad token" in format_logs_for_download(filtered_err["entries"])

    # Path traversal blocked cleanly
    trav = read_all_logs(directory=tmp_path, source="../.env")
    assert trav["entries"] == []
