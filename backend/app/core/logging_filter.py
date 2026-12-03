"""
Logging redaction filter for PII and credential protection (F-28).
Redacts email addresses, license keys, bearer tokens, and OTP codes
from all log records before they are output or forwarded.
"""

import re
import logging

# Regex patterns for sensitive data
EMAIL_REGEX = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')
BEARER_REGEX = re.compile(r'Bearer\s+[A-Za-z0-9_\-\.]{20,}', re.IGNORECASE)
JWT_REGEX = re.compile(r'\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b')
LICENSE_KEY_REGEX = re.compile(r'\b(?:AS|LIC|DEP)-[A-Z0-9]+(?:-[A-Z0-9]+)*\b', re.IGNORECASE)
OTP_IN_CONTEXT_REGEX = re.compile(r'(?:otp|code|pin)[:= ]+\b\d{4,8}\b', re.IGNORECASE)
IPV4_REGEX = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')


class PIIRedactionFilter(logging.Filter):
    """Logging filter that scrubs personal data and credentials from log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        def redact(value):
            if isinstance(value, str):
                value = EMAIL_REGEX.sub("[REDACTED_EMAIL]", value)
                value = BEARER_REGEX.sub("Bearer [REDACTED_TOKEN]", value)
                value = JWT_REGEX.sub("[REDACTED_JWT]", value)
                value = LICENSE_KEY_REGEX.sub("[REDACTED_KEY]", value)
                value = OTP_IN_CONTEXT_REGEX.sub("code: [REDACTED_OTP]", value)
                return IPV4_REGEX.sub("[REDACTED_IP]", value)
            if isinstance(value, dict):
                return {key: redact(item) for key, item in value.items()}
            if isinstance(value, tuple):
                return tuple(redact(item) for item in value)
            if isinstance(value, list):
                return [redact(item) for item in value]
            return value

        record.msg = redact(record.msg)
        record.args = redact(record.args)

        return True
