"""Bounded, per-process API, Celery, Uvicorn & terminal diagnostics with date/time persistence."""

from datetime import datetime
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import sys
import threading
from typing import Any

from app.core.logging_filter import (
    BEARER_REGEX,
    EMAIL_REGEX,
    IPV4_REGEX,
    JWT_REGEX,
    LICENSE_KEY_REGEX,
    OTP_IN_CONTEXT_REGEX,
    PIIRedactionFilter,
)

DEFAULT_LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
TERMINAL_INFO_FORMAT = "%(levelname)s:     %(message)s"
MAX_READ_BYTES_PER_FILE = 1_500_000

_LOG_LINE_PIPE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})(?:[.,]\d+)?\s*\|\s*"
    r"(?P<level>[A-Z]+)\s*\|\s*(?P<logger>[^|]+?)\s*\|\s*(?P<msg>.*)$"
)
_LOG_LINE_SPACE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})(?:[.,]\d+)?\s+"
    r"(?P<level>DEBUG|INFO|WARN|WARNING|ERROR|CRITICAL)\s+(?P<logger>\S+)\s+(?P<msg>.*)$"
)
_UVICORN_LINE_RE = re.compile(
    r"^(?P<level>DEBUG|INFO|WARNING|WARN|ERROR|CRITICAL):\s+(?P<msg>.*)$"
)
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]+\.log(?:\.\d+)?$")
_KNOWN_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_LEVEL_NORMALIZE = {"WARN": "WARNING", "FATAL": "CRITICAL"}

_tls = threading.local()
_tee_lock = threading.Lock()
_tee_installed = False


def redact_text(text: str) -> str:
    """Redact emails, tokens, JWTs, license keys, OTP codes, and IPv4 addresses."""
    if not text:
        return ""
    cleaned = str(text)
    cleaned = EMAIL_REGEX.sub("[REDACTED_EMAIL]", cleaned)
    cleaned = BEARER_REGEX.sub("Bearer [REDACTED_TOKEN]", cleaned)
    cleaned = JWT_REGEX.sub("[REDACTED_JWT]", cleaned)
    cleaned = LICENSE_KEY_REGEX.sub("[REDACTED_KEY]", cleaned)
    cleaned = OTP_IN_CONTEXT_REGEX.sub("code: [REDACTED_OTP]", cleaned)
    cleaned = IPV4_REGEX.sub("[REDACTED_IP]", cleaned)
    return cleaned


class RedactedFormatter(logging.Formatter):
    def format(self, record):
        message = super().format(record)
        for pattern in (EMAIL_REGEX, BEARER_REGEX, JWT_REGEX, LICENSE_KEY_REGEX, OTP_IN_CONTEXT_REGEX, IPV4_REGEX):
            message = pattern.sub("[REDACTED]", message)
        return message


class _OnceAllLogFilter(logging.Filter):
    """Prevents propagating child/root loggers from duplicating lines in all-<pid>.log."""

    def filter(self, record: logging.LogRecord) -> bool:
        if getattr(record, "_studio_all_written", False):
            return False
        record._studio_all_written = True
        return True


class _TerminalTeeStream:
    """Mirrors stdout/stderr lines into all-<pid>.log without changing terminal output."""

    def __init__(self, wrapped: Any, sink_handler: RotatingFileHandler, stream_label: str, level: str):
        self._wrapped = wrapped
        self._sink_handler = sink_handler
        self._stream_label = stream_label
        self._level = level
        self._buffer = ""
        self._lock = threading.Lock()

    def write(self, data: Any) -> int:
        written = self._wrapped.write(data)
        # Skip writes already emitted by Python logging handlers (already logged with timestamps)
        if getattr(_tls, "in_tee", False) or getattr(_tls, "in_logger_emit", False):
            return written
        text = data if isinstance(data, str) else str(data)
        if not text:
            return written
        _tls.in_tee = True
        try:
            with self._lock:
                self._buffer += text.replace("\r\n", "\n").replace("\r", "\n")
                while "\n" in self._buffer:
                    line, self._buffer = self._buffer.split("\n", 1)
                    self._record_line(line)
        except Exception:
            pass
        finally:
            _tls.in_tee = False
        return written

    def _record_line(self, raw_line: str) -> None:
        clean = _ANSI_RE.sub("", raw_line).rstrip()
        if not clean.strip():
            return
        # Skip lines already formatted with timestamp or Uvicorn `INFO:` console prefix
        if _LOG_LINE_PIPE_RE.match(clean):
            return
        ts = datetime.now().strftime(DEFAULT_DATE_FORMAT)
        msg = redact_text(clean)
        entry = f"{ts} | {self._level:<7s} | {self._stream_label} | {msg}\n"
        try:
            self._sink_handler.acquire()
            try:
                if self._sink_handler.stream is None or getattr(self._sink_handler.stream, "closed", False):
                    self._sink_handler.stream = self._sink_handler._open()
                self._sink_handler.stream.write(entry)
                self._sink_handler.stream.flush()
            finally:
                self._sink_handler.release()
        except Exception:
            pass

    def flush(self) -> None:
        self._wrapped.flush()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._wrapped, name)


