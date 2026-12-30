from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from packages.core.analytics import get_analytics_store
from packages.core.config import get_settings
from packages.core.db import db_session, init_db
from packages.core.logging import configure_logging, get_logger
from packages.core.models import Project
from packages.core.queue import get_runtime_bus
from services.cost_intelligence.engine import detect_cost_anomalies
from services.reliability.engine import evaluate_alert_rules

logger = get_logger(__name__)


def run_worker_cycle() -> dict[str, int]:
    """Execute one background maintenance & detection pass across all projects."""
    store = get_analytics_store()
    bus = get_runtime_bus()
    drained = 0
    incidents_created = 0
    anomalies_detected = 0
    rows_pruned = 0

    while bus.queue.dequeue("telemetry_postprocess") is not None:
        drained += 1

    with db_session() as db:
        projects = list(db.scalars(select(Project)).all())
        now = datetime.now(UTC)
        for project in projects:
            incs = evaluate_alert_rules(db, store, project.org_id, project.id, now=now)
            incidents_created += len(incs)
            anoms = detect_cost_anomalies(db, store, project.org_id, project.id)
            anomalies_detected += len(anoms)
            cutoff = now - timedelta(days=max(1, project.retention_days))
            rows_pruned += store.delete_older_than(project.id, cutoff, org_id=project.org_id)

    return {
        "drained_jobs": drained,
        "incidents_created": incidents_created,
        "anomalies_detected": anomalies_detected,
        "rows_pruned": rows_pruned,
    }


def main(poll_seconds: int = 15) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    init_db()
    logger.info("sentinel_worker_started", poll_seconds=poll_seconds)
    while True:
        try:
            stats = run_worker_cycle()
            logger.info("worker_cycle_complete", **stats)
        except Exception as exc:
            logger.error("worker_cycle_error", error=str(exc))
        time.sleep(poll_seconds)


if __name__ == "__main__":
    main()
