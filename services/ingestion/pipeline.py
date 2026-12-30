from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from packages.core.analytics import AnalyticsStore
from packages.core.logging import get_logger
from packages.core.models import ProductMetricEvent, Project
from packages.core.queue import RuntimeBus
from services.cost_intelligence.catalog import get_active_price_snapshot
from services.ingestion.redaction import redact_attributes, redact_text
from services.normalization.normalizer import (
    normalize_telemetry_event,
    parse_otlp_metrics_payload,
    parse_otlp_traces_payload,
    safe_float,
)
from services.reliability.engine import evaluate_alert_rules

logger = get_logger(__name__)


def _estimate_cost_cached(
    db: Session,
    cache: dict[tuple[str, str, str], Any],
    *,
    provider: str,
    model_id: str,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int,
    retry_count: int,
    at_time: datetime,
) -> tuple[float, str]:
    """Per-batch cached price snapshot lookup to avoid N+1 DB queries on large ingest batches."""
    day_bucket = at_time.strftime("%Y-%m-%d")
    key = (provider.lower(), model_id, day_bucket)
    if key not in cache:
        cache[key] = get_active_price_snapshot(db, provider, model_id, at_time)
    snap = cache[key]
    if not snap:
        return 0.0, ""
    safe_in = max(0, input_tokens)
    safe_cached = min(max(0, cached_tokens), safe_in)
    billable_in = safe_in - safe_cached
    base_cost = (
        (billable_in / 1_000_000.0) * snap.input_per_1m_usd
        + (safe_cached / 1_000_000.0) * snap.cached_input_per_1m_usd
        + (max(0, output_tokens) / 1_000_000.0) * snap.output_per_1m_usd
    )
    multiplier = 1.0 + max(0, retry_count)
    return round(base_cost * multiplier, 8), snap.id


def ingest_events(
    db: Session,
    store: AnalyticsStore,
    bus: RuntimeBus,
    project: Project,
    raw_events: list[dict[str, Any]],
    *,
    default_source: str = "sdk_python",
    run_alert_eval: bool = True,
) -> dict[str, Any]:
    extra_patterns = (project.privacy_config or {}).get("extra_redaction_patterns")
    normalized: list[dict[str, Any]] = []
    rejected = 0
    price_cache: dict[tuple[str, str, str], Any] = {}

    for raw in raw_events:
        if not isinstance(raw, dict):
            rejected += 1
            continue
        try:
            ev = normalize_telemetry_event(
                raw,
                org_id=project.org_id,
                project_id=project.id,
                capture_prompts=project.capture_prompts,
                redact_pii=project.redact_pii,
                extra_patterns=extra_patterns,
                default_source=default_source,
            )
            # Always calculate server-side estimated cost from versioned price snapshot at request timestamp.
            est_cost, snap_id = _estimate_cost_cached(
                db,
                price_cache,
                provider=ev["provider"],
                model_id=ev["model"],
                input_tokens=ev["input_tokens"],
                output_tokens=ev["output_tokens"],
                cached_tokens=ev["cached_tokens"],
                retry_count=ev["retry_count"],
                at_time=ev["timestamp"],
            )
            if snap_id:
                ev["estimated_cost_usd"] = est_cost
                ev["price_snapshot_id"] = snap_id
            normalized.append(ev)
        except Exception as exc:
            rejected += 1
            logger.warning("ingest_event_rejected", project_id=project.id, error=str(exc))

    count = store.insert_events(normalized)

    if count > 0 and project.first_telemetry_at is None:
        now = datetime.now(UTC)
        project.first_telemetry_at = now
        created_at = project.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
        ttft_seconds = max(0.0, (now - created_at).total_seconds())
        db.add(
            ProductMetricEvent(
                org_id=project.org_id,
                project_id=project.id,
                event_name="time_to_first_telemetry_seconds",
                value=round(ttft_seconds, 2),
                details={"source": default_source, "first_batch_size": count},
            )
        )
        db.commit()

    bus.queue.enqueue(
        "telemetry_postprocess",
        {"org_id": project.org_id, "project_id": project.id, "ingested": count},
    )

    new_incidents = []
    if run_alert_eval and count > 0:
        new_incidents = evaluate_alert_rules(db, store, project.org_id, project.id)

    return {
        "accepted": count,
        "rejected": rejected,
        "new_incidents": [i.id for i in new_incidents],
        "backend": store.backend_name,
    }


