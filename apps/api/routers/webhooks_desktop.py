from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any

import jwt
from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.deps import get_current_user, get_store
from integrations.github.analyzer import parse_github_deployment_webhook
from integrations.sentry.adapter import parse_sentry_webhook_to_log
from integrations.vercel.client import parse_vercel_webhook
from packages.core.analytics import AnalyticsStore
from packages.core.config import get_settings
from packages.core.db import get_db
from packages.core.models import (
    Deployment,
    DesktopDevice,
    Incident,
    Membership,
    Notification,
    Project,
    User,
)
from packages.core.security import decode_token, hash_api_key, verify_hmac_signature
from services.ingestion.pipeline import ingest_logs
from services.notifications.hub import hub

router = APIRouter(tags=["webhooks-desktop"])


# ---------------------------------------------------------------------------
# External Webhooks (GitHub, Vercel, Sentry)
# ---------------------------------------------------------------------------


@router.post("/api/v1/webhooks/github")
async def github_webhook(
    request: Request,
    x_github_event: str = Header(default="push", alias="X-GitHub-Event"),
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    project_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    body = await request.body()
    secret = get_settings().github_webhook_secret
    if secret and not verify_hmac_signature(body, x_hub_signature_256, secret, prefix="sha256="):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid GitHub webhook signature")

    payload = await request.json()
    dep_data = parse_github_deployment_webhook(payload, x_github_event)
    if not dep_data:
        return {"ignored": True, "event": x_github_event}

    project = db.get(Project, project_id) if project_id else None
    if not project:
        repo_html = (payload.get("repository") or {}).get("html_url", "")
        if repo_html:
            project = db.scalar(select(Project).where(Project.repo_url == repo_html))
    if not project:
        return {"accepted": False, "reason": "No matching project found"}

    dep = Deployment(org_id=project.org_id, project_id=project.id, **dep_data)
    db.add(dep)
    db.commit()
    return {"accepted": True, "deployment_id": dep.id}


@router.post("/api/v1/webhooks/vercel")
async def vercel_webhook(
    request: Request,
    x_vercel_signature: str | None = Header(default=None, alias="x-vercel-signature"),
    project_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    body = await request.body()
    secret = get_settings().vercel_webhook_secret
    if secret and not verify_hmac_signature(body, x_vercel_signature, secret, prefix=""):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Vercel signature")
    payload = await request.json()
    dep_data = parse_vercel_webhook(payload)
    project = db.get(Project, project_id) if project_id else None
    if not project:
        return {"accepted": False, "reason": "Provide ?project_id=... query parameter"}
    dep = Deployment(org_id=project.org_id, project_id=project.id, **dep_data)
    db.add(dep)
    db.commit()
    return {"accepted": True, "deployment_id": dep.id}


@router.post("/api/v1/webhooks/sentry")
async def sentry_webhook(
    request: Request,
    project_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    payload = await request.json()
    project = db.get(Project, project_id) if project_id else None
    if not project:
        return {"accepted": False, "reason": "Provide ?project_id=... query parameter"}
    log_entry = parse_sentry_webhook_to_log(payload)
    ingest_logs(store, project, [log_entry])
    return {"accepted": True}


# ---------------------------------------------------------------------------
# Notifications & Desktop Cat Companion Pairing / State
# ---------------------------------------------------------------------------


class PairDeviceRequest(BaseModel):
    device_name: str = Field(default="Sentinel Cat Desktop", min_length=2, max_length=120)
    org_id: str | None = None
    event_filters: list[str] = Field(default_factory=lambda: ["incident", "cost", "approval", "verification"])


class UpdateDeviceRequest(BaseModel):
    enabled: bool | None = None
    paused: bool | None = None
    event_filters: list[str] | None = None


@router.get("/api/v1/notifications")
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org_ids = list(db.scalars(select(Membership.org_id).where(Membership.user_id == user.id)).all())
    if not org_ids:
        return []
    rows = list(
        db.scalars(
            select(Notification).where(Notification.org_id.in_(org_ids)).order_by(Notification.created_at.desc()).limit(50)
        ).all()
    )
    return [
        {
            "id": n.id, "project_id": n.project_id, "severity": n.severity,
            "category": n.category, "title": n.title, "body": n.body,
            "link": n.link, "cat_state": n.cat_state,
            "read_at": n.read_at.isoformat() if n.read_at else None,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/api/v1/desktop/pair", status_code=status.HTTP_201_CREATED)
def pair_desktop_device(
    payload: PairDeviceRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = payload.org_id
    if not org_id:
        mem = db.scalar(select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at.asc()))
        if not mem:
            raise HTTPException(status_code=400, detail="No organization found")
        org_id = mem.org_id
    else:
        mem = db.scalar(select(Membership).where(Membership.user_id == user.id, Membership.org_id == org_id))
        if not mem:
            raise HTTPException(status_code=403, detail="Tenant access denied")

    raw_token = f"cat_{secrets.token_urlsafe(32)}"
    dev = DesktopDevice(
        org_id=org_id,
        user_id=user.id,
        device_name=payload.device_name,
        token_hash=hash_api_key(raw_token),
        event_filters=payload.event_filters,
    )
    db.add(dev)
    db.commit()
    return {
        "device_id": dev.id,
        "org_id": dev.org_id,
        "device_name": dev.device_name,
        "pairing_token": raw_token,
        "enabled": dev.enabled,
        "paused": dev.paused,
        "event_filters": dev.event_filters,
    }


@router.get("/api/v1/desktop/devices")
def list_desktop_devices(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    devs = list(db.scalars(select(DesktopDevice).where(DesktopDevice.user_id == user.id)).all())
    return [
        {
            "id": d.id, "org_id": d.org_id, "device_name": d.device_name,
            "enabled": d.enabled, "paused": d.paused, "event_filters": d.event_filters,
            "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
        }
        for d in devs
    ]


@router.patch("/api/v1/desktop/devices/{device_id}")
def update_desktop_device(
    device_id: str,
    payload: UpdateDeviceRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dev = db.scalar(select(DesktopDevice).where(DesktopDevice.id == device_id, DesktopDevice.user_id == user.id))
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found")
    for field in ("enabled", "paused", "event_filters"):
        val = getattr(payload, field)
        if val is not None:
            setattr(dev, field, val)
    db.commit()
    return {"id": dev.id, "enabled": dev.enabled, "paused": dev.paused, "event_filters": dev.event_filters}


@router.delete("/api/v1/desktop/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_desktop_device(
    device_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dev = db.scalar(select(DesktopDevice).where(DesktopDevice.id == device_id, DesktopDevice.user_id == user.id))
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found")
    db.delete(dev)
    db.commit()


def _compute_org_health(db: Session, org_id: str) -> tuple[str, int, int]:
    """Compute canonical operational CatState, open incident count, and project count for an org."""
    open_incs = list(
        db.scalars(
            select(Incident).where(
                Incident.org_id == org_id,
                Incident.status.in_(("open", "investigating", "awaiting_approval")),
            )
        ).all()
    )
    projects = list(db.scalars(select(Project).where(Project.org_id == org_id)).all())
    overall_health = "healthy" if projects else "idle"
    if any(i.severity == "critical" for i in open_incs):
        overall_health = "critical"
    elif any(i.status == "investigating" for i in open_incs):
        overall_health = "working"
    elif open_incs:
        overall_health = "warning"
    return overall_health, len(open_incs), len(projects)


@router.get("/api/v1/desktop/state")
def get_desktop_state(
    x_sentinel_device_token: str | None = Header(default=None, alias="X-Sentinel-Device-Token"),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    raw_token = x_sentinel_device_token
    if not raw_token and authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing device token")

    dev = db.scalar(select(DesktopDevice).where(DesktopDevice.token_hash == hash_api_key(raw_token)))
    if not dev or not dev.enabled:
        raise HTTPException(status_code=401, detail="Invalid or disabled device token")

    dev.last_seen_at = datetime.now(UTC)
    overall_health, open_incident_count, project_count = _compute_org_health(db, dev.org_id)
    db.commit()
    return {
        "device_id": dev.id,
        "paused": dev.paused,
        "event_filters": dev.event_filters,
        "cat_state": overall_health,
        "open_incidents": open_incident_count,
        "projects": project_count,
        "dashboard_url": get_settings().public_web_url,
        "updated_at": datetime.now(UTC).isoformat(),
    }


@router.websocket("/ws/notifications")
async def notifications_ws(
    websocket: WebSocket,
    token: str = Query(default=""),
    db: Session = Depends(get_db),
):
    org_id: str | None = None
    device_meta: dict[str, Any] | None = None

    if token.startswith("cat_"):
        dev = db.scalar(select(DesktopDevice).where(DesktopDevice.token_hash == hash_api_key(token)))
        if dev and dev.enabled:
            org_id = dev.org_id
            device_meta = {
                "device_id": dev.id,
                "enabled": dev.enabled,
                "paused": dev.paused,
                "event_filters": dev.event_filters,
            }
            dev.last_seen_at = datetime.now(UTC)
            db.commit()
    elif token:
        try:
            decoded = decode_token(token, expected_type="access")
            mem = db.scalar(select(Membership).where(Membership.user_id == decoded["sub"]))
            if mem:
                org_id = mem.org_id
        except jwt.PyJWTError:
            org_id = None

    if not org_id:
        await websocket.close(code=4401)
        return

    overall_health, open_incident_count, _ = _compute_org_health(db, org_id)
    await hub.connect(org_id, websocket, device_meta=device_meta)
    try:
        await websocket.send_json(
            {
                "type": "connected",
                "org_id": org_id,
                "cat_state": overall_health,
                "open_incidents": open_incident_count,
            }
        )
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        await hub.disconnect(org_id, websocket)
