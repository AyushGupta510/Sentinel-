from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.deps import get_bus, get_current_user, get_store, require_project_access
from integrations.github.analyzer import fetch_and_analyze_github_repo
from integrations.langfuse.adapter import fetch_langfuse_traces
from integrations.vercel.client import list_vercel_deployments
from packages.core.analytics import AnalyticsStore
from packages.core.config import get_settings
from packages.core.db import get_db
from packages.core.models import (
    APIKey,
    AuditLog,
    Deployment,
    Environment,
    IntegrationConnection,
    Membership,
    ProductMetricEvent,
    Project,
    RepoAnalysis,
    User,
)
from packages.core.queue import RuntimeBus
from packages.core.security import decrypt_secret, encrypt_secret, generate_api_key
from services.approvals.policy import can_role_decide, record_audit
from services.ingestion.pipeline import ingest_events
from services.onboarding.service import build_onboarding_snippets
from services.reliability.engine import ensure_default_alert_rules

router = APIRouter(prefix="/api/v1", tags=["projects"])


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (name or "project").lower()).strip("-")[:80] or "project"


def _project_dict(p: Project) -> dict[str, Any]:
    return {
        "id": p.id,
        "org_id": p.org_id,
        "name": p.name,
        "slug": p.slug,
        "description": p.description,
        "repo_url": p.repo_url,
        "primary_framework": p.primary_framework,
        "retention_days": p.retention_days,
        "capture_prompts": p.capture_prompts,
        "redact_pii": p.redact_pii,
        "active_model_config": p.active_model_config,
        "staging_model_config": p.staging_model_config,
        "first_telemetry_at": p.first_telemetry_at.isoformat() if p.first_telemetry_at else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


class CreateProjectRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    description: str = ""
    repo_url: str = ""
    org_id: str | None = None
    retention_days: int = Field(default=30, ge=1, le=365)


class UpdateProjectRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    repo_url: str | None = None
    retention_days: int | None = Field(default=None, ge=1, le=365)
    capture_prompts: bool | None = None
    redact_pii: bool | None = None
    privacy_config: dict[str, Any] | None = None


class CreateAPIKeyRequest(BaseModel):
    name: str = "default-sdk-key"
    scopes: list[str] = Field(default_factory=lambda: ["ingest"])


class AnalyzeRepoRequest(BaseModel):
    repo_url: str | None = None


class IntegrationConnectRequest(BaseModel):
    config: dict[str, Any] = Field(default_factory=dict)
    credentials: dict[str, Any] = Field(default_factory=dict)
    permissions: list[str] = Field(default_factory=list)
    webhook_secret: str = ""


class CreateDeploymentRequest(BaseModel):
    environment: str = "production"
    version: str = ""
    commit_sha: str = ""
    git_ref: str = "main"
    source: str = "manual"
    status: str = "succeeded"
    url: str = ""
    extra_metadata: dict[str, Any] = Field(default_factory=dict)


@router.get("/projects")
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org_ids = list(db.scalars(select(Membership.org_id).where(Membership.user_id == user.id)).all())
    if not org_ids:
        return []
    projects = list(db.scalars(select(Project).where(Project.org_id.in_(org_ids)).order_by(Project.created_at.desc())).all())
    return [_project_dict(p) for p in projects]


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    payload: CreateProjectRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = payload.org_id
    if not org_id:
        mem = db.scalar(select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at.asc()))
        if not mem:
            raise HTTPException(status_code=400, detail="User belongs to no organization")
        if not can_role_decide(mem.role, "developer"):
            raise HTTPException(status_code=403, detail="Requires role 'developer' or higher to create projects")
        org_id = mem.org_id
    else:
        mem = db.scalar(select(Membership).where(Membership.user_id == user.id, Membership.org_id == org_id))
        if not mem:
            raise HTTPException(status_code=403, detail="Tenant access denied")
        if not can_role_decide(mem.role, "developer"):
            raise HTTPException(status_code=403, detail="Requires role 'developer' or higher to create projects")

    base_slug = _slug(payload.name)
    slug = base_slug
    idx = 1
    while db.scalar(select(Project).where(Project.org_id == org_id, Project.slug == slug)):
        idx += 1
        slug = f"{base_slug}-{idx}"

    project = Project(
        org_id=org_id,
        name=payload.name.strip(),
        slug=slug,
        description=payload.description,
        repo_url=payload.repo_url,
        retention_days=payload.retention_days,
    )
    db.add(project)
    db.flush()
    for env_name, is_def in (("production", True), ("staging", False), ("development", False)):
        db.add(Environment(project_id=project.id, name=env_name, is_default=is_def))
    db.commit()
    ensure_default_alert_rules(db, org_id, project.id)
    record_audit(
        db,
        org_id=org_id,
        project_id=project.id,
        actor_type="user",
        actor_id=user.id,
        action="project.created",
        resource_type="project",
        resource_id=project.id,
        ip_address=request.client.host if request.client else "",
    )
    return _project_dict(project)


