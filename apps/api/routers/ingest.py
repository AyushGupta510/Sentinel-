from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from prometheus_client import Counter
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from apps.api.deps import authenticate_ingest_key, get_bus, get_store
from packages.core.analytics import AnalyticsStore
from packages.core.config import get_settings
from packages.core.db import get_db
from packages.core.models import APIKey, Project
from packages.core.queue import RuntimeBus
from services.ingestion.pipeline import (
    ingest_events,
    ingest_logs,
    ingest_metrics,
)
from services.notifications.hub import create_notification, hub, notification_to_payload

router = APIRouter(tags=["ingestion"])

INGEST_EVENTS_TOTAL = Counter(
    "sentinel_ingest_events_total",
    "Total SDK telemetry events processed by ingestion",
    ["outcome"],
)


class EventsBatchRequest(BaseModel):
    events: list[dict[str, Any]] = Field(default_factory=list)


class LogsBatchRequest(BaseModel):
    logs: list[dict[str, Any]] = Field(default_factory=list)


class MetricsBatchRequest(BaseModel):
    metrics: list[dict[str, Any]] = Field(default_factory=list)


@router.post("/api/v1/ingest/events", status_code=status.HTTP_202_ACCEPTED)
async def ingest_events_endpoint(
    payload: EventsBatchRequest,
    auth: tuple[Project, APIKey] = Depends(authenticate_ingest_key),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
    bus: RuntimeBus = Depends(get_bus),
):
    project, _ = auth
    max_batch = get_settings().max_ingest_batch_size
    if len(payload.events) > max_batch:
        raise HTTPException(status_code=413, detail=f"Batch exceeds max size of {max_batch}")
    result = ingest_events(db, store, bus, project, payload.events)
    INGEST_EVENTS_TOTAL.labels("accepted").inc(int(result.get("accepted", 0)))
    INGEST_EVENTS_TOTAL.labels("rejected").inc(int(result.get("rejected", 0)))
    if result["new_incidents"]:
        note = create_notification(
            db,
            org_id=project.org_id,
            project_id=project.id,
            severity="critical",
            category="incident",
            title=f"{len(result['new_incidents'])} new incident(s) detected",
            body=f"Project '{project.name}' crossed a reliability threshold.",
            link=f"/projects/{project.id}/incidents",
            cat_state="critical",
        )
        await hub.broadcast(project.org_id, notification_to_payload(note))
    return result


@router.post("/api/v1/ingest/logs", status_code=status.HTTP_202_ACCEPTED)
def ingest_logs_endpoint(
    payload: LogsBatchRequest,
    auth: tuple[Project, APIKey] = Depends(authenticate_ingest_key),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = auth
    max_batch = get_settings().max_ingest_batch_size
    if len(payload.logs) > max_batch:
        raise HTTPException(status_code=413, detail=f"Batch exceeds max size of {max_batch}")
    count = ingest_logs(store, project, payload.logs)
    return {"accepted": count}


@router.post("/api/v1/ingest/metrics", status_code=status.HTTP_202_ACCEPTED)
def ingest_metrics_endpoint(
    payload: MetricsBatchRequest,
    auth: tuple[Project, APIKey] = Depends(authenticate_ingest_key),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = auth
    max_batch = get_settings().max_ingest_batch_size
    if len(payload.metrics) > max_batch:
        raise HTTPException(status_code=413, detail=f"Batch exceeds max size of {max_batch}")
    count = ingest_metrics(store, project, payload.metrics)
    return {"accepted": count}
