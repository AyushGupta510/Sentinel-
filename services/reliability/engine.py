from __future__ import annotations

import operator
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.analytics import AnalyticsStore
from packages.core.models import AlertRule, Deployment, Incident

_OPS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}

_METRIC_MAP = {
    "error_rate": "error_rate",
    "latency_p50": "latency_p50_ms",
    "latency_p50_ms": "latency_p50_ms",
    "latency_p95": "latency_p95_ms",
    "latency_p95_ms": "latency_p95_ms",
    "timeout_rate": "timeout_rate",
    "provider_error_rate": "provider_error_rate",
    "retry_rate": "retry_rate",
    "request_count": "request_count",
}


def ensure_default_alert_rules(db: Session, org_id: str, project_id: str) -> list[AlertRule]:
    existing = list(
        db.scalars(
            select(AlertRule).where(AlertRule.org_id == org_id, AlertRule.project_id == project_id)
        ).all()
    )
    if existing:
        return existing
    defaults = [
        AlertRule(
            org_id=org_id,
            project_id=project_id,
            name="High Error Rate (>5%)",
            environment="production",
            metric="error_rate",
            operator=">",
            threshold=0.05,
            window_seconds=300,
            min_requests=5,
            severity="critical",
        ),
        AlertRule(
            org_id=org_id,
            project_id=project_id,
            name="High p95 Latency (>2500ms)",
            environment="production",
            metric="latency_p95",
            operator=">",
            threshold=2500.0,
            window_seconds=300,
            min_requests=5,
            severity="warning",
        ),
        AlertRule(
            org_id=org_id,
            project_id=project_id,
            name="Elevated Provider Failure Rate (>10%)",
            environment="production",
            metric="provider_error_rate",
            operator=">",
            threshold=0.10,
            window_seconds=300,
            min_requests=5,
            severity="critical",
        ),
        AlertRule(
            org_id=org_id,
            project_id=project_id,
            name="High Retry Rate (>15%)",
            environment="production",
            metric="retry_rate",
            operator=">",
            threshold=0.15,
            window_seconds=300,
            min_requests=5,
            severity="warning",
        ),
    ]
    db.add_all(defaults)
    db.commit()
    return defaults


def compute_health_status(
    summary: dict[str, Any],
    open_incidents: list[Incident],
    min_requests: int = 5,
) -> str:
    if any(i.severity == "critical" and i.status in ("open", "investigating", "awaiting_approval") for i in open_incidents):
        return "critical"
    if any(i.status in ("open", "investigating", "awaiting_approval") for i in open_incidents):
        return "warning"
    req_count = int(summary.get("request_count", 0))
    if req_count == 0:
        return "idle"
    if req_count < min_requests:
        return "healthy"
    if summary.get("error_rate", 0.0) >= 0.05 or summary.get("timeout_rate", 0.0) >= 0.05:
        return "critical"
    if summary.get("error_rate", 0.0) >= 0.02 or summary.get("latency_p95_ms", 0.0) >= 2000:
        return "warning"
    return "healthy"


def evaluate_alert_rules(
    db: Session,
    store: AnalyticsStore,
    org_id: str,
    project_id: str,
    now: datetime | None = None,
) -> list[Incident]:
    """Deterministically evaluate alert rules against measured telemetry windows."""
    ts = now or datetime.now(UTC)
    rules = list(
        db.scalars(
            select(AlertRule).where(
                AlertRule.org_id == org_id,
                AlertRule.project_id == project_id,
                AlertRule.enabled.is_(True),
            )
        ).all()
    )
    created: list[Incident] = []
    dirty = False
    for rule in rules:
        cmp_fn = _OPS.get(rule.operator)
        if cmp_fn is None:
            continue
        window_start = ts - timedelta(seconds=rule.window_seconds)
        baseline_start = window_start - timedelta(seconds=rule.window_seconds)
        summary = store.summarize_window(org_id, project_id, rule.environment, since=window_start, until=ts)
        if summary["request_count"] < rule.min_requests:
            continue

        metric_key = _METRIC_MAP.get(rule.metric, rule.metric)
        observed = float(summary.get(metric_key, 0.0))
        if not cmp_fn(observed, rule.threshold):
            continue

        # Cooldown / duplicate open incident check.
        cooldown_cutoff = ts - timedelta(seconds=rule.cooldown_seconds)
        existing = db.scalar(
            select(Incident).where(
                Incident.org_id == org_id,
                Incident.project_id == project_id,
                Incident.rule_id == rule.id,
                Incident.status.in_(("open", "investigating", "awaiting_approval")),
                Incident.started_at >= cooldown_cutoff,
            )
        )
        if existing:
            if existing.observed_value != observed:
                existing.observed_value = observed
                dirty = True
            continue

        baseline = store.summarize_window(org_id, project_id, rule.environment, since=baseline_start, until=window_start)
        baseline_val = float(baseline.get(metric_key, 0.0))

        # Correlate with any deployment in the last 2 hours.
        recent_deploy = db.scalar(
            select(Deployment)
            .where(
                Deployment.org_id == org_id,
                Deployment.project_id == project_id,
                Deployment.environment == rule.environment,
                Deployment.deployed_at >= ts - timedelta(hours=2),
            )
            .order_by(Deployment.deployed_at.desc())
            .limit(1)
        )

        incident = Incident(
            org_id=org_id,
            project_id=project_id,
            environment=rule.environment,
            rule_id=rule.id,
            correlated_deployment_id=recent_deploy.id if recent_deploy else None,
            title=f"{rule.name} ({rule.environment})",
            description=(
                f"Deterministic alert rule triggered: {rule.metric} observed {observed} "
                f"{rule.operator} threshold {rule.threshold} over {summary['request_count']} requests "
                f"(baseline: {baseline_val})."
            ),
            severity=rule.severity,
            status="open",
            trigger_metric=rule.metric,
            threshold_value=rule.threshold,
            observed_value=observed,
            baseline_value=baseline_val,
            started_at=ts,
        )
        db.add(incident)
        db.flush()
        created.append(incident)
        dirty = True

    if dirty:
        db.commit()
    return created
