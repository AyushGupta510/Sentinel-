from __future__ import annotations

import logging
import re
import sys
from typing import Any

import structlog

_SENSITIVE_KEY_PARTS = (
    "authorization",
    "cookie",
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "private_key",
    "encryption_key",
    "credential",
    "database_url",
    "redis_url",
    "clickhouse_url",
    "dsn",
)

_SECRET_VALUE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\bsnt_[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_SENTINEL_KEY]"),
    (re.compile(r"\bcat_[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_DEVICE_TOKEN]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9\-._~+/]+=*"), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
]


def _is_sensitive_key(key: str) -> bool:
    lk = key.lower()
    return any(part in lk for part in _SENSITIVE_KEY_PARTS)


def _scrub_value(value: Any) -> Any:
    if isinstance(value, str):
        cleaned = value
        for pattern, replacement in _SECRET_VALUE_PATTERNS:
            cleaned = pattern.sub(replacement, cleaned)
        return cleaned
    if isinstance(value, dict):
        return {
            k: ("[REDACTED]" if _is_sensitive_key(str(k)) else _scrub_value(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_scrub_value(item) for item in value]
    return value


def redact_sensitive_fields(
    _logger: Any, _method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    """Scrub secret keys and token-like values before logs are serialized."""
    return {
        k: ("[REDACTED]" if _is_sensitive_key(str(k)) else _scrub_value(v))
        for k, v in event_dict.items()
    }


def bind_log_context(**kwargs: Any) -> None:
    """Bind request/tenant correlation fields (e.g., request_id, org_id) to structured logs."""
    structlog.contextvars.bind_contextvars(**kwargs)


def clear_log_context() -> None:
    structlog.contextvars.clear_contextvars()


def configure_logging(level: str = "INFO") -> None:
    log_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=log_level)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.stdlib.add_logger_name,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            redact_sensitive_fields,
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
