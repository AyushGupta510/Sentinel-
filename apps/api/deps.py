from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.analytics import AnalyticsStore, get_analytics_store
from packages.core.config import get_settings
from packages.core.db import get_db
from packages.core.models import APIKey, Membership, Project, User
from packages.core.queue import RuntimeBus, get_runtime_bus
from packages.core.security import decode_token, hash_api_key
from services.approvals.policy import can_role_decide


def get_store() -> AnalyticsStore:
    return get_analytics_store()


def get_bus() -> RuntimeBus:
    return get_runtime_bus()


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_token(token, expected_type="access")
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from exc

    user = db.get(User, payload.get("sub"))
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    return user


def require_org_membership(db: Session, user: User, org_id: str, min_role: str = "viewer") -> Membership:
    mem = db.scalar(
        select(Membership).where(Membership.user_id == user.id, Membership.org_id == org_id)
    )
    if not mem:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant access denied")
    if not can_role_decide(mem.role, min_role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires role '{min_role}' or higher (current: '{mem.role}')",
        )
    return mem


def require_project_access(
    project_id: str,
    user: User,
    db: Session,
    min_role: str = "viewer",
) -> tuple[Project, Membership]:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    mem = require_org_membership(db, user, project.org_id, min_role=min_role)
    return project, mem


def authenticate_ingest_key(
    request: Request,
    x_sentinel_api_key: Annotated[str | None, Header(alias="X-Sentinel-API-Key")] = None,
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_db),
    bus: RuntimeBus = Depends(get_bus),
) -> tuple[Project, APIKey]:
    raw_key = x_sentinel_api_key
    if not raw_key and authorization and authorization.lower().startswith("bearer "):
        raw_key = authorization.split(" ", 1)[1].strip()
    if not raw_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing X-Sentinel-API-Key header")

    key_hash = hash_api_key(raw_key)
    cached = bus.cache.get(f"apikey:{key_hash}")
    api_key = db.scalar(select(APIKey).where(APIKey.key_hash == key_hash))
    if not api_key or api_key.revoked_at is not None:
        bus.cache.delete(f"apikey:{key_hash}")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked API key")

    if "ingest" not in (api_key.scopes or []):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="API key lacks ingest scope")

    settings = get_settings()
    allowed, _remaining = bus.rate_limiter.allow(
        f"ingest:{api_key.org_id}",
        limit=settings.rate_limit_ingest_per_min,
        window_seconds=60,
    )
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Ingestion rate limit exceeded")

    project = db.get(Project, api_key.project_id)
    if not project or project.org_id != api_key.org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    if cached is None:
        bus.cache.set(f"apikey:{key_hash}", {"project_id": project.id, "org_id": project.org_id}, ttl_seconds=60)

    api_key.last_used_at = datetime.now(UTC)
    db.commit()
    return project, api_key