@router.get("/projects/{project_id}")
def get_project(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    envs = list(db.scalars(select(Environment).where(Environment.project_id == project.id)).all())
    out = _project_dict(project)
    out["environments"] = [{"id": e.id, "name": e.name, "is_default": e.is_default} for e in envs]
    return out


@router.patch("/projects/{project_id}")
def update_project(
    project_id: str,
    payload: UpdateProjectRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="admin")
    for field in ("name", "description", "repo_url", "retention_days", "capture_prompts", "redact_pii", "privacy_config"):
        val = getattr(payload, field)
        if val is not None:
            setattr(project, field, val)
    db.commit()
    record_audit(
        db,
        org_id=project.org_id,
        project_id=project.id,
        actor_type="user",
        actor_id=user.id,
        action="project.updated",
        resource_type="project",
        resource_id=project.id,
        details=payload.model_dump(exclude_none=True),
    )
    return _project_dict(project)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db, min_role="owner")
    db.delete(project)
    db.commit()


@router.get("/projects/{project_id}/api-keys")
def list_api_keys(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    keys = list(
        db.scalars(
            select(APIKey).where(APIKey.project_id == project.id, APIKey.org_id == project.org_id).order_by(APIKey.created_at.desc())
        ).all()
    )
    return [
        {
            "id": k.id,
            "name": k.name,
            "key_prefix": k.key_prefix,
            "scopes": k.scopes,
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
            "revoked_at": k.revoked_at.isoformat() if k.revoked_at else None,
            "created_at": k.created_at.isoformat() if k.created_at else None,
        }
        for k in keys
    ]


@router.post("/projects/{project_id}/api-keys", status_code=status.HTTP_201_CREATED)
def create_api_key(
    project_id: str,
    payload: CreateAPIKeyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    raw_key, prefix, key_hash = generate_api_key()
    rec = APIKey(
        org_id=project.org_id,
        project_id=project.id,
        name=payload.name,
        key_prefix=prefix,
        key_hash=key_hash,
        encrypted_key="",
        scopes=payload.scopes,
    )
    db.add(rec)
    db.commit()
    record_audit(
        db,
        org_id=project.org_id,
        project_id=project.id,
        actor_type="user",
        actor_id=user.id,
        action="api_key.created",
        resource_type="api_key",
        resource_id=rec.id,
        details={"prefix": prefix, "scopes": payload.scopes},
    )
    return {"id": rec.id, "name": rec.name, "key_prefix": prefix, "api_key": raw_key, "scopes": rec.scopes}


@router.post("/projects/{project_id}/api-keys/{key_id}/rotate")
def rotate_api_key(
    project_id: str,
    key_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    bus: RuntimeBus = Depends(get_bus),
):
    project, _ = require_project_access(project_id, user, db, min_role="admin")
    old = db.scalar(select(APIKey).where(APIKey.id == key_id, APIKey.project_id == project.id))
    if not old:
        raise HTTPException(status_code=404, detail="API key not found")
    old.revoked_at = datetime.now(UTC)
    bus.cache.delete(f"apikey:{old.key_hash}")
    raw_key, prefix, key_hash = generate_api_key()
    new_rec = APIKey(
        org_id=project.org_id,
        project_id=project.id,
        name=old.name,
        key_prefix=prefix,
        key_hash=key_hash,
        encrypted_key="",
        scopes=old.scopes,
    )
    db.add(new_rec)
    db.commit()
    record_audit(
        db,
        org_id=project.org_id,
        project_id=project.id,
        actor_type="user",
        actor_id=user.id,
        action="api_key.rotated",
        resource_type="api_key",
        resource_id=new_rec.id,
        details={"revoked_key_id": old.id, "new_prefix": prefix},
    )
    return {"id": new_rec.id, "key_prefix": prefix, "api_key": raw_key, "revoked_id": old.id}


@router.delete("/projects/{project_id}/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    project_id: str,
    key_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    bus: RuntimeBus = Depends(get_bus),
):
    project, _ = require_project_access(project_id, user, db, min_role="admin")
    rec = db.scalar(select(APIKey).where(APIKey.id == key_id, APIKey.project_id == project.id))
    if not rec:
        raise HTTPException(status_code=404, detail="API key not found")
    rec.revoked_at = datetime.now(UTC)
    bus.cache.delete(f"apikey:{rec.key_hash}")
    db.commit()
    record_audit(
        db,
        org_id=project.org_id,
        project_id=project.id,
        actor_type="user",
        actor_id=user.id,
        action="api_key.revoked",
        resource_type="api_key",
        resource_id=rec.id,
    )


@router.get("/projects/{project_id}/onboarding")
def get_onboarding(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    analysis = db.scalar(
        select(RepoAnalysis)
        .where(RepoAnalysis.project_id == project.id)
        .order_by(RepoAnalysis.created_at.desc())
        .limit(1)
    )
    return {
        "project": _project_dict(project),
        "has_telemetry": project.first_telemetry_at is not None,
        "snippets": build_onboarding_snippets(project.id),
        "latest_analysis": (
            {
                "id": analysis.id,
                "repo_url": analysis.repo_url,
                "language": analysis.language,
                "framework": analysis.framework,
                "ai_libraries": analysis.ai_libraries,
                "model_identifiers": analysis.model_identifiers,
                "deployment_target": analysis.deployment_target,
                "observability_libs": analysis.observability_libs,
                "setup_status": analysis.setup_status,
                "summary": analysis.summary,
                "created_at": analysis.created_at.isoformat(),
            }
            if analysis
            else None
        ),
    }


@router.post("/projects/{project_id}/github/analyze")
async def analyze_github_repo(
    project_id: str,
    payload: AnalyzeRepoRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    repo_url = payload.repo_url or project.repo_url
    if not repo_url:
        raise HTTPException(status_code=400, detail="repo_url is required")
    gh_token = get_settings().github_api_token
    gh_conn = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.project_id == project.id,
            IntegrationConnection.org_id == project.org_id,
            IntegrationConnection.provider == "github",
        )
    )
    if gh_conn and gh_conn.encrypted_credentials:
        try:
            creds = json.loads(decrypt_secret(gh_conn.encrypted_credentials))
            per_project_token = str(
                creds.get("token") or creds.get("access_token") or creds.get("api_token") or ""
            ).strip()
            if per_project_token:
                gh_token = per_project_token
        except (ValueError, json.JSONDecodeError):
            pass
    res = await fetch_and_analyze_github_repo(repo_url, token=gh_token)
    analysis = RepoAnalysis(
        org_id=project.org_id,
        project_id=project.id,
        repo_url=res["repo_url"],
        language=res["language"],
        framework=res["framework"],
        ai_libraries=res["ai_libraries"],
        model_identifiers=res["model_identifiers"],
        deployment_target=res["deployment_target"],
        observability_libs=res["observability_libs"],
        setup_status=res["setup_status"],
        summary=res["summary"],
    )
    db.add(analysis)
    if res["framework"] != "unknown":
        project.primary_framework = res["framework"]
    if not project.repo_url:
        project.repo_url = repo_url
    db.commit()
    record_audit(
        db,
        org_id=project.org_id,
        project_id=project.id,
        actor_type="user",
        actor_id=user.id,
        action="github.repo_analyzed",
        resource_type="repo_analysis",
        resource_id=analysis.id,
        details={"repo_url": repo_url, "framework": res["framework"]},
    )
    return {**res, "id": analysis.id, "created_at": analysis.created_at.isoformat()}


@router.get("/projects/{project_id}/integrations")
def list_integrations(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    rows = list(db.scalars(select(IntegrationConnection).where(IntegrationConnection.project_id == project.id)).all())
    return [
        {
            "id": r.id,
            "provider": r.provider,
            "status": r.status,
            "permissions": r.permissions,
            "config": r.config,
            "last_synced_at": r.last_synced_at.isoformat() if r.last_synced_at else None,
        }
        for r in rows
    ]


@router.post("/projects/{project_id}/integrations/{provider}")
def upsert_integration(
    project_id: str,
    provider: str,
    payload: IntegrationConnectRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if provider not in ("github", "vercel", "sentry", "langfuse", "webhook"):
        raise HTTPException(status_code=400, detail="Unsupported integration provider")
    project, _ = require_project_access(project_id, user, db, min_role="admin")
    conn = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.project_id == project.id,
            IntegrationConnection.provider == provider,
        )
    )
    enc_creds = encrypt_secret(json.dumps(payload.credentials)) if payload.credentials else ""
    enc_secret = encrypt_secret(payload.webhook_secret) if payload.webhook_secret else ""
    if conn:
        conn.config = payload.config
        conn.permissions = payload.permissions or conn.permissions
        if enc_creds:
            conn.encrypted_credentials = enc_creds
        if enc_secret:
            conn.webhook_secret_encrypted = enc_secret
        conn.status = "connected"
    else:
        conn = IntegrationConnection(
            org_id=project.org_id,
            project_id=project.id,
            provider=provider,
            status="connected",
            permissions=payload.permissions or ["read_only"],
            config=payload.config,
            encrypted_credentials=enc_creds,
            webhook_secret_encrypted=enc_secret,
        )
        db.add(conn)
    db.commit()
    record_audit(
        db,
        org_id=project.org_id,
        project_id=project.id,
        actor_type="user",
        actor_id=user.id,
        action=f"integration.{provider}.connected",
        resource_type="integration",
        resource_id=conn.id,
        details={"permissions": conn.permissions},
    )
    return {"id": conn.id, "provider": conn.provider, "status": conn.status, "permissions": conn.permissions, "config": conn.config}


def _load_integration_creds(db: Session, project: Project, provider: str) -> tuple[IntegrationConnection | None, dict[str, Any]]:
    conn = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.project_id == project.id,
            IntegrationConnection.org_id == project.org_id,
            IntegrationConnection.provider == provider,
        )
    )
    if not conn or not conn.encrypted_credentials:
        return conn, {}
    try:
        parsed = json.loads(decrypt_secret(conn.encrypted_credentials))
        return conn, parsed if isinstance(parsed, dict) else {}
    except (ValueError, json.JSONDecodeError):
        return conn, {}


