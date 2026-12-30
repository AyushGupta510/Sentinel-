from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime, timedelta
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
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from apps.api.deps import get_bus, get_current_user, get_store
from integrations.github.analyzer import parse_github_deployment_webhook
from integrations.sentry.adapter import parse_sentry_webhook_to_log
from integrations.vercel.client import parse_vercel_webhook
from packages.core.analytics import AnalyticsStore
from packages.core.config import get_settings
from packages.core.db import get_db
from packages.core.models import (
    Deployment,
    DesktopDevice,
    DesktopPairingSession,
    Incident,
    InvestigationRun,
    Membership,
    ModelRecommendation,
    Notification,
    Project,
    User,
    VerificationRecord,
)
from packages.core.queue import RuntimeBus
from packages.core.security import decode_token, hash_api_key, verify_hmac_signature
from services.ingestion.pipeline import ingest_logs
from services.notifications.hub import hub

router = APIRouter(tags=["webhooks-desktop"])

DEFAULT_EVENT_FILTERS = ["incident", "cost", "approval", "verification"]
PAIRING_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PAIRING_CODE_TTL_MINUTES = 10
_PAIRING_CODE_RE = re.compile(r"^SNT-([A-Z0-9]{4})-([A-Z0-9]{4})$")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _generate_pairing_code() -> str:
    p1 = "".join(secrets.choice(PAIRING_CODE_ALPHABET) for _ in range(4))
    p2 = "".join(secrets.choice(PAIRING_CODE_ALPHABET) for _ in range(4))
    return f"SNT-{p1}-{p2}"


def _normalize_pairing_code(raw: str) -> str:
    cleaned = raw.strip().upper().replace(" ", "")
    if _PAIRING_CODE_RE.match(cleaned):
        return cleaned
    compact = cleaned.replace("-", "")
    if compact.startswith("SNT") and len(compact) == 11 and compact[3:].isalnum():
        return f"SNT-{compact[3:7]}-{compact[7:11]}"
    if len(compact) == 8 and compact.isalnum():
        return f"SNT-{compact[0:4]}-{compact[4:8]}"
    return ""


def _clean_filters(filters: list[str] | None) -> list[str]:
    if filters is None:
        return list(DEFAULT_EVENT_FILTERS)
    return list(dict.fromkeys(f.strip() for f in filters if isinstance(f, str) and f.strip()))


def _resolve_user_org_id(db: Session, user: User, requested_org_id: str | None) -> str:
    if not requested_org_id:
        mem = db.scalar(
            select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at.asc())
        )
        if not mem:
            raise HTTPException(status_code=400, detail="No organization found")
        return mem.org_id
    mem = db.scalar(
        select(Membership).where(Membership.user_id == user.id, Membership.org_id == requested_org_id)
    )
    if not mem:
        raise HTTPException(status_code=403, detail="Tenant access denied")
    return mem.org_id


def _device_status_reason(dev: DesktopDevice | None, now: datetime | None = None) -> str | None:
    if dev is None:
        return "Invalid device token"
    if dev.revoked_at is not None:
        return "Device token revoked"
    if not dev.enabled:
        return "Invalid or disabled device token"
    exp = _as_utc(dev.token_expires_at)
    if exp is not None and exp <= (now or datetime.now(UTC)):
        return "Device token expired"
    return None


def _extract_device_token(
    x_sentinel_device_token: str | None,
    authorization: str | None,
) -> str | None:
    if x_sentinel_device_token:
        return x_sentinel_device_token.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return None


def _authenticate_device_token(
    db: Session,
    x_sentinel_device_token: str | None,
    authorization: str | None,
) -> DesktopDevice:
    raw_token = _extract_device_token(x_sentinel_device_token, authorization)
    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing device token")
    dev = db.scalar(select(DesktopDevice).where(DesktopDevice.token_hash == hash_api_key(raw_token)))
    reason = _device_status_reason(dev)
    if reason is not None:
        raise HTTPException(status_code=401, detail=reason)
    assert dev is not None
    return dev


