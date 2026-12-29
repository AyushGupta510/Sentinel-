from __future__ import annotations

import re
from typing import Any

# Patterns for secrets, API keys, credentials, and common PII.
_REDACTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\bsnt_[A-Za-z0-9_\-]{20,}\b"), "[REDACTED_SENTINEL_KEY]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9\-._~+/]+=*"), "Bearer [REDACTED_TOKEN]"),
    (
        re.compile(r"(?i)(api[_-]?key|secret|password|authorization|token)\s*[:=]\s*['\"]?[^\s'\",;]{6,}['\"]?"),
        r"\1=[REDACTED]",
    ),
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    (re.compile(r"\b(?:\d[ -]*?){13,19}\b"), "[REDACTED_CARD]"),
]

_SENSITIVE_ATTR_KEYS = {
    "authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-sentinel-api-key",
    "api_key",
    "apikey",
    "password",
    "secret",
    "token",
    "access_token",
    "refresh_token",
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
    if not value or not redact_pii:
        return value
    cleaned = value
    for pattern, replacement in _REDACTION_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    if extra_patterns:
        for raw_pat in extra_patterns:
            try:
                cleaned = re.sub(raw_pat, "[REDACTED_CUSTOM]", cleaned)
            except re.error:
                continue
    return cleaned


def redact_attributes(
    attrs: dict[str, Any] | None,
    *,
    capture_prompts: bool = False,
    redact_pii: bool = True,
    extra_patterns: list[str] | None = None,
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
        if isinstance(v, str):
            cleaned[k] = redact_text(v, redact_pii=redact_pii, extra_patterns=extra_patterns)[:2000]
        elif isinstance(v, dict):
            cleaned[k] = redact_attributes(
                v, capture_prompts=capture_prompts, redact_pii=redact_pii, extra_patterns=extra_patterns
            )
        elif isinstance(v, (int, float, bool)) or v is None:
            cleaned[k] = v
        else:
            cleaned[k] = redact_text(str(v), redact_pii=redact_pii, extra_patterns=extra_patterns)[:1000]
    return cleaned
