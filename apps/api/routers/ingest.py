from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from apps.api.deps import authenticate_ingest_key, get_bus, get_store
from integrations.litellm.adapter import normalize_litellm_callback
from packages.core.analytics import AnalyticsStore
from packages.core.config import get_settings
from packages.core.db import get_db
from packages.core.models import APIKey, Project
from packages.core.queue import RuntimeBus
from services.ingestion.pipeline import (
    ingest_events,
    ingest_logs,
    ingest_metrics,
    ingest_otlp_metrics,
    ingest_otlp_traces,
)
from services.notifications.hub import create_notification, hub, notification_to_payload

router = APIRouter(tags=["ingestion"])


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


@router.post("/api/v1/ingest/litellm", status_code=status.HTTP_202_ACCEPTED)
def ingest_litellm_endpoint(
    payload: dict[str, Any],
    auth: tuple[Project, APIKey] = Depends(authenticate_ingest_key),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
    bus: RuntimeBus = Depends(get_bus),
):
    project, _ = auth
    canonical = normalize_litellm_callback(payload)
    return ingest_events(db, store, bus, project, [canonical], default_source="litellm")


@router.post("/v1/traces", status_code=status.HTTP_202_ACCEPTED)
def otlp_traces_endpoint(
    payload: dict[str, Any],
    auth: tuple[Project, APIKey] = Depends(authenticate_ingest_key),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
    bus: RuntimeBus = Depends(get_bus),
):
    project, _ = auth
    return ingest_otlp_traces(db, store, bus, project, payload)


@router.post("/v1/metrics", status_code=status.HTTP_202_ACCEPTED)
def otlp_metrics_endpoint(
    payload: dict[str, Any],
    auth: tuple[Project, APIKey] = Depends(authenticate_ingest_key),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = auth
    return ingest_otlp_metrics(store, project, payload)