def _serialize_device(d: DesktopDevice) -> dict[str, Any]:
    return {
        "id": d.id,
        "org_id": d.org_id,
        "device_name": d.device_name,
        "platform": d.platform or "unknown",
        "enabled": d.enabled,
        "paused": d.paused,
        "event_filters": d.event_filters,
        "online": hub.is_device_online(d.id),
        "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
        "expires_at": d.token_expires_at.isoformat() if d.token_expires_at else None,
        "revoked_at": d.revoked_at.isoformat() if d.revoked_at else None,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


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
# Notifications & Desktop Cat Companion Pairing / State / Sync
# ---------------------------------------------------------------------------


class PairStartRequest(BaseModel):
    device_name: str = Field(default="Sentinel Desktop", min_length=1, max_length=120)
    org_id: str | None = None
    event_filters: list[str] = Field(default_factory=lambda: list(DEFAULT_EVENT_FILTERS))
    expires_in_days: int = Field(default=90, ge=1, le=365)


class PairClaimRequest(BaseModel):
    pairing_code: str = Field(min_length=4, max_length=32)
    device_name: str | None = Field(default=None, max_length=120)
    platform: str = Field(default="unknown", max_length=32)


class PairDeviceRequest(BaseModel):
    device_name: str = Field(default="Sentinel Cat Desktop", min_length=2, max_length=120)
    org_id: str | None = None
    platform: str = Field(default="unknown", max_length=32)
    event_filters: list[str] = Field(default_factory=lambda: list(DEFAULT_EVENT_FILTERS))
    expires_in_days: int = Field(default=90, ge=1, le=365)


class UpdateDeviceRequest(BaseModel):
    enabled: bool | None = None
    paused: bool | None = None
    event_filters: list[str] | None = None
    device_name: str | None = Field(default=None, min_length=1, max_length=120)


class UpdateSelfDeviceRequest(BaseModel):
    paused: bool | None = None
    event_filters: list[str] | None = None


class DesktopAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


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


@router.post("/api/v1/desktop/pair/start", status_code=status.HTTP_201_CREATED)
def start_desktop_pairing(
    payload: PairStartRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = _resolve_user_org_id(db, user, payload.org_id)
    event_filters = _clean_filters(payload.event_filters)
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=PAIRING_CODE_TTL_MINUTES)

    pairing_code = ""
    code_hash = ""
    for _ in range(5):
        candidate = _generate_pairing_code()
        candidate_hash = hash_api_key(candidate)
        exists = db.scalar(
            select(DesktopPairingSession.id).where(DesktopPairingSession.code_hash == candidate_hash)
        )
        if not exists:
            pairing_code = candidate
            code_hash = candidate_hash
            break
    if not pairing_code:
        raise HTTPException(status_code=500, detail="Could not generate unique pairing code")

    session = DesktopPairingSession(
        org_id=org_id,
        user_id=user.id,
        device_name=payload.device_name.strip() or "Sentinel Desktop",
        code_hash=code_hash,
        event_filters=event_filters,
        token_expires_days=payload.expires_in_days,
        expires_at=expires_at,
    )
    db.add(session)
    db.commit()
    return {
        "pairing_code": pairing_code,
        "expires_at": expires_at.isoformat(),
        "device_name": session.device_name,
        "org_id": session.org_id,
        "event_filters": session.event_filters,
    }


@router.post("/api/v1/desktop/pair/claim", status_code=status.HTTP_201_CREATED)
def claim_desktop_pairing(
    payload: PairClaimRequest,
    request: Request,
    db: Session = Depends(get_db),
    bus: RuntimeBus = Depends(get_bus),
):
    client_ip = request.client.host if request.client else "unknown"
    allowed, _remaining = bus.rate_limiter.allow(f"pair_claim:{client_ip}", limit=10, window_seconds=60)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many pairing attempts; please wait a minute and try again",
        )
    normalized = _normalize_pairing_code(payload.pairing_code)
    if not normalized:
        raise HTTPException(status_code=400, detail="Invalid pairing code format")

    code_hash = hash_api_key(normalized)
    pairing = db.scalar(
        select(DesktopPairingSession).where(DesktopPairingSession.code_hash == code_hash)
    )
    if not pairing:
        raise HTTPException(status_code=401, detail="Invalid pairing code")

    now = datetime.now(UTC)
    if pairing.used_at is not None:
        raise HTTPException(status_code=400, detail="Pairing code has already been used")
    exp = _as_utc(pairing.expires_at)
    if exp is not None and exp <= now:
        raise HTTPException(status_code=401, detail="Pairing code has expired")

    # Conditional update prevents concurrent double-claim of the same code.
    claim_res = db.execute(
        update(DesktopPairingSession)
        .where(DesktopPairingSession.id == pairing.id, DesktopPairingSession.used_at.is_(None))
        .values(used_at=now)
    )
    if claim_res.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail="Pairing code has already been used")

    device_name = (payload.device_name or "").strip() or pairing.device_name or "Sentinel Desktop"
    platform = (payload.platform or "unknown").strip().lower()[:32] or "unknown"
    raw_token = f"cat_{secrets.token_urlsafe(32)}"
    token_expires_at = now + timedelta(days=max(1, pairing.token_expires_days or 90))

    dev = DesktopDevice(
        org_id=pairing.org_id,
        user_id=pairing.user_id,
        device_name=device_name,
        platform=platform,
        token_hash=hash_api_key(raw_token),
        event_filters=list(pairing.event_filters if pairing.event_filters is not None else DEFAULT_EVENT_FILTERS),
        token_expires_at=token_expires_at,
    )
    db.add(dev)
    db.flush()
    pairing.claimed_device_id = dev.id
    db.commit()

    settings = get_settings()
    return {
        "device_id": dev.id,
        "org_id": dev.org_id,
        "device_name": dev.device_name,
        "pairing_token": raw_token,
        "enabled": dev.enabled,
        "paused": dev.paused,
        "event_filters": dev.event_filters,
        "expires_at": token_expires_at.isoformat(),
        "api_url": settings.public_api_url,
        "dashboard_url": settings.public_web_url,
    }