def ingest_logs(
    store: AnalyticsStore,
    project: Project,
    raw_logs: list[dict[str, Any]],
) -> int:
    extra_patterns = (project.privacy_config or {}).get("extra_redaction_patterns")
    cleaned = []
    for item in raw_logs:
        if not isinstance(item, dict):
            continue
        cleaned.append(
            {
                "org_id": project.org_id,
                "project_id": project.id,
                "environment": str(item.get("environment") or "production").lower(),
                "severity": str(item.get("severity") or "INFO").upper(),
                "service_name": str(item.get("service_name") or "default"),
                "trace_id": str(item.get("trace_id") or ""),
                "message": redact_text(
                    str(item.get("message") or ""),
                    redact_pii=project.redact_pii,
                    extra_patterns=extra_patterns,
                )[:4000],
                "timestamp": item.get("timestamp") or datetime.now(UTC),
                "attributes": redact_attributes(
                    item.get("attributes") if isinstance(item.get("attributes"), dict) else {},
                    capture_prompts=project.capture_prompts,
                    redact_pii=project.redact_pii,
                    extra_patterns=extra_patterns,
                ),
            }
        )
    return store.insert_logs(cleaned)


def ingest_metrics(
    store: AnalyticsStore,
    project: Project,
    raw_metrics: list[dict[str, Any]],
) -> int:
    extra_patterns = (project.privacy_config or {}).get("extra_redaction_patterns")
    cleaned = []
    for item in raw_metrics:
        if not isinstance(item, dict):
            continue
        cleaned.append(
            {
                "org_id": project.org_id,
                "project_id": project.id,
                "environment": str(item.get("environment") or "production").lower(),
                "metric_name": str(item.get("metric_name") or item.get("name") or "metric"),
                "value": safe_float(item.get("value"), 0.0),
                "unit": str(item.get("unit") or ""),
                "timestamp": item.get("timestamp") or datetime.now(UTC),
                "attributes": redact_attributes(
                    item.get("attributes") if isinstance(item.get("attributes"), dict) else {},
                    capture_prompts=project.capture_prompts,
                    redact_pii=project.redact_pii,
                    extra_patterns=extra_patterns,
                ),
            }
        )
    return store.insert_metrics(cleaned)


def ingest_otlp_traces(
    db: Session,
    store: AnalyticsStore,
    bus: RuntimeBus,
    project: Project,
    payload: dict[str, Any],
) -> dict[str, Any]:
    extra_patterns = (project.privacy_config or {}).get("extra_redaction_patterns")
    spans, gen_ai_events = parse_otlp_traces_payload(
        payload,
        org_id=project.org_id,
        project_id=project.id,
        capture_prompts=project.capture_prompts,
        redact_pii=project.redact_pii,
        extra_patterns=extra_patterns,
    )
    span_count = store.insert_spans(spans)
    ev_res = (
        ingest_events(db, store, bus, project, gen_ai_events, default_source="otlp")
        if gen_ai_events
        else {"accepted": 0, "new_incidents": []}
    )
    return {
        "spans_accepted": span_count,
        "genai_events_accepted": ev_res["accepted"],
        "new_incidents": ev_res["new_incidents"],
    }


def ingest_otlp_metrics(
    store: AnalyticsStore,
    project: Project,
    payload: dict[str, Any],
) -> dict[str, Any]:
    extra_patterns = (project.privacy_config or {}).get("extra_redaction_patterns")
    metrics = parse_otlp_metrics_payload(
        payload,
        org_id=project.org_id,
        project_id=project.id,
        capture_prompts=project.capture_prompts,
        redact_pii=project.redact_pii,
        extra_patterns=extra_patterns,
    )
    return {"metrics_accepted": store.insert_metrics(metrics)}
