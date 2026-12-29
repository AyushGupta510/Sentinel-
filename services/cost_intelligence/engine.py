from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.analytics import AnalyticsStore
from packages.core.models import BilledCostRecord, CostAnomaly


def get_cost_summary(
    db: Session,
    store: AnalyticsStore,
    org_id: str,
    project_id: str,
    environment: str | None = None,
    hours: int = 24,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    since = now - timedelta(hours=hours)
    window = store.summarize_window(org_id, project_id, environment, since=since, until=now)

    # Fetch provider-reported billed & invoice-reconciled records strictly scoped to tenant.
    billed_stmt = select(BilledCostRecord).where(
        BilledCostRecord.org_id == org_id,
        BilledCostRecord.project_id == project_id,
        BilledCostRecord.period_end >= since,
    )
    if environment:
        billed_stmt = billed_stmt.where(BilledCostRecord.environment == environment)
    billed_rows = list(db.scalars(billed_stmt).all())

    provider_billed_usd = round(
        sum(r.amount_usd for r in billed_rows if r.cost_type == "provider_billed"), 6
    )
    invoice_reconciled_usd = round(
        sum(r.amount_usd for r in billed_rows if r.cost_type == "invoice_reconciled"), 6
    )

    by_model = store.cost_breakdown(org_id, project_id, environment, since=since, until=now, group_by="model")
    by_feature = store.cost_breakdown(org_id, project_id, environment, since=since, until=now, group_by="feature")
    by_provider = store.cost_breakdown(org_id, project_id, environment, since=since, until=now, group_by="provider")

    return {
        "window_hours": hours,
        "since": since.isoformat(),
        "until": now.isoformat(),
        # Explicitly distinguish the three cost types per product documentation.
        "estimated_api_cost_usd": window["estimated_cost_usd"],
        "provider_reported_billed_usd": provider_billed_usd,
        "invoice_reconciled_usd": invoice_reconciled_usd,
        "retry_cost_usd": window["retry_cost_usd"],
        "cost_per_successful_op_usd": window["cost_per_successful_op_usd"],
        "input_tokens": window["input_tokens"],
        "output_tokens": window["output_tokens"],
        "cached_tokens": window["cached_tokens"],
        "request_count": window["request_count"],
        "success_count": window["success_count"],
        "by_model": by_model,
        "by_feature": by_feature,
        "by_provider": by_provider,
        "disclaimer": "Estimated API cost is calculated from observed token usage and versioned price snapshots; it is not an invoice.",
    }


def detect_cost_anomalies(
    db: Session,
    store: AnalyticsStore,
    org_id: str,
    project_id: str,
    environment: str = "production",
    window_hours: int = 1,
    spike_pct_threshold: float = 50.0,
    min_baseline_usd: float = 0.001,
) -> list[CostAnomaly]:
    """Compare current window cost vs previous baseline window across total, feature, model, and retries."""
    now = datetime.now(UTC)
    current_start = now - timedelta(hours=window_hours)
    baseline_start = current_start - timedelta(hours=window_hours)

    curr = store.summarize_window(org_id, project_id, environment, since=current_start, until=now)
    base = store.summarize_window(org_id, project_id, environment, since=baseline_start, until=current_start)

    detected: list[CostAnomaly] = []

    def _maybe_record(dimension: str, dim_val: str, base_cost: float, curr_cost: float, note: str) -> None:
        if curr_cost <= 0:
            return
        if base_cost < min_baseline_usd:
            if curr_cost < min_baseline_usd * 5:
                return
            delta_pct = 100.0
        else:
            delta_pct = round(((curr_cost - base_cost) / base_cost) * 100.0, 2)
        if delta_pct >= spike_pct_threshold:
            anomaly = CostAnomaly(
                org_id=org_id,
                project_id=project_id,
                environment=environment,
                dimension=dimension,
                dimension_value=dim_val,
                baseline_cost_usd=round(base_cost, 6),
                observed_cost_usd=round(curr_cost, 6),
                delta_pct=delta_pct,
                explanation=note,
            )
            db.add(anomaly)
            detected.append(anomaly)

    _maybe_record(
        "total",
        environment,
        base["estimated_cost_usd"],
        curr["estimated_cost_usd"],
        f"Estimated spend increased by {round(((curr['estimated_cost_usd'] - max(base['estimated_cost_usd'], 1e-6)) / max(base['estimated_cost_usd'], 1e-6)) * 100, 1)}% "
        f"(${base['estimated_cost_usd']:.4f} → ${curr['estimated_cost_usd']:.4f}) compared with previous {window_hours}h window.",
    )
    _maybe_record(
        "retries",
        "retry_overhead",
        base["retry_cost_usd"],
        curr["retry_cost_usd"],
        f"Retry overhead cost spiked from ${base['retry_cost_usd']:.4f} to ${curr['retry_cost_usd']:.4f} ({curr['retry_count']} retries).",
    )

    for dim in ("feature", "model"):
        base_map = {
            r["key"]: r["estimated_cost_usd"]
            for r in store.cost_breakdown(org_id, project_id, environment, since=baseline_start, until=current_start, group_by=dim)
        }
        curr_rows = store.cost_breakdown(org_id, project_id, environment, since=current_start, until=now, group_by=dim)
        for row in curr_rows:
            k = row["key"]
            b = base_map.get(k, 0.0)
            c = row["estimated_cost_usd"]
            _maybe_record(
                dim,
                k,
                b,
                c,
                f"{dim.capitalize()} '{k}' spend rose from ${b:.4f} to ${c:.4f} across {row['requests']} requests ({row['retries']} retries).",
            )

    if detected:
        db.commit()
    return detected