@router.post("/api/v1/desktop/pair", status_code=status.HTTP_201_CREATED)
def pair_desktop_device(
    payload: PairDeviceRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = _resolve_user_org_id(db, user, payload.org_id)
    now = datetime.now(UTC)
    token_expires_at = now + timedelta(days=payload.expires_in_days)
    raw_token = f"cat_{secrets.token_urlsafe(32)}"
    dev = DesktopDevice(
        org_id=org_id,
        user_id=user.id,
        device_name=payload.device_name,
        platform=(payload.platform or "unknown").strip().lower()[:32] or "unknown",
        token_hash=hash_api_key(raw_token),
        event_filters=_clean_filters(payload.event_filters),
        token_expires_at=token_expires_at,
    )
    db.add(dev)
    db.commit()
    return {
        "device_id": dev.id,
        "org_id": dev.org_id,
        "device_name": dev.device_name,
        "platform": dev.platform,
        "pairing_token": raw_token,
        "enabled": dev.enabled,
        "paused": dev.paused,
        "event_filters": dev.event_filters,
        "expires_at": token_expires_at.isoformat(),
    }


@router.get("/api/v1/desktop/devices")
def list_desktop_devices(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    devs = list(
        db.scalars(
            select(DesktopDevice)
            .where(DesktopDevice.user_id == user.id)
            .order_by(DesktopDevice.created_at.desc())
        ).all()
    )
    return [_serialize_device(d) for d in devs]


@router.patch("/api/v1/desktop/devices/{device_id}")
async def update_desktop_device(
    device_id: str,
    payload: UpdateDeviceRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dev = db.scalar(select(DesktopDevice).where(DesktopDevice.id == device_id, DesktopDevice.user_id == user.id))
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found")
    if payload.enabled is not None:
        dev.enabled = payload.enabled
        if payload.enabled is False:
            if dev.revoked_at is None:
                dev.revoked_at = datetime.now(UTC)
        else:
            dev.revoked_at = None
    if payload.paused is not None:
        dev.paused = payload.paused
    if payload.event_filters is not None:
        dev.event_filters = _clean_filters(payload.event_filters)
    if payload.device_name is not None:
        dev.device_name = payload.device_name.strip() or dev.device_name
    db.commit()

    hub.update_device_meta(
        dev.id,
        enabled=dev.enabled,
        paused=dev.paused,
        event_filters=dev.event_filters,
    )
    await hub.broadcast(
        dev.org_id,
        {
            "type": "device_updated",
            "device_id": dev.id,
            "enabled": dev.enabled,
            "paused": dev.paused,
            "event_filters": dev.event_filters,
        },
    )
    if payload.enabled is False:
        await hub.disconnect_device(dev.id, code=4401)
    return {
        "id": dev.id,
        "device_name": dev.device_name,
        "enabled": dev.enabled,
        "paused": dev.paused,
        "event_filters": dev.event_filters,
        "online": hub.is_device_online(dev.id),
        "revoked_at": dev.revoked_at.isoformat() if dev.revoked_at else None,
    }


@router.delete("/api/v1/desktop/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_desktop_device(
    device_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dev = db.scalar(select(DesktopDevice).where(DesktopDevice.id == device_id, DesktopDevice.user_id == user.id))
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found")
    await hub.disconnect_device(dev.id, code=4401)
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
    dev = _authenticate_device_token(db, x_sentinel_device_token, authorization)
    now = datetime.now(UTC)
    dev.last_seen_at = now
    overall_health, open_incident_count, project_count = _compute_org_health(db, dev.org_id)
    unack_count = (
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.org_id == dev.org_id,
                Notification.acknowledged_at.is_(None),
            )
        )
        or 0
    )
    db.commit()
    return {
        "device_id": dev.id,
        "device_name": dev.device_name,
        "paused": dev.paused,
        "event_filters": dev.event_filters,
        "cat_state": overall_health,
        "open_incidents": open_incident_count,
        "projects": project_count,
        "unacknowledged_count": int(unack_count),
        "dashboard_url": get_settings().public_web_url,
        "expires_at": dev.token_expires_at.isoformat() if dev.token_expires_at else None,
        "updated_at": now.isoformat(),
    }


@router.patch("/api/v1/desktop/me")
async def update_self_device(
    payload: UpdateSelfDeviceRequest,
    x_sentinel_device_token: str | None = Header(default=None, alias="X-Sentinel-Device-Token"),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    dev = _authenticate_device_token(db, x_sentinel_device_token, authorization)
    if payload.paused is not None:
        dev.paused = payload.paused
    if payload.event_filters is not None:
        dev.event_filters = _clean_filters(payload.event_filters)
    dev.last_seen_at = datetime.now(UTC)
    db.commit()

    hub.update_device_meta(
        dev.id,
        enabled=dev.enabled,
        paused=dev.paused,
        event_filters=dev.event_filters,
    )
    await hub.broadcast(
        dev.org_id,
        {
            "type": "device_updated",
            "device_id": dev.id,
            "enabled": dev.enabled,
            "paused": dev.paused,
            "event_filters": dev.event_filters,
        },
    )
    return {
        "device_id": dev.id,
        "enabled": dev.enabled,
        "paused": dev.paused,
        "event_filters": dev.event_filters,
    }


@router.get("/api/v1/desktop/notifications")
def list_desktop_notifications(
    limit: int = Query(default=30, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    severity: str | None = Query(default=None),
    acknowledged: bool | None = Query(default=None),
    x_sentinel_device_token: str | None = Header(default=None, alias="X-Sentinel-Device-Token"),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    dev = _authenticate_device_token(db, x_sentinel_device_token, authorization)
    filters = [Notification.org_id == dev.org_id]
    if severity:
        filters.append(Notification.severity == severity.strip().lower())
    if acknowledged is True:
        filters.append(Notification.acknowledged_at.is_not(None))
    elif acknowledged is False:
        filters.append(Notification.acknowledged_at.is_(None))

    total = db.scalar(select(func.count(Notification.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(Notification)
            .where(*filters)
            .order_by(Notification.created_at.desc())
            .offset(offset)
            .limit(limit)
        ).all()
    )
    return {
        "items": [_serialize_notification(n) for n in rows],
        "total": int(total),
        "has_more": (offset + len(rows)) < int(total),
    }


@router.post("/api/v1/desktop/notifications/{notification_id}/acknowledge")
async def acknowledge_notification_desktop(
    notification_id: str,
    x_sentinel_device_token: str | None = Header(default=None, alias="X-Sentinel-Device-Token"),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    dev = _authenticate_device_token(db, x_sentinel_device_token, authorization)
    note = db.scalar(
        select(Notification).where(Notification.id == notification_id, Notification.org_id == dev.org_id)
    )
    if not note:
        raise HTTPException(status_code=404, detail="Notification not found")

    if note.acknowledged_at is not None:
        return {
            "id": note.id,
            "acknowledged_at": note.acknowledged_at.isoformat(),
            "acknowledged_by_type": note.acknowledged_by_type or "desktop",
            "already_acknowledged": True,
        }

    now = datetime.now(UTC)
    note.acknowledged_at = now
    note.acknowledged_by_type = "desktop"
    if note.read_at is None:
        note.read_at = now
    dev.last_seen_at = now
    db.commit()

    ack_iso = note.acknowledged_at.isoformat()
    await hub.broadcast(
        dev.org_id,
        {
            "type": "notification_ack",
            "id": note.id,
            "acknowledged_at": ack_iso,
            "acknowledged_by_type": "desktop",
        },
    )
    return {
        "id": note.id,
        "acknowledged_at": ack_iso,
        "acknowledged_by_type": "desktop",
        "already_acknowledged": False,
    }


def _dashboard_links(base_url: str, projects: list[Project]) -> list[dict[str, str]]:
    base = base_url.rstrip("/")
    links: list[dict[str, str]] = [{"label": "Dashboard", "url": base}]
    if projects:
        first = projects[0]
        links.append({"label": f"{first.name} Overview", "url": f"{base}/projects/{first.id}"})
        links.append({"label": "Incidents", "url": f"{base}/projects/{first.id}/incidents"})
        links.append({"label": "Model Advisor", "url": f"{base}/projects/{first.id}/advisor"})
    return links


def _build_grounded_summary(db: Session, org_id: str) -> dict[str, Any]:
    now = datetime.now(UTC)
    health, open_count, project_count = _compute_org_health(db, org_id)
    projects = list(
        db.scalars(select(Project).where(Project.org_id == org_id).order_by(Project.created_at.asc())).all()
    )
    open_incs = list(
        db.scalars(
            select(Incident)
            .where(
                Incident.org_id == org_id,
                Incident.status.in_(("open", "investigating", "awaiting_approval")),
            )
            .order_by(Incident.started_at.desc())
            .limit(3)
        ).all()
    )
    unack_count = (
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.org_id == org_id,
                Notification.acknowledged_at.is_(None),
            )
        )
        or 0
    )
    latest_inv = db.scalar(
        select(InvestigationRun)
        .where(InvestigationRun.org_id == org_id)
        .order_by(InvestigationRun.started_at.desc())
        .limit(1)
    )
    latest_ver = db.scalar(
        select(VerificationRecord)
        .where(VerificationRecord.org_id == org_id)
        .order_by(VerificationRecord.verified_at.desc())
        .limit(1)
    )
    latest_rec = db.scalar(
        select(ModelRecommendation)
        .where(ModelRecommendation.org_id == org_id)
        .order_by(ModelRecommendation.created_at.desc())
        .limit(1)
    )

    parts = [
        f"Status is {health.upper()} across {project_count} project(s) with "
        f"{open_count} open incident(s) and {int(unack_count)} unacknowledged notification(s)."
    ]
    source = "sentinel_live_state"

    if open_incs:
        inc_summary = "; ".join(f"[{i.severity.upper()}] {i.title} ({i.status})" for i in open_incs)
        parts.append(f"Open incidents: {inc_summary}.")
    if latest_inv:
        source = "existing_investigation"
        hyp_count = len(latest_inv.hypotheses or [])
        parts.append(
            f"Latest investigation status: {latest_inv.status} ({hyp_count} hypothesis/hypotheses recorded)."
        )
    if latest_ver:
        source = "existing_investigation"
        parts.append(f"Latest verification verdict: {latest_ver.verdict} — {latest_ver.summary[:160]}.")
    if latest_rec:
        source = "existing_investigation"
        parts.append(
            f"Latest model recommendation ({latest_rec.tier}): "
            f"{latest_rec.provider}/{latest_rec.model_id} [{latest_rec.status}]."
        )

    return {
        "answer": " ".join(parts),
        "source": source,
        "health_status": health,
        "open_incidents": open_count,
        "projects": project_count,
        "links": _dashboard_links(get_settings().public_web_url, projects),
        "generated_at": now.isoformat(),
    }


@router.get("/api/v1/desktop/summary")
def get_desktop_summary(
    x_sentinel_device_token: str | None = Header(default=None, alias="X-Sentinel-Device-Token"),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    dev = _authenticate_device_token(db, x_sentinel_device_token, authorization)
    dev.last_seen_at = datetime.now(UTC)
    db.commit()
    return _build_grounded_summary(db, dev.org_id)


@router.post("/api/v1/desktop/ask")
def ask_desktop_assistant(
    payload: DesktopAskRequest,
    x_sentinel_device_token: str | None = Header(default=None, alias="X-Sentinel-Device-Token"),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    dev = _authenticate_device_token(db, x_sentinel_device_token, authorization)
    now = datetime.now(UTC)
    dev.last_seen_at = now
    db.commit()

    q = payload.question.strip().lower()
    health, open_count, project_count = _compute_org_health(db, dev.org_id)
    projects = list(
        db.scalars(select(Project).where(Project.org_id == dev.org_id).order_by(Project.created_at.asc())).all()
    )
    links = _dashboard_links(get_settings().public_web_url, projects)

    if any(k in q for k in ("incident", "alert", "error", "spike", "why", "root cause", "investigat", "crash")):
        latest_inv = db.scalar(
            select(InvestigationRun)
            .where(InvestigationRun.org_id == dev.org_id)
            .order_by(InvestigationRun.started_at.desc())
            .limit(1)
        )
        open_incs = list(
            db.scalars(
                select(Incident)
                .where(
                    Incident.org_id == dev.org_id,
                    Incident.status.in_(("open", "investigating", "awaiting_approval")),
                )
                .order_by(Incident.started_at.desc())
                .limit(3)
            ).all()
        )
        if latest_inv:
            hyps = latest_inv.hypotheses or []
            top_hyp = ""
            if hyps and isinstance(hyps[0], dict):
                top_hyp = str(hyps[0].get("summary") or hyps[0].get("title") or hyps[0].get("hypothesis") or "")
            action_type = ""
            if isinstance(latest_inv.proposed_action, dict):
                action_type = str(latest_inv.proposed_action.get("action_type") or "")
            lines = [
                f"Found existing investigation ({latest_inv.status}) with {open_count} open incident(s)."
            ]
            if top_hyp:
                lines.append(f"Top recorded hypothesis: {top_hyp[:220]}.")
            if action_type:
                lines.append(f"Proposed action recorded: {action_type}.")
            return {
                "answer": " ".join(lines),
                "source": "existing_investigation",
                "health_status": health,
                "open_incidents": open_count,
                "projects": project_count,
                "links": links,
                "generated_at": now.isoformat(),
            }
        if open_incs:
            titles = "; ".join(f"[{i.severity.upper()}] {i.title} ({i.status})" for i in open_incs)
            answer = (
                f"There are {open_count} open incident(s) and no recorded investigation runs yet: {titles}."
            )
        else:
            answer = f"No open incidents or investigation runs are recorded across {project_count} project(s)."
        return {
            "answer": answer,
            "source": "sentinel_live_state",
            "health_status": health,
            "open_incidents": open_count,
            "projects": project_count,
            "links": links,
            "generated_at": now.isoformat(),
        }

    if any(k in q for k in ("verify", "verification", "fix", "rollback", "approval", "approved", "outcome")):
        latest_ver = db.scalar(
            select(VerificationRecord)
            .where(VerificationRecord.org_id == dev.org_id)
            .order_by(VerificationRecord.verified_at.desc())
            .limit(1)
        )
        if latest_ver:
            return {
                "answer": f"Latest verification verdict is '{latest_ver.verdict}': {latest_ver.summary[:240]}",
                "source": "existing_investigation",
                "health_status": health,
                "open_incidents": open_count,
                "projects": project_count,
                "links": links,
                "generated_at": now.isoformat(),
            }
        return {
            "answer": f"No verification records exist yet. Current status is {health.upper()} with {open_count} open incident(s).",
            "source": "sentinel_live_state",
            "health_status": health,
            "open_incidents": open_count,
            "projects": project_count,
            "links": links,
            "generated_at": now.isoformat(),
        }

    if any(k in q for k in ("model", "cost", "recommend", "cheaper", "price", "budget", "latency", "swap")):
        recs = list(
            db.scalars(
                select(ModelRecommendation)
                .where(ModelRecommendation.org_id == dev.org_id)
                .order_by(ModelRecommendation.created_at.desc())
                .limit(3)
            ).all()
        )
        if recs:
            rec_text = "; ".join(
                f"{r.tier}: {r.provider}/{r.model_id} [{r.status}]" for r in recs
            )
            return {
                "answer": f"Recorded model recommendations: {rec_text}. Open Model Advisor for full evidence.",
                "source": "existing_investigation",
                "health_status": health,
                "open_incidents": open_count,
                "projects": project_count,
                "links": links,
                "generated_at": now.isoformat(),
            }
        return {
            "answer": (
                "No model recommendations have been recorded yet. "
                "Open Model Advisor in the Sentinel dashboard to run a workload evaluation."
            ),
            "source": "dashboard_redirect",
            "health_status": health,
            "open_incidents": open_count,
            "projects": project_count,
            "links": links,
            "generated_at": now.isoformat(),
        }

    if any(k in q for k in ("status", "health", "summary", "overview", "how", "what is happening")):
        return _build_grounded_summary(db, dev.org_id)

    return {
        "answer": (
            f"Live status is {health.upper()} across {project_count} project(s) with {open_count} open incident(s). "
            "No generative AI response is synthesized here—ask about incidents, investigations, verification verdicts, "
            "or model recommendations, or open the Sentinel dashboard for deep analysis."
        ),
        "source": "dashboard_redirect",
        "health_status": health,
        "open_incidents": open_count,
        "projects": project_count,
        "links": links,
        "generated_at": now.isoformat(),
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
        if dev and _device_status_reason(dev) is None:
            org_id = dev.org_id
            device_meta = {
                "device_id": dev.id,
                "enabled": dev.enabled,
                "paused": dev.paused,
                "event_filters": list(dev.event_filters or []),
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
