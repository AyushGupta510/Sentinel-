from __future__ import annotations

import re
from datetime import UTC, datetime

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.deps import get_bus, get_current_user, require_org_membership
from packages.core.db import get_db
from packages.core.models import Membership, Organization, RefreshToken, User
from packages.core.queue import RuntimeBus
from packages.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_api_key,
    hash_password,
    needs_password_rehash,
    verify_password,
)

router = APIRouter(prefix="/api/v1", tags=["auth"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (name or "org").lower()).strip("-") or "org"
    return base[:64]


class RegisterRequest(BaseModel):
    email: str = Field(min_length=4, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = ""
    org_name: str = "My Workspace"


class LoginRequest(BaseModel):
    email: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class CreateOrgRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)


class AddMemberRequest(BaseModel):
    email: str
    role: str = Field(default="developer", pattern="^(owner|admin|developer|viewer)$")


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    bus: RuntimeBus = Depends(get_bus),
):
    client_ip = request.client.host if request.client else "unknown"
    allowed, _rem = bus.rate_limiter.allow(f"auth_register:{client_ip}", limit=10, window_seconds=60)
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many signup attempts; please wait a minute.")
    email = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(
        email=email,
        full_name=payload.full_name.strip() or email.split("@")[0],
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()

    base_slug = _slugify(payload.org_name)
    slug = base_slug
    idx = 1
    while db.scalar(select(Organization).where(Organization.slug == slug)):
        idx += 1
        slug = f"{base_slug}-{idx}"

    org = Organization(name=payload.org_name.strip() or "My Workspace", slug=slug)
    db.add(org)
    db.flush()

    db.add(Membership(user_id=user.id, org_id=org.id, role="owner"))
    access_token = create_access_token(user.id, user.email)
    refresh_token, exp = create_refresh_token(user.id, user.email)
    db.add(RefreshToken(user_id=user.id, token_hash=hash_api_key(refresh_token), expires_at=exp))
    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name},
        "organization": {"id": org.id, "name": org.name, "slug": org.slug, "role": "owner"},
    }


@router.post("/auth/login")
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    bus: RuntimeBus = Depends(get_bus),
):
    client_ip = request.client.host if request.client else "unknown"
    allowed, _rem = bus.rate_limiter.allow(f"auth_login:{client_ip}", limit=20, window_seconds=60)
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many login attempts; please wait a minute.")
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if needs_password_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    access_token = create_access_token(user.id, user.email)
    refresh_token, exp = create_refresh_token(user.id, user.email)
    db.add(RefreshToken(user_id=user.id, token_hash=hash_api_key(refresh_token), expires_at=exp))
    db.commit()

    memberships = list(db.scalars(select(Membership).where(Membership.user_id == user.id)).all())
    orgs = []
    for m in memberships:
        o = db.get(Organization, m.org_id)
        if o:
            orgs.append({"id": o.id, "name": o.name, "slug": o.slug, "role": m.role})

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name},
        "organizations": orgs,
    }


@router.post("/auth/refresh")
def refresh(
    payload: RefreshRequest,
    request: Request,
    db: Session = Depends(get_db),
    bus: RuntimeBus = Depends(get_bus),
):
    client_ip = request.client.host if request.client else "unknown"
    allowed, _rem = bus.rate_limiter.allow(f"auth_refresh:{client_ip}", limit=30, window_seconds=60)
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many token refresh attempts.")
    try:
        decoded = decode_token(payload.refresh_token, expected_type="refresh")
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token") from exc

    tok_hash = hash_api_key(payload.refresh_token)
    rec = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == tok_hash))
    if not rec or rec.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revoked")

    user = db.get(User, decoded["sub"])
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive")

    rec.revoked_at = datetime.now(UTC)
    new_access = create_access_token(user.id, user.email)
    new_refresh, exp = create_refresh_token(user.id, user.email)
    db.add(RefreshToken(user_id=user.id, token_hash=hash_api_key(new_refresh), expires_at=exp))
    db.commit()
    return {"access_token": new_access, "refresh_token": new_refresh, "token_type": "bearer"}


@router.post("/auth/logout")
def logout(payload: RefreshRequest, db: Session = Depends(get_db)):
    tok_hash = hash_api_key(payload.refresh_token)
    rec = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == tok_hash))
    if rec and rec.revoked_at is None:
        rec.revoked_at = datetime.now(UTC)
        db.commit()
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    memberships = list(db.scalars(select(Membership).where(Membership.user_id == user.id)).all())
    orgs = []
    for m in memberships:
        o = db.get(Organization, m.org_id)
        if o:
            orgs.append({"id": o.id, "name": o.name, "slug": o.slug, "role": m.role})
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "organizations": orgs,
    }


@router.get("/orgs")
def list_orgs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    memberships = list(db.scalars(select(Membership).where(Membership.user_id == user.id)).all())
    out = []
    for m in memberships:
        o = db.get(Organization, m.org_id)
        if o:
            out.append({"id": o.id, "name": o.name, "slug": o.slug, "role": m.role})
    return out


@router.post("/orgs", status_code=status.HTTP_201_CREATED)
def create_org(payload: CreateOrgRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    base_slug = _slugify(payload.name)
    slug = base_slug
    idx = 1
    while db.scalar(select(Organization).where(Organization.slug == slug)):
        idx += 1
        slug = f"{base_slug}-{idx}"
    org = Organization(name=payload.name.strip(), slug=slug)
    db.add(org)
    db.flush()
    db.add(Membership(user_id=user.id, org_id=org.id, role="owner"))
    db.commit()
    return {"id": org.id, "name": org.name, "slug": org.slug, "role": "owner"}


@router.post("/orgs/{org_id}/members", status_code=status.HTTP_201_CREATED)
def add_member(
    org_id: str,
    payload: AddMemberRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_org_membership(db, user, org_id, min_role="admin")
    target = db.scalar(select(User).where(User.email == payload.email.strip().lower()))
    if not target:
        raise HTTPException(status_code=404, detail="User with that email not found")
    existing = db.scalar(select(Membership).where(Membership.user_id == target.id, Membership.org_id == org_id))
    if existing:
        existing.role = payload.role
        db.commit()
        return {"user_id": target.id, "email": target.email, "role": existing.role}
    mem = Membership(user_id=target.id, org_id=org_id, role=payload.role)
    db.add(mem)
    db.commit()
    return {"user_id": target.id, "email": target.email, "role": mem.role}
