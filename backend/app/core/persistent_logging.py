"""Bounded, per-process API diagnostics that survive application restarts."""

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.core.logging_filter import (
    BEARER_REGEX, EMAIL_REGEX, JWT_REGEX, LICENSE_KEY_REGEX, OTP_IN_CONTEXT_REGEX, IPV4_REGEX,
    PIIRedactionFilter,
)


class RedactedFormatter(logging.Formatter):
    def format(self, record):
        message = super().format(record)
        for pattern in (EMAIL_REGEX, BEARER_REGEX, JWT_REGEX, LICENSE_KEY_REGEX, OTP_IN_CONTEXT_REGEX, IPV4_REGEX):
            message = pattern.sub("[REDACTED]", message)
        return message


def configure_persistent_logging():
    logger = logging.getLogger("app")
    if any(getattr(handler, "_studio_persistent", False) for handler in logger.handlers):
        return
    directory = Path(os.environ.get("APP_LOG_DIR") or Path(__file__).resolve().parents[2] / ".cache" / "logs")
    try:
        directory.mkdir(parents=True, exist_ok=True)
        # Separate files avoid competing rotations in multi-worker deployments.
        handler = RotatingFileHandler(directory / f"api-{os.getpid()}.log", maxBytes=5 * 1024 * 1024,
                                      backupCount=3, encoding="utf-8")
        handler._studio_persistent = True
        handler.setLevel(logging.INFO)
        handler.addFilter(PIIRedactionFilter())
        handler.setFormatter(RedactedFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        logger.addHandler(handler)
        logging.getLogger("app.editor_save").setLevel(logging.INFO)
        logging.getLogger("app.services.studio_runtime").setLevel(logging.INFO)
        logging.getLogger("app.services.framework_auditor").setLevel(logging.INFO)
    except OSError:
        logging.getLogger(__name__).warning("Persistent API logging could not be initialized", exc_info=True)