def _get_log_directory() -> Path:
    return Path(os.environ.get("APP_LOG_DIR") or Path(__file__).resolve().parents[2] / ".cache" / "logs")


def _get_studio_log_path() -> Path:
    """Return the unified human-readable studio.log path (respects APP_LOG_DIR in tests)."""
    env_file = os.environ.get("STUDIO_LOG_FILE")
    if env_file:
        return Path(env_file)
    env_dir = os.environ.get("APP_LOG_DIR")
    if env_dir:
        return Path(env_dir) / "studio.log"
    return Path(__file__).resolve().parents[2] / "studio.log"


def _terminal_formatter() -> RedactedFormatter:
    return RedactedFormatter(TERMINAL_INFO_FORMAT)


def _timestamp_formatter() -> RedactedFormatter:
    return RedactedFormatter(DEFAULT_LOG_FORMAT, datefmt=DEFAULT_DATE_FORMAT)


def _wrap_handler_emit_for_tee(handler: logging.Handler) -> None:
    """Mark thread while a logging handler writes to console so stdout tee avoids duplicate entries."""
    if getattr(handler, "_studio_tee_wrapped", False):
        return
    orig_emit = handler.emit

    def _wrapped_emit(record: logging.LogRecord) -> None:
        prev = getattr(_tls, "in_logger_emit", False)
        _tls.in_logger_emit = True
        try:
            orig_emit(record)
        finally:
            _tls.in_logger_emit = prev

    handler.emit = _wrapped_emit  # type: ignore[method-assign]
    handler._studio_tee_wrapped = True


def _ensure_handler_terminal_style_and_redaction(handler: logging.Handler) -> None:
    if not any(isinstance(f, PIIRedactionFilter) for f in handler.filters):
        handler.addFilter(PIIRedactionFilter())
    if not isinstance(handler, logging.StreamHandler) or isinstance(handler, RotatingFileHandler):
        return
    # Preserve pytest caplog handler formatting
    if type(handler).__name__ == "LogCaptureHandler":
        return
    _wrap_handler_emit_for_tee(handler)
    # Keep Uvicorn's native colored `INFO:     ...` formatter untouched in terminal.
    fmt_obj = getattr(handler, "formatter", None)
    fmt_cls = type(fmt_obj).__name__ if fmt_obj is not None else ""
    if fmt_cls in {"DefaultFormatter", "AccessFormatter", "ColourizedFormatter"}:
        return
    current_fmt = getattr(fmt_obj, "_fmt", "") or ""
    # Replace any previously injected timestamped format with clean `INFO:     ...` style.
    if "%(asctime)s" in current_fmt or not current_fmt:
        handler.setFormatter(_terminal_formatter())


def _get_or_create_studio_log_handler() -> RotatingFileHandler | None:
    """Create (once per process & path) the unified backend/studio.log handler with date & time."""
    log_path = _get_studio_log_path()
    root = logging.getLogger()
    for h in root.handlers:
        if getattr(h, "_studio_main_log", False):
            if getattr(h, "baseFilename", "") == str(log_path.resolve()):
                return h
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            log_path,
            maxBytes=10 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
            delay=False,
        )
        handler._studio_main_log = True
        handler.setLevel(logging.INFO)
        handler.addFilter(PIIRedactionFilter())
        handler.addFilter(_OnceAllLogFilter())
        handler.setFormatter(_timestamp_formatter())
        return handler
    except OSError:
        logging.getLogger(__name__).warning("studio.log handler could not be initialized", exc_info=True)
        return None


