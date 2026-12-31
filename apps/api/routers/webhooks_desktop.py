from __future__ import annotations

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
    Incident,
    Membership,
    Notification,
    Project,
    User,
)
from packages.core.security import decode_token, verify_hmac_signature
from services.ingestion.pipeline import ingest_logs
from services.notifications.hub import hub

router = APIRouter(tags=["webhooks-notifications"])


def _serialize_notification(n: Notification) -> dict[str, Any]:
    return {
        "id": n.id,
        "org_id": n.org_id,
        "project_id": n.project_id,
        "severity": n.severity,
        "category": n.category,
        "title": n.title,
        "body": n.body,
        "link": n.link,
        "cat_state": n.cat_state,
        "read_at": n.read_at.isoformat() if n.read_at else None,
        "acknowledged_at": n.acknowledged_at.isoformat() if n.acknowledged_at else None,
        "acknowledged_by_type": n.acknowledged_by_type,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


def _compute_org_health(db: Session, org_id: str) -> tuple[str, int, int]:
    """Compute canonical operational mascot state, open incident count, and project count for an org."""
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
    settings = get_settings()
    secret = settings.github_webhook_secret
    if settings.env == "production" and not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GITHUB_WEBHOOK_SECRET must be configured in production",
        )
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
    settings = get_settings()
    secret = settings.vercel_webhook_secret
    if settings.env == "production" and not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="VERCEL_WEBHOOK_SECRET must be configured in production",
        )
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
    sentry_hook_signature: str | None = Header(default=None, alias="Sentry-Hook-Signature"),
    project_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    body = await request.body()
    settings = get_settings()
    secret = settings.sentry_webhook_secret
    if settings.env == "production" and not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SENTRY_WEBHOOK_SECRET must be configured in production",
        )
    if secret and not verify_hmac_signature(body, sentry_hook_signature, secret, prefix=""):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Sentry webhook signature")
    payload = await request.json()
    project = db.get(Project, project_id) if project_id else None
    if not project:
        return {"accepted": False, "reason": "Provide ?project_id=... query parameter"}
    log_entry = parse_sentry_webhook_to_log(payload)
    ingest_logs(store, project, [log_entry])
    return {"accepted": True}


# ---------------------------------------------------------------------------
# Web Notifications & Real-Time WebSocket Stream
# ---------------------------------------------------------------------------


@router.get("/api/v1/notifications")
def list_notifications(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    severity: str | None = Query(default=None),
    acknowledged: bool | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_ids = list(db.scalars(select(Membership.org_id).where(Membership.user_id == user.id)).all())
    if not org_ids:
        return []
    stmt = select(Notification).where(Notification.org_id.in_(org_ids))
    if severity:
        stmt = stmt.where(Notification.severity == severity.strip().lower())
    if acknowledged is True:
        stmt = stmt.where(Notification.acknowledged_at.is_not(None))
    elif acknowledged is False:
        stmt = stmt.where(Notification.acknowledged_at.is_(None))
    rows = list(
        db.scalars(stmt.order_by(Notification.created_at.desc()).offset(offset).limit(limit)).all()
    )
    return [_serialize_notification(n) for n in rows]


@router.post("/api/v1/notifications/{notification_id}/acknowledge")
async def acknowledge_notification_web(
    notification_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_ids = list(db.scalars(select(Membership.org_id).where(Membership.user_id == user.id)).all())
    if not org_ids:
        raise HTTPException(status_code=404, detail="Notification not found")
    note = db.scalar(
        select(Notification).where(Notification.id == notification_id, Notification.org_id.in_(org_ids))
    )
    if not note:
        raise HTTPException(status_code=404, detail="Notification not found")

    if note.acknowledged_at is not None:
        return {
            "id": note.id,
            "acknowledged_at": note.acknowledged_at.isoformat(),
            "acknowledged_by_type": note.acknowledged_by_type or "user",
            "already_acknowledged": True,
        }

    now = datetime.now(UTC)
    note.acknowledged_at = now
    note.acknowledged_by_type = "user"
    if note.read_at is None:
        note.read_at = now
    db.commit()

    ack_iso = note.acknowledged_at.isoformat()
    await hub.broadcast(
        note.org_id,
        {
            "type": "notification_ack",
            "id": note.id,
            "acknowledged_at": ack_iso,
            "acknowledged_by_type": "user",
        },
    )
    return {
        "id": note.id,
        "acknowledged_at": ack_iso,
        "acknowledged_by_type": "user",
        "already_acknowledged": False,
    }


@router.websocket("/ws/notifications")
async def notifications_ws(
    websocket: WebSocket,
    token: str = Query(default=""),
    db: Session = Depends(get_db),
):
    org_id: str | None = None
    if token:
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
    await hub.connect(org_id, websocket)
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