@router.post("/projects/{project_id}/integrations/vercel/sync")
async def sync_vercel_deployments(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    conn, creds = _load_integration_creds(db, project, "vercel")
    api_token = str(creds.get("token") or creds.get("api_token") or get_settings().vercel_api_token).strip()
    if not api_token:
        raise HTTPException(status_code=400, detail="Vercel API token not configured for this project.")
    vercel_project_id = str((conn.config if conn else {}).get("vercel_project_id") or "") or None
    deps = await list_vercel_deployments(api_token, vercel_project_id=vercel_project_id, limit=20)
    imported = 0
    for d in deps:
        exists = db.scalar(
            select(Deployment.id).where(
                Deployment.project_id == project.id,
                Deployment.source == "vercel",
                Deployment.version == d["version"],
            )
        )
        if exists:
            continue
        db.add(Deployment(org_id=project.org_id, project_id=project.id, **d))
        imported += 1
    if conn:
        conn.last_synced_at = datetime.now(UTC)
    db.commit()
    return {"fetched": len(deps), "imported": imported}


@router.post("/projects/{project_id}/integrations/langfuse/sync")
async def sync_langfuse_traces(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
    bus: RuntimeBus = Depends(get_bus),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    settings = get_settings()
    conn, creds = _load_integration_creds(db, project, "langfuse")
    host = str((conn.config if conn else {}).get("host") or creds.get("host") or settings.langfuse_host)
    pub = str(creds.get("public_key") or settings.langfuse_public_key).strip()
    sec = str(creds.get("secret_key") or creds.get("token") or settings.langfuse_secret_key).strip()
    if not pub or not sec:
        raise HTTPException(status_code=400, detail="Langfuse public_key and secret_key are required.")
    traces = await fetch_langfuse_traces(host, pub, sec, limit=25)
    raw_events = []
    for t in traces:
        if not isinstance(t, dict):
            continue
        raw_events.append(
            {
                "event_id": f"lf-{t.get('id', '')}" if t.get("id") else None,
                "trace_id": str(t.get("id") or ""),
                "timestamp": t.get("timestamp"),
                "environment": str(t.get("environment") or "production").lower(),
                "service_name": str(t.get("name") or "langfuse"),
                "feature": str(t.get("name") or "langfuse"),
                "provider": "unknown",
                "model": str((t.get("metadata") or {}).get("model") or "unknown") if isinstance(t.get("metadata"), dict) else "unknown",
                "latency_ms": float(t.get("latency") or 0.0) * 1000.0,
                "status": "error" if str(t.get("level") or "").upper() == "ERROR" else "ok",
                "source": "langfuse",
            }
        )
    res = ingest_events(db, store, bus, project, raw_events, default_source="langfuse") if raw_events else {"accepted": 0, "new_incidents": []}
    if conn:
        conn.last_synced_at = datetime.now(UTC)
        db.commit()
    return {"fetched": len(traces), "accepted": res["accepted"], "new_incidents": res["new_incidents"]}


@router.get("/projects/{project_id}/deployments")
def list_deployments(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    rows = list(
        db.scalars(
            select(Deployment).where(Deployment.project_id == project.id).order_by(Deployment.deployed_at.desc()).limit(100)
        ).all()
    )
    return [
        {
            "id": d.id,
            "environment": d.environment,
            "version": d.version,
            "commit_sha": d.commit_sha,
            "git_ref": d.git_ref,
            "source": d.source,
            "status": d.status,
            "url": d.url,
            "extra_metadata": d.extra_metadata,
            "deployed_at": d.deployed_at.isoformat(),
        }
        for d in rows
    ]


@router.post("/projects/{project_id}/deployments", status_code=status.HTTP_201_CREATED)
def create_deployment(
    project_id: str,
    payload: CreateDeploymentRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    dep = Deployment(
        org_id=project.org_id,
        project_id=project.id,
        **payload.model_dump(),
    )
    db.add(dep)
    db.commit()
    return {"id": dep.id, **payload.model_dump(), "deployed_at": dep.deployed_at.isoformat()}


@router.get("/projects/{project_id}/audit-logs")
def list_audit_logs(project_id: str, limit: int = 100, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    rows = list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.org_id == project.org_id, AuditLog.project_id == project.id)
            .order_by(AuditLog.created_at.desc())
            .limit(min(500, limit))
        ).all()
    )
    return [
        {
            "id": r.id,
            "actor_type": r.actor_type,
            "actor_id": r.actor_id,
            "action": r.action,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "details": r.details,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/projects/{project_id}/product-metrics")
def get_product_metrics(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    rows = list(
        db.scalars(
            select(ProductMetricEvent).where(ProductMetricEvent.project_id == project.id)
        ).all()
    )
    ttft = [r.value for r in rows if r.event_name == "time_to_first_telemetry_seconds"]
    insights = sum(1 for r in rows if r.event_name == "insight_generated")
    rec_accepted = sum(1 for r in rows if r.event_name == "recommendation_accepted")
    rec_rejected = sum(1 for r in rows if r.event_name == "recommendation_rejected")
    verified_imp = sum(1 for r in rows if r.event_name == "verified_improvement")
    return {
        "time_to_first_telemetry_seconds": round(ttft[0], 2) if ttft else None,
        "insights_generated": insights,
        "recommendation_acceptance_rate": round(rec_accepted / (rec_accepted + rec_rejected), 3) if (rec_accepted + rec_rejected) else None,
        "verified_improvements": verified_imp,
    }