def _attach_studio_log_handler(handler: RotatingFileHandler) -> None:
    """Attach studio.log handler to root + non-propagating loggers without duplicating records."""
    targets = [
        logging.getLogger(),
        logging.getLogger("app"),
        logging.getLogger("celery"),
        logging.getLogger("uvicorn"),
        logging.getLogger("uvicorn.error"),
        logging.getLogger("uvicorn.access"),
    ]
    for tgt in targets:
        if handler not in tgt.handlers and not any(
            getattr(h, "_studio_main_log", False)
            and getattr(h, "baseFilename", "") == getattr(handler, "baseFilename", "")
            for h in tgt.handlers
        ):
            tgt.addHandler(handler)


def _get_or_create_all_log_handler(directory: Path) -> RotatingFileHandler | None:
    """Create (once per process & directory) the unified all-<pid>.log handler."""
    log_path = directory / f"all-{os.getpid()}.log"
    root = logging.getLogger()
    for h in root.handlers:
        if getattr(h, "_studio_all_persistent", False):
            if getattr(h, "baseFilename", "") == str(log_path.resolve()):
                return h
    try:
        directory.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            log_path,
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        handler._studio_all_persistent = True
        handler.setLevel(logging.INFO)
        handler.addFilter(PIIRedactionFilter())
        handler.addFilter(_OnceAllLogFilter())
        handler.setFormatter(_timestamp_formatter())
        return handler
    except OSError:
        logging.getLogger(__name__).warning("Unified all-logs handler could not be initialized", exc_info=True)
        return None


def _attach_all_log_handler(handler: RotatingFileHandler) -> None:
    """Attach the unified handler to root + non-propagating loggers without duplicating records."""
    targets = [
        logging.getLogger(),
        logging.getLogger("app"),
        logging.getLogger("celery"),
        logging.getLogger("uvicorn"),
        logging.getLogger("uvicorn.error"),
        logging.getLogger("uvicorn.access"),
    ]
    for tgt in targets:
        if handler not in tgt.handlers and not any(
            getattr(h, "_studio_all_persistent", False)
            and getattr(h, "baseFilename", "") == getattr(handler, "baseFilename", "")
            for h in tgt.handlers
        ):
            tgt.addHandler(handler)


def install_terminal_tee(handler: RotatingFileHandler | None = None) -> bool:
    """Mirror stdout/stderr print output into all-<pid>.log while keeping terminal unchanged."""
    global _tee_installed
    with _tee_lock:
        if _tee_installed:
            return True
        if handler is None:
            handler = _get_or_create_all_log_handler(_get_log_directory())
        if handler is None:
            return False
        if not isinstance(sys.stdout, _TerminalTeeStream):
            sys.stdout = _TerminalTeeStream(sys.stdout, handler, "terminal.stdout", "INFO")
        if not isinstance(sys.stderr, _TerminalTeeStream):
            sys.stderr = _TerminalTeeStream(sys.stderr, handler, "terminal.stderr", "ERROR")
        _tee_installed = True
        return True


def configure_terminal_logging() -> None:
    """Keep terminal logs clean (`INFO:     ...`) matching Uvicorn while preserving PII redaction."""
    formatter = _terminal_formatter()
    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv_logger = logging.getLogger(logger_name)
        for handler in uv_logger.handlers:
            _ensure_handler_terminal_style_and_redaction(handler)

    root_logger = logging.getLogger()
    for handler in root_logger.handlers:
        _ensure_handler_terminal_style_and_redaction(handler)

    app_logger = logging.getLogger("app")
    if app_logger.level == logging.NOTSET or app_logger.level > logging.INFO:
        app_logger.setLevel(logging.INFO)
    for handler in app_logger.handlers:
        _ensure_handler_terminal_style_and_redaction(handler)

    has_console = any(
        getattr(h, "_studio_terminal", False)
        or (
            isinstance(h, logging.StreamHandler)
            and not isinstance(h, RotatingFileHandler)
            and type(h).__name__ != "LogCaptureHandler"
        )
        for h in list(app_logger.handlers) + list(root_logger.handlers)
    )
    if not has_console:
        console = logging.StreamHandler(sys.stdout)
        console._studio_terminal = True
        console.setLevel(logging.INFO)
        console.addFilter(PIIRedactionFilter())
        console.setFormatter(formatter)
        _wrap_handler_emit_for_tee(console)
        app_logger.addHandler(console)


