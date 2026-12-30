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


def _otlp_attrs_to_dict(attrs: list[dict[str, Any]] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if not attrs:
        return out
    for item in attrs:
        key = item.get("key")
        val = item.get("value") or {}
        if not key:
            continue
        if "stringValue" in val:
            out[key] = val["stringValue"]
        elif "intValue" in val:
            out[key] = int(val["intValue"])
        elif "doubleValue" in val:
            out[key] = float(val["doubleValue"])
        elif "boolValue" in val:
            out[key] = bool(val["boolValue"])
        else:
            out[key] = str(val)
    return out


def parse_otlp_traces_payload(
    payload: dict[str, Any],
    *,
    org_id: str,
    project_id: str,
    capture_prompts: bool = False,
    redact_pii: bool = True,
    extra_patterns: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Parse OTLP HTTP/JSON `resourceSpans` into canonical (spans, gen_ai_events)."""
    spans_out: list[dict[str, Any]] = []
    events_out: list[dict[str, Any]] = []

    for rs in payload.get("resourceSpans", []):
        res_attrs = _otlp_attrs_to_dict(rs.get("resource", {}).get("attributes"))
        service_name = str(res_attrs.get("service.name", "otel-service"))
        environment = str(res_attrs.get("deployment.environment", res_attrs.get("environment", "production"))).lower()

        for ss in rs.get("scopeSpans", []) or rs.get("instrumentationLibrarySpans", []):
            for span in ss.get("spans", []):
                attrs = _otlp_attrs_to_dict(span.get("attributes"))
                start_ns = safe_int(span.get("startTimeUnixNano"), 0)
                end_ns = safe_int(span.get("endTimeUnixNano"), start_ns)
                duration_ms = max(0.0, (end_ns - start_ns) / 1e6) if start_ns and end_ns >= start_ns else 0.0
                status_obj = span.get("status") or {}
                status_code = status_obj.get("code", 0)
                is_error = status_code in (2, "STATUS_CODE_ERROR", "ERROR")
                status_str = "error" if is_error else "ok"

                clean_attrs = redact_attributes(
                    {**res_attrs, **attrs},
                    capture_prompts=capture_prompts,
                    redact_pii=redact_pii,
                    extra_patterns=extra_patterns,
                )
                spans_out.append(
                    {
                        "span_id": str(span.get("spanId") or uuid.uuid4().hex[:16]),
                        "org_id": org_id,
                        "project_id": project_id,
                        "trace_id": str(span.get("traceId") or uuid.uuid4().hex),
                        "parent_span_id": str(span.get("parentSpanId") or ""),
                        "service_name": service_name,
                        "name": str(span.get("name") or "span"),
                        "kind": str(span.get("kind") or "CLIENT"),
                        "start_time": _parse_ts(start_ns) if start_ns else datetime.now(UTC),
                        "end_time": _parse_ts(end_ns) if end_ns else datetime.now(UTC),
                        "duration_ms": round(duration_ms, 2),
                        "status": status_str,
                        "attributes": clean_attrs,
                    }
                )

                # Promote GenAI semantic convention spans to canonical AI telemetry events.
                if any(k.startswith("gen_ai.") for k in attrs):
                    provider = attrs.get("gen_ai.system") or attrs.get("gen_ai.provider.name") or "unknown"
                    model = attrs.get("gen_ai.request.model") or attrs.get("gen_ai.response.model") or "unknown"
                    events_out.append(
                        normalize_telemetry_event(
                            {
                                "environment": attrs.get("deployment.environment", environment),
                                "service_name": service_name,
                                "trace_id": span.get("traceId"),
                                "span_id": span.get("spanId"),
                                "parent_span_id": span.get("parentSpanId"),
                                "timestamp": start_ns or datetime.now(UTC),
                                "source": "otlp",
                                "feature": attrs.get("sentinel.feature", span.get("name", "gen_ai")),
                                "operation": attrs.get("gen_ai.operation.name", "chat"),
                                "provider": provider,
                                "model": model,
                                "input_tokens": attrs.get("gen_ai.usage.input_tokens", attrs.get("gen_ai.usage.prompt_tokens", 0)),
                                "output_tokens": attrs.get("gen_ai.usage.output_tokens", attrs.get("gen_ai.usage.completion_tokens", 0)),
                                "cached_tokens": attrs.get("gen_ai.usage.cached_tokens", 0),
                                "retry_count": attrs.get("sentinel.retry_count", 0),
                                "latency_ms": duration_ms,
                                "status": "timeout" if "timeout" in str(status_obj.get("message", "")).lower() else status_str,
                                "error_type": attrs.get("error.type", "ProviderError" if is_error else ""),
                                "error_message": status_obj.get("message", ""),
                                "attributes": clean_attrs,
                            },
                            org_id=org_id,
                            project_id=project_id,
                            capture_prompts=capture_prompts,
                            redact_pii=redact_pii,
                            extra_patterns=extra_patterns,
                            default_source="otlp",
                        )
                    )

    return spans_out, events_out


def parse_otlp_metrics_payload(
    payload: dict[str, Any],
    *,
    org_id: str,
    project_id: str,
    capture_prompts: bool = False,
    redact_pii: bool = True,
    extra_patterns: list[str] | None = None,
) -> list[dict[str, Any]]:
    metrics_out: list[dict[str, Any]] = []
    for rm in payload.get("resourceMetrics", []):
        res_attrs = _otlp_attrs_to_dict(rm.get("resource", {}).get("attributes"))
        env = str(res_attrs.get("deployment.environment", "production")).lower()
        for sm in rm.get("scopeMetrics", []) or rm.get("instrumentationLibraryMetrics", []):
            for metric in sm.get("metrics", []):
                name = str(metric.get("name") or "metric")
                unit = str(metric.get("unit") or "")
                points = (
                    metric.get("gauge", {}).get("dataPoints", [])
                    or metric.get("sum", {}).get("dataPoints", [])
                    or metric.get("histogram", {}).get("dataPoints", [])
                )
                for pt in points:
                    attrs = _otlp_attrs_to_dict(pt.get("attributes"))
                    val = pt.get("asDouble")
                    if val is None:
                        val = pt.get("asInt", pt.get("sum", 0.0))
                    ts_ns = pt.get("timeUnixNano")
                    metrics_out.append(
                        {
                            "org_id": org_id,
                            "project_id": project_id,
                            "environment": str(attrs.get("deployment.environment", env)).lower(),
                            "metric_name": name,
                            "value": safe_float(val, 0.0),
                            "unit": unit,
                            "timestamp": _parse_ts(safe_int(ts_ns, 0)) if ts_ns else datetime.now(UTC),
                            "attributes": redact_attributes(
                                {**res_attrs, **attrs},
                                capture_prompts=capture_prompts,
                                redact_pii=redact_pii,
                                extra_patterns=extra_patterns,
                            ),
                        }
                    )
    return metrics_out
