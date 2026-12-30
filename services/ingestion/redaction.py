from __future__ import annotations

import re
from typing import Any

# Secrets & credentials are ALWAYS redacted, even if a project turns off redact_pii.
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\bsnt_[A-Za-z0-9_\-]{20,}\b"), "[REDACTED_SENTINEL_KEY]"),
    (re.compile(r"\bcat_[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_DEVICE_TOKEN]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9\-._~+/]+=*"), "Bearer [REDACTED_TOKEN]"),
    (
        re.compile(r"(?i)(api[_-]?key|secret|password|authorization|token)\s*[:=]\s*['\"]?[^\s'\",;]{6,}['\"]?"),
        r"\1=[REDACTED]",
    ),
]

# Personal data (PII) patterns controlled by the project's `redact_pii` toggle.
_PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    (re.compile(r"\b(?:\d[ -]*?){13,19}\b"), "[REDACTED_CARD]"),
]

_MAX_EXTRA_PATTERNS = 20
_MAX_EXTRA_PATTERN_LEN = 200
_MAX_LIST_ITEMS = 100

_SENSITIVE_ATTR_KEYS = {
    "authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-sentinel-api-key",
    "x-sentinel-device-token",
    "api_key",
    "apikey",
    "password",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "pairing_token",
    "private_key",
    "openai_api_key",
    "anthropic_api_key",
}

_PROMPT_KEYS = {
    "prompt",
    "prompts",
    "raw_prompt",
    "completion",
    "completions",
    "response_text",
    "messages",
    "input_text",
    "output_text",
    "gen_ai.prompt",
    "gen_ai.completion",
}


def redact_text(value: str, redact_pii: bool = True, extra_patterns: list[str] | None = None) -> str:
    if not value:
        return value
    cleaned = value
    # Always strip API keys, tokens, and credentials regardless of redact_pii.
    for pattern, replacement in _SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    if redact_pii:
        for pattern, replacement in _PII_PATTERNS:
            cleaned = pattern.sub(replacement, cleaned)
    if extra_patterns:
        for raw_pat in extra_patterns[:_MAX_EXTRA_PATTERNS]:
            if not isinstance(raw_pat, str) or not raw_pat or len(raw_pat) > _MAX_EXTRA_PATTERN_LEN:
                continue
            try:
                cleaned = re.sub(raw_pat, "[REDACTED_CUSTOM]", cleaned)
            except re.error:
                continue
    return cleaned


def _redact_value(
    v: Any,
    *,
    capture_prompts: bool,
    redact_pii: bool,
    extra_patterns: list[str] | None,
    depth: int,
) -> Any:
    if isinstance(v, str):
        return redact_text(v, redact_pii=redact_pii, extra_patterns=extra_patterns)[:2000]
    if isinstance(v, (int, float, bool)) or v is None:
        return v
    if depth >= 4:
        return redact_text(str(v), redact_pii=redact_pii, extra_patterns=extra_patterns)[:1000]
    if isinstance(v, dict):
        return redact_attributes(
            v,
            capture_prompts=capture_prompts,
            redact_pii=redact_pii,
            extra_patterns=extra_patterns,
            _depth=depth + 1,
        )
    if isinstance(v, list):
        return [
            _redact_value(
                item,
                capture_prompts=capture_prompts,
                redact_pii=redact_pii,
                extra_patterns=extra_patterns,
                depth=depth + 1,
            )
            for item in v[:_MAX_LIST_ITEMS]
        ]
    return redact_text(str(v), redact_pii=redact_pii, extra_patterns=extra_patterns)[:1000]


def redact_attributes(
    attrs: dict[str, Any] | None,
    *,
    capture_prompts: bool = False,
    redact_pii: bool = True,
    extra_patterns: list[str] | None = None,
    _depth: int = 0,
) -> dict[str, Any]:
    if not attrs:
        return {}
    cleaned: dict[str, Any] = {}
    for k, v in attrs.items():
        lk = str(k).lower()
        if lk in _SENSITIVE_ATTR_KEYS:
            cleaned[k] = "[REDACTED]"
            continue
        if not capture_prompts and (lk in _PROMPT_KEYS or lk.startswith("gen_ai.prompt") or lk.startswith("gen_ai.completion")):
            continue
        cleaned[k] = _redact_value(
            v,
            capture_prompts=capture_prompts,
            redact_pii=redact_pii,
            extra_patterns=extra_patterns,
            depth=_depth,
        )
    return cleaned