def configure_persistent_logging() -> Path | None:
    configure_terminal_logging()
    logger = logging.getLogger("app")
    directory = _get_log_directory()
    studio_handler = _get_or_create_studio_log_handler()
    if studio_handler is not None:
        _attach_studio_log_handler(studio_handler)
        # Keep terminal showing clean `INFO:     ...` while mirroring print()/stdout/stderr into studio.log with date & time
        install_terminal_tee(studio_handler)

    if not any(getattr(handler, "_studio_persistent", False) for handler in logger.handlers):
        try:
            directory.mkdir(parents=True, exist_ok=True)
            # Separate files avoid competing rotations in multi-worker deployments.
            handler = RotatingFileHandler(
                directory / f"api-{os.getpid()}.log",
                maxBytes=5 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
            handler._studio_persistent = True
            handler.setLevel(logging.INFO)
            handler.addFilter(PIIRedactionFilter())
            handler.setFormatter(_timestamp_formatter())
            logger.addHandler(handler)
            logging.getLogger("app.editor_save").setLevel(logging.INFO)
            logging.getLogger("app.services.studio_runtime").setLevel(logging.INFO)
            logging.getLogger("app.services.framework_auditor").setLevel(logging.INFO)
        except OSError:
            logging.getLogger(__name__).warning("Persistent API logging could not be initialized", exc_info=True)
    return Path(studio_handler.baseFilename) if studio_handler is not None else None


def configure_celery_logging(target_logger: logging.Logger | None = None) -> Path | None:
    """Configure clean terminal + timestamped studio.log & celery-<pid>.log rotating files."""
    configure_terminal_logging()
    directory = _get_log_directory()
    log_path = directory / f"celery-{os.getpid()}.log"
    formatter = _timestamp_formatter()

    studio_handler = _get_or_create_studio_log_handler()
    if studio_handler is not None:
        _attach_studio_log_handler(studio_handler)

    targets = [logging.getLogger("celery"), logging.getLogger("app"), logging.getLogger("app.celery.tasks")]
    if target_logger is not None and target_logger not in targets:
        targets.append(target_logger)

    for tgt in targets:
        if tgt.level == logging.NOTSET or tgt.level > logging.INFO:
            tgt.setLevel(logging.INFO)
        if not any(isinstance(f, PIIRedactionFilter) for f in tgt.filters):
            tgt.addFilter(PIIRedactionFilter())
        for handler in tgt.handlers:
            _ensure_handler_terminal_style_and_redaction(handler)

    try:
        directory.mkdir(parents=True, exist_ok=True)
        # Attach RotatingFileHandler only to top-level namespaces ("celery", "app", or root/custom)
        # so child loggers ("celery.task", "app.tasks.*", "app.celery.tasks") do not write duplicate lines.
        file_targets = [logging.getLogger("celery"), logging.getLogger("app")]
        if target_logger is not None and not (
            target_logger.name == "celery"
            or target_logger.name.startswith("celery.")
            or target_logger.name == "app"
            or target_logger.name.startswith("app.")
        ):
            if target_logger not in file_targets:
                file_targets.append(target_logger)

        for tgt in file_targets:
            if not any(getattr(h, "_studio_celery_persistent", False) for h in tgt.handlers):
                fh = RotatingFileHandler(
                    log_path,
                    maxBytes=5 * 1024 * 1024,
                    backupCount=3,
                    encoding="utf-8",
                )
                fh._studio_celery_persistent = True
                fh.setLevel(logging.INFO)
                fh.addFilter(PIIRedactionFilter())
                fh.setFormatter(formatter)
                tgt.addHandler(fh)
        return log_path
    except OSError:
        logging.getLogger(__name__).warning("Persistent Celery logging could not be initialized", exc_info=True)
        return None


# ---------------------------------------------------------------------------
# Unified log reader & parser for the Admin Logs API & Log Page
# ---------------------------------------------------------------------------

def _classify_log_source(filename: str) -> str:
    low = filename.lower()
    if low == "studio.log" or low.startswith("studio.log."):
        return "studio"
    if low.startswith("all-"):
        return "all-logs"
    if low.startswith("api-"):
        return "api"
    if low.startswith("celery-"):
        return "celery"
    if low.startswith("server-"):
        return "server"
    return "other"


def _read_tail_lines(path: Path, max_bytes: int = MAX_READ_BYTES_PER_FILE) -> list[str]:
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            if size > max_bytes:
                fh.seek(size - max_bytes)
                raw = fh.read()
                # Drop the likely partial first line after seeking
                nl = raw.find(b"\n")
                if nl >= 0:
                    raw = raw[nl + 1 :]
            else:
                raw = fh.read()
        return raw.decode("utf-8", errors="replace").splitlines()
    except OSError:
        return []


def _parse_log_entries_from_file(path: Path) -> list[dict[str, Any]]:
    file_name = path.name
    source = _classify_log_source(file_name)
    try:
        mtime = datetime.fromtimestamp(path.stat().st_mtime)
    except OSError:
        mtime = datetime.now()
    fallback_ts = mtime.strftime(DEFAULT_DATE_FORMAT)

    entries: list[dict[str, Any]] = []
    for raw_line in _read_tail_lines(path):
        line = _ANSI_RE.sub("", raw_line).rstrip()
        if not line.strip():
            continue

        m = _LOG_LINE_PIPE_RE.match(line)
        if m:
            ts = m.group("ts").replace("T", " ")
            level = _LEVEL_NORMALIZE.get(m.group("level").upper(), m.group("level").upper())
            if level not in _KNOWN_LEVELS:
                level = "INFO"
            logger_name = m.group("logger").strip()
            msg = redact_text(m.group("msg").strip())
            entries.append({
                "timestamp": ts,
                "date": ts[:10],
                "time": ts[11:19],
                "level": level,
                "logger": logger_name,
                "source": source,
                "file": file_name,
                "message": msg,
                "timestamp_source": "embedded",
            })
            continue

        m = _LOG_LINE_SPACE_RE.match(line)
        if m:
            ts = m.group("ts").replace("T", " ")
            level = _LEVEL_NORMALIZE.get(m.group("level").upper(), m.group("level").upper())
            logger_name = m.group("logger").strip()
            msg = redact_text(m.group("msg").strip())
            entries.append({
                "timestamp": ts,
                "date": ts[:10],
                "time": ts[11:19],
                "level": level,
                "logger": logger_name,
                "source": source,
                "file": file_name,
                "message": msg,
                "timestamp_source": "embedded",
            })
            continue

        m = _UVICORN_LINE_RE.match(line)
        if m:
            level = _LEVEL_NORMALIZE.get(m.group("level").upper(), m.group("level").upper())
            msg = redact_text(m.group("msg").strip())
            logger_name = "uvicorn.access" if '" HTTP/' in msg or "HTTP/1." in msg else "uvicorn"
            entries.append({
                "timestamp": fallback_ts,
                "date": fallback_ts[:10],
                "time": fallback_ts[11:19],
                "level": level,
                "logger": logger_name,
                "source": source,
                "file": file_name,
                "message": msg,
                "timestamp_source": "file_mtime",
            })
            continue

        # Multi-line traceback / continuation attaches cleanly to prior entry
        if entries and (line.startswith((" ", "\t", "Traceback", "File ", "ValueError", "TypeError", "RuntimeError", "KeyError", "AttributeError", "ImportError", "SQLAlchemy"))):
            entries[-1]["message"] += "\n" + redact_text(line)
            continue

        entries.append({
            "timestamp": fallback_ts,
            "date": fallback_ts[:10],
            "time": fallback_ts[11:19],
            "level": "ERROR" if "stderr" in file_name.lower() else "INFO",
            "logger": "terminal.stderr" if "stderr" in file_name.lower() else "terminal.stdout",
            "source": source,
            "file": file_name,
            "message": redact_text(line.strip()),
            "timestamp_source": "file_mtime",
        })

    return entries


def read_all_logs(
    *,
    source: str = "all",
    level: str = "ALL",
    search: str = "",
    date_from: str = "",
    date_to: str = "",
    limit: int = 250,
    directory: Path | None = None,
) -> dict[str, Any]:
    """Read, parse, deduplicate, and filter all persistent logs with date & time."""
    log_dir = directory or _get_log_directory()
    clamped_limit = max(1, min(1000, int(limit or 250)))
    req_source = (source or "all").strip()
    req_level = (level or "ALL").strip().upper()
    query = (search or "").strip().lower()
    d_from = (date_from or "").strip()[:10]
    d_to = (date_to or "").strip()[:10]

    studio_log_path = _get_studio_log_path() if directory is None else (log_dir / "studio.log")
    candidate_paths: list[Path] = []
    if studio_log_path.is_file():
        candidate_paths.append(studio_log_path)
    if log_dir.exists():
        candidate_paths.extend(
            p for p in log_dir.iterdir()
            if p.is_file() and _SAFE_FILENAME_RE.match(p.name) and p.resolve() != studio_log_path.resolve()
        )
    if not candidate_paths:
        return {
            "entries": [],
            "total_matched": 0,
            "files": [],
            "counts_by_level": {},
            "log_dir": str(log_dir),
            "studio_log_file": str(studio_log_path),
        }

    all_paths = sorted(
        candidate_paths,
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    files_meta: list[dict[str, Any]] = []
    for p in all_paths[:100]:
        try:
            st = p.stat()
            files_meta.append({
                "name": p.name,
                "source": _classify_log_source(p.name),
                "size_bytes": st.st_size,
                "updated_at": datetime.fromtimestamp(st.st_mtime).strftime(DEFAULT_DATE_FORMAT),
            })
        except OSError:
            continue

    # Select files matching requested source or exact filename (path-traversal safe)
    if req_source in {"all", ""}:
        selected_paths = all_paths[:25]
    elif req_source in {"studio", "all-logs", "api", "celery", "server", "other"}:
        selected_paths = [p for p in all_paths if _classify_log_source(p.name) == req_source][:20]
    elif _SAFE_FILENAME_RE.match(req_source):
        selected_paths = [p for p in all_paths if p.name == req_source]
    else:
        selected_paths = []

    raw_entries: list[dict[str, Any]] = []
    for p in selected_paths:
        raw_entries.extend(_parse_log_entries_from_file(p))

    # Deduplicate overlapping entries (prefer studio.log / all-* entries first)
    seen_keys: set[tuple[str, str, str, str]] = set()
    deduped: list[dict[str, Any]] = []
    priority = {"studio": 2, "all-logs": 1}
    raw_entries.sort(key=lambda e: (e["timestamp"], priority.get(e["source"], 0)), reverse=True)
    for entry in raw_entries:
        dedup_key = (entry["timestamp"], entry["level"], entry["logger"], entry["message"])
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)
        deduped.append(entry)

    counts_by_level: dict[str, int] = {"DEBUG": 0, "INFO": 0, "WARNING": 0, "ERROR": 0, "CRITICAL": 0}
    filtered: list[dict[str, Any]] = []
    for entry in deduped:
        if d_from and entry["date"] < d_from:
            continue
        if d_to and entry["date"] > d_to:
            continue
        if query:
            hay = f"{entry['timestamp']} {entry['level']} {entry['logger']} {entry['file']} {entry['message']}".lower()
            if query not in hay:
                continue
        counts_by_level[entry["level"]] = counts_by_level.get(entry["level"], 0) + 1
        if req_level != "ALL" and entry["level"] != req_level:
            continue
        filtered.append(entry)

    return {
        "entries": filtered[:clamped_limit],
        "total_matched": len(filtered),
        "files": files_meta,
        "counts_by_level": counts_by_level,
        "log_dir": str(log_dir),
        "studio_log_file": str(studio_log_path),
    }


def format_logs_for_download(entries: list[dict[str, Any]]) -> str:
    """Format parsed log entries back into clean timestamped plain-text lines."""
    lines = []
    for e in entries:
        lines.append(f"{e['timestamp']} | {e['level']:<7s} | {e['logger']} | {e['message']}")
    return "\n".join(lines) + ("\n" if lines else "")
