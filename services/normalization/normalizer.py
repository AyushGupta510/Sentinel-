from __future__ import annotations

import hashlib
import math
import uuid
from datetime import UTC, datetime
from typing import Any

from services.ingestion.redaction import redact_attributes, redact_text


def safe_int(value: Any, default: int = 0) -> int:
    if value is None or value == "":
        return default
    try:
        parsed = float(value)
        if not math.isfinite(parsed):
            return default
        return int(parsed)
    except (TypeError, ValueError, OverflowError):
        return default


def safe_float(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    try:
        parsed = float(value)
        return parsed if math.isfinite(parsed) else default
    except (TypeError, ValueError, OverflowError):
        return default


def _parse_ts(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, (int, float)):
        # Detect nanoseconds (OTLP) vs milliseconds vs seconds.
        if value > 1e16:
            return datetime.fromtimestamp(value / 1e9, tz=UTC)
        if value > 1e12:
            return datetime.fromtimestamp(value / 1e3, tz=UTC)
        return datetime.fromtimestamp(value, tz=UTC)
    if isinstance(value, str) and value:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
        except ValueError:
            pass
    return datetime.now(UTC)


def normalize_telemetry_event(
    raw: dict[str, Any],
    *,
    org_id: str,
    project_id: str,
    capture_prompts: bool = False,
    redact_pii: bool = True,
    extra_patterns: list[str] | None = None,
    default_source: str = "sdk_python",
) -> dict[str, Any]:
    raw_status = str(raw.get("status", "ok")).lower()
    if raw_status not in ("ok", "error", "timeout"):
        raw_status = "error" if raw_status in ("failed", "failure", "err", "500") else "ok"

    user_id_raw = raw.get("user_hash") or raw.get("user_id") or ""
    user_hash = ""
    if user_id_raw:
        user_hash = (
            str(user_id_raw)
            if len(str(user_id_raw)) == 64
            else hashlib.sha256(f"{project_id}:{user_id_raw}".encode()).hexdigest()
        )

    err_msg = redact_text(
        str(raw.get("error_message") or raw.get("error_message_redacted") or ""),
        redact_pii=redact_pii,
        extra_patterns=extra_patterns,
    )[:1000]

    attrs = redact_attributes(
        raw.get("attributes") if isinstance(raw.get("attributes"), dict) else {},
        capture_prompts=capture_prompts,
        redact_pii=redact_pii,
        extra_patterns=extra_patterns,
    )

    return {
        "event_id": str(raw.get("event_id") or uuid.uuid4()),
        "org_id": org_id,
        "project_id": project_id,
        "environment": str(raw.get("environment") or "production").lower(),
        "service_name": str(raw.get("service_name") or "default"),
        "deployment_id": str(raw.get("deployment_id") or ""),
        "trace_id": str(raw.get("trace_id") or uuid.uuid4().hex),
        "span_id": str(raw.get("span_id") or uuid.uuid4().hex[:16]),
        "parent_span_id": str(raw.get("parent_span_id") or ""),
        "timestamp": _parse_ts(raw.get("timestamp")),
        "source": str(raw.get("source") or default_source),
        "feature": str(raw.get("feature") or "default"),
        "operation": str(raw.get("operation") or "chat"),
        "provider": str(raw.get("provider") or "unknown").lower(),
        "model": str(raw.get("model") or "unknown"),
        "input_tokens": max(0, safe_int(raw.get("input_tokens"), 0)),
        "output_tokens": max(0, safe_int(raw.get("output_tokens"), 0)),
        "cached_tokens": max(0, safe_int(raw.get("cached_tokens"), 0)),
        "retry_count": max(0, safe_int(raw.get("retry_count"), 0)),
        "latency_ms": max(0.0, safe_float(raw.get("latency_ms"), 0.0)),
        "status": raw_status,
        "error_type": str(raw.get("error_type") or "")[:128],
        "error_message_redacted": err_msg,
        "http_status": safe_int(raw.get("http_status"), 504 if raw_status == "timeout" else (500 if raw_status == "error" else 200)),
        "estimated_cost_usd": max(0.0, safe_float(raw.get("estimated_cost_usd"), 0.0)),
        "price_snapshot_id": str(raw.get("price_snapshot_id") or ""),
        "cost_type": "estimated",
        "user_hash": user_hash,
        "attributes": attrs,
    }
