from __future__ import annotations

import signal
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select

from packages.core.analytics import get_analytics_store
from packages.core.config import get_settings
from packages.core.db import db_session, init_db
from packages.core.logging import configure_logging, get_logger
from packages.core.models import DesktopPairingSession, Project, RefreshToken
from packages.core.queue import get_runtime_bus
from services.cost_intelligence.engine import detect_cost_anomalies
from services.notifications.hub import (
    create_notification,
    notification_to_payload,
    publish_notification_event,
)
from services.reliability.engine import evaluate_alert_rules

logger = get_logger(__name__)

_shutdown_requested = False


def _handle_shutdown(signum: int, _frame: Any) -> None:
    global _shutdown_requested
    _shutdown_requested = True
    logger.info("sentinel_worker_shutdown_signal", signal=signum)


def _write_heartbeat(bus: Any, stats: dict[str, int]) -> None:
    now_ts = time.time()
    payload = {
        "ts": now_ts,
        "iso": datetime.now(UTC).isoformat(),
        "last_cycle": stats,
    }
    try:
        bus.cache.set("worker:heartbeat", payload, ttl_seconds=300)
    except Exception as exc:
        logger.warning("worker_heartbeat_cache_failed", error=str(exc))

    hb_file = get_settings().worker_heartbeat_file
    if hb_file:
        try:
            path = Path(hb_file)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(now_ts), encoding="utf-8")
        except Exception as exc:
            logger.warning("worker_heartbeat_file_failed", error=str(exc))


def _cleanup_expired_auth_artifacts(db: Any, now: datetime) -> tuple[int, int]:
    """Delete expired refresh tokens and used/expired pairing sessions."""
    refresh_res = db.execute(delete(RefreshToken).where(RefreshToken.expires_at < now))
    pairing_res = db.execute(
        delete(DesktopPairingSession).where(DesktopPairingSession.expires_at < now)
    )
    return int(refresh_res.rowcount or 0), int(pairing_res.rowcount or 0)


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
        now = datetime.now(UTC)
        expired_refresh, expired_pairings = _cleanup_expired_auth_artifacts(db, now)
        projects = list(db.scalars(select(Project)).all())
        for project in projects:
            incs = evaluate_alert_rules(db, store, project.org_id, project.id, now=now)
            incidents_created += len(incs)
            if incs:
                note = create_notification(
                    db,
                    org_id=project.org_id,
                    project_id=project.id,
                    severity="critical",
                    category="incident",
                    title=f"{len(incs)} new incident(s) detected",
                    body=f"Project '{project.name}' crossed a reliability threshold.",
                    link=f"/projects/{project.id}/incidents",
                    cat_state="critical",
                )
                publish_notification_event(project.org_id, notification_to_payload(note))

            anoms = detect_cost_anomalies(db, store, project.org_id, project.id)
            anomalies_detected += len(anoms)
            if anoms:
                note = create_notification(
                    db,
                    org_id=project.org_id,
                    project_id=project.id,
                    severity="warning",
                    category="cost",
                    title=f"{len(anoms)} cost anomaly/anomalies detected",
                    body=anoms[0].explanation[:240],
                    link=f"/projects/{project.id}/costs",
                    cat_state="warning",
                )
                publish_notification_event(project.org_id, notification_to_payload(note))

            cutoff = now - timedelta(days=max(1, project.retention_days))
            rows_pruned += store.delete_older_than(project.id, cutoff, org_id=project.org_id)

    stats = {
        "drained_jobs": drained,
        "incidents_created": incidents_created,
        "anomalies_detected": anomalies_detected,
        "rows_pruned": rows_pruned,
        "expired_refresh_tokens_pruned": expired_refresh,
        "expired_pairing_sessions_pruned": expired_pairings,
    }
    _write_heartbeat(bus, stats)
    return stats


def main(poll_seconds: int = 15) -> None:
    global _shutdown_requested
    _shutdown_requested = False
    signal.signal(signal.SIGTERM, _handle_shutdown)
    signal.signal(signal.SIGINT, _handle_shutdown)

    settings = get_settings()
    configure_logging(settings.log_level)
    settings.validate_production_config()
    init_db()
    logger.info("sentinel_worker_started", env=settings.env, poll_seconds=poll_seconds)
    while not _shutdown_requested:
        started = time.perf_counter()
        try:
            stats = run_worker_cycle()
            logger.info(
                "worker_cycle_complete",
                duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
                **stats,
            )
        except Exception as exc:
            logger.error("worker_cycle_error", error=str(exc))
        # Interruptible sleep so SIGTERM exits promptly.
        for _ in range(max(1, poll_seconds)):
            if _shutdown_requested:
                break
            time.sleep(1)
    logger.info("sentinel_worker_stopped")


if __name__ == "__main__":
    main()
