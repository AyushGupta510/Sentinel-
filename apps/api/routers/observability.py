from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.deps import get_current_user, get_store, require_project_access
from packages.core.analytics import AnalyticsStore
from packages.core.db import get_db
from packages.core.models import (
    AlertRule,
    ApprovalRequest,
    BilledCostRecord,
    CostAnomaly,
    Deployment,
    EvalCase,
    EvalDataset,
    EvalResult,
    EvalRun,
    Incident,
    InvestigationRun,
    Membership,
    ModelCatalogEntry,
    ModelPriceSnapshot,
    ModelRecommendation,
    ProductMetricEvent,
    RunbookDocument,
    User,
    VerificationRecord,
    WorkloadProfile,
)
from services.approvals.policy import (
    ALLOWED_ACTIONS,
    can_role_decide,
    execute_permitted_action,
    record_audit,
    verify_outcome,
)
from services.cost_intelligence.catalog import sync_litellm_cost_map
from services.cost_intelligence.engine import detect_cost_anomalies, get_cost_summary
from services.investigator.graph import run_incident_investigation
from services.investigator.rag import add_runbook_document
from services.model_advisor.engine import compare_staging_against_baseline, run_model_evaluation
from services.notifications.hub import create_notification, hub, notification_to_payload
from services.reliability.engine import compute_health_status, evaluate_alert_rules

router = APIRouter(prefix="/api/v1", tags=["observability"])


# ---------------------------------------------------------------------------
# Health Overview, Metrics, Traces & Logs
# ---------------------------------------------------------------------------


@router.get("/projects/{project_id}/overview")
def project_overview(
    project_id: str,
    environment: str | None = None,
    hours: int = 24,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = require_project_access(project_id, user, db)
    since = datetime.now(UTC) - timedelta(hours=max(1, min(720, hours)))
    summary = store.summarize_window(project.org_id, project.id, environment, since=since)
    timeseries = store.timeseries_buckets(project.org_id, project.id, environment, since=since, bucket_minutes=15 if hours <= 24 else 60)

    open_incidents = list(
        db.scalars(
            select(Incident)
            .where(
                Incident.org_id == project.org_id,
                Incident.project_id == project.id,
                Incident.status.in_(("open", "investigating", "awaiting_approval")),
            )
            .order_by(Incident.started_at.desc())
        ).all()
    )
    latest_rec = db.scalar(
        select(ModelRecommendation)
        .where(ModelRecommendation.project_id == project.id, ModelRecommendation.tier == "best_balance")
        .order_by(ModelRecommendation.created_at.desc())
        .limit(1)
    )
    latest_ver = db.scalar(
        select(VerificationRecord)
        .where(VerificationRecord.project_id == project.id)
        .order_by(VerificationRecord.verified_at.desc())
        .limit(1)
    )
    health = compute_health_status(summary, open_incidents)

    # Answer the 5 core Sentinel questions directly for the dashboard.
    five_questions = {
        "is_healthy": f"Status: {health.upper()} ({summary['error_rate']:.1%} error rate, {summary['latency_p95_ms']:.0f}ms p95 latency)",
        "what_is_wrong": open_incidents[0].title if open_incidents else "No active reliability incidents detected.",
        "why_happening": (
            f"Observed value {open_incidents[0].observed_value} vs threshold {open_incidents[0].threshold_value} on {open_incidents[0].trigger_metric}."
            if open_incidents
            else "All monitored metrics remain inside configured SLO thresholds."
        ),
        "what_should_do": (
            f"Evaluate {latest_rec.provider}/{latest_rec.model_id} in staging ({latest_rec.tier})."
            if latest_rec
            else "Continue monitoring or run a Model Advisor evaluation."
        ),
        "did_fix_work": latest_ver.summary if latest_ver else "No approved remediation verified yet.",
    }

    recent_deployments = list(
        db.scalars(
            select(Deployment)
            .where(Deployment.project_id == project.id)
            .order_by(Deployment.deployed_at.desc())
            .limit(5)
        ).all()
    )

    return {
        "project_id": project.id,
        "health_status": health,
        "summary": summary,
        "timeseries": timeseries,
        "open_incident_count": len(open_incidents),
        "five_questions": five_questions,
        "recent_deployments": [
            {
                "id": d.id,
                "version": d.version,
                "environment": d.environment,
                "source": d.source,
                "status": d.status,
                "deployed_at": d.deployed_at.isoformat(),
            }
            for d in recent_deployments
        ],
        "analytics_backend": store.backend_name,
    }


@router.get("/projects/{project_id}/traces")
def list_traces(
    project_id: str,
    trace_id: str | None = None,
    limit: int = 100,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = require_project_access(project_id, user, db)
    spans = store.query_spans(project.org_id, project.id, trace_id=trace_id, limit=min(500, limit))
    events = store.query_events(project.org_id, project.id, limit=min(500, limit))
    return {"spans": spans, "events": events}


@router.get("/projects/{project_id}/logs")
def list_logs(
    project_id: str,
    environment: str | None = None,
    severity: str | None = None,
    limit: int = 100,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = require_project_access(project_id, user, db)
    return store.query_logs(project.org_id, project.id, environment=environment, severity=severity, limit=min(500, limit))


@router.get("/projects/{project_id}/metrics")
def list_metrics(
    project_id: str,
    environment: str | None = None,
    metric_name: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = require_project_access(project_id, user, db)
    return store.query_metrics(project.org_id, project.id, environment=environment, metric_name=metric_name)


# ---------------------------------------------------------------------------
# Alert Rules & Incidents
# ---------------------------------------------------------------------------


class AlertRuleRequest(BaseModel):
    name: str
    environment: str = "production"
    metric: str = Field(pattern="^(error_rate|latency_p50|latency_p95|timeout_rate|provider_error_rate|retry_rate|request_count)$")
    operator: str = Field(default=">", pattern="^(>|>=|<|<=)$")
    threshold: float
    window_seconds: int = Field(default=300, ge=30, le=86400)
    min_requests: int = Field(default=5, ge=1)
    severity: str = Field(default="warning", pattern="^(info|warning|critical)$")
    cooldown_seconds: int = Field(default=900, ge=60)
    enabled: bool = True


class CreateIncidentRequest(BaseModel):
    title: str
    environment: str = "production"
    description: str = ""
    severity: str = Field(default="warning", pattern="^(info|warning|critical)$")
    trigger_metric: str = "manual"


@router.get("/projects/{project_id}/alert-rules")
def list_alert_rules(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    rules = list(db.scalars(select(AlertRule).where(AlertRule.project_id == project.id)).all())
    return [
        {
            "id": r.id, "name": r.name, "environment": r.environment, "metric": r.metric,
            "operator": r.operator, "threshold": r.threshold, "window_seconds": r.window_seconds,
            "min_requests": r.min_requests, "severity": r.severity, "cooldown_seconds": r.cooldown_seconds,
            "enabled": r.enabled,
        }
        for r in rules
    ]


@router.post("/projects/{project_id}/alert-rules", status_code=status.HTTP_201_CREATED)
def create_alert_rule(
    project_id: str,
    payload: AlertRuleRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    rule = AlertRule(org_id=project.org_id, project_id=project.id, **payload.model_dump())
    db.add(rule)
    db.commit()
    return {"id": rule.id, **payload.model_dump()}


@router.delete("/projects/{project_id}/alert-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alert_rule(
    project_id: str,
    rule_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="admin")
    rule = db.scalar(select(AlertRule).where(AlertRule.id == rule_id, AlertRule.project_id == project.id))
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    db.delete(rule)
    db.commit()


@router.post("/projects/{project_id}/alert-rules/evaluate")
def trigger_alert_evaluation(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    created = evaluate_alert_rules(db, store, project.org_id, project.id)
    return {"created_incidents": [i.id for i in created], "count": len(created)}


def _incident_dict(i: Incident) -> dict[str, Any]:
    return {
        "id": i.id,
        "org_id": i.org_id,
        "project_id": i.project_id,
        "environment": i.environment,
        "title": i.title,
        "description": i.description,
        "severity": i.severity,
        "status": i.status,
        "trigger_metric": i.trigger_metric,
        "threshold_value": i.threshold_value,
        "observed_value": i.observed_value,
        "baseline_value": i.baseline_value,
        "correlated_deployment_id": i.correlated_deployment_id,
        "started_at": i.started_at.isoformat() if i.started_at else None,
        "resolved_at": i.resolved_at.isoformat() if i.resolved_at else None,
    }


@router.get("/projects/{project_id}/incidents")
def list_incidents(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    rows = list(
        db.scalars(
            select(Incident).where(Incident.project_id == project.id).order_by(Incident.started_at.desc())
        ).all()
    )
    return [_incident_dict(i) for i in rows]


@router.post("/projects/{project_id}/incidents", status_code=status.HTTP_201_CREATED)
def create_incident(
    project_id: str,
    payload: CreateIncidentRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    inc = Incident(org_id=project.org_id, project_id=project.id, **payload.model_dump())
    db.add(inc)
    db.commit()
    return _incident_dict(inc)


@router.get("/projects/{project_id}/incidents/{incident_id}")
def get_incident(
    project_id: str,
    incident_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db)
    inc = db.scalar(select(Incident).where(Incident.id == incident_id, Incident.project_id == project.id))
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    investigations = list(
        db.scalars(
            select(InvestigationRun).where(InvestigationRun.incident_id == inc.id).order_by(InvestigationRun.started_at.desc())
        ).all()
    )
    approvals = list(
        db.scalars(
            select(ApprovalRequest).where(ApprovalRequest.incident_id == inc.id).order_by(ApprovalRequest.created_at.desc())
        ).all()
    )
    verifications = list(
        db.scalars(
            select(VerificationRecord).where(VerificationRecord.incident_id == inc.id).order_by(VerificationRecord.verified_at.desc())
        ).all()
    )
    return {
        "incident": _incident_dict(inc),
        "investigations": [
            {
                "id": r.id, "thread_id": r.thread_id, "status": r.status,
                "hypotheses": r.hypotheses, "evidence_gaps": r.evidence_gaps,
                "retrieved_docs": r.retrieved_docs, "report_md": r.report_md,
                "proposed_action": r.proposed_action, "node_trace": r.node_trace,
                "iteration_count": r.iteration_count, "state_snapshot": r.state_snapshot,
                "started_at": r.started_at.isoformat(),
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            }
            for r in investigations
        ],
        "approvals": [
            {
                "id": a.id, "action_type": a.action_type, "target": a.target,
                "payload": a.payload, "rationale": a.rationale, "risk_level": a.risk_level,
                "policy_decision": a.policy_decision, "policy_reason": a.policy_reason,
                "status": a.status, "execution_result": a.execution_result,
                "created_at": a.created_at.isoformat(),
                "decided_at": a.decided_at.isoformat() if a.decided_at else None,
            }
            for a in approvals
        ],
        "verifications": [
            {
                "id": v.id, "verdict": v.verdict, "summary": v.summary,
                "baseline_metrics": v.baseline_metrics, "post_metrics": v.post_metrics,
                "verified_at": v.verified_at.isoformat(),
            }
            for v in verifications
        ],
    }


@router.post("/projects/{project_id}/incidents/{incident_id}/investigate")
async def investigate_incident(
    project_id: str,
    incident_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    inc = db.scalar(select(Incident).where(Incident.id == incident_id, Incident.project_id == project.id))
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    inv_run, approval = run_incident_investigation(db, store, inc)
    note = create_notification(
        db,
        org_id=project.org_id,
        project_id=project.id,
        severity="warning",
        category="approval",
        title="Investigation complete — approval requested",
        body=f"Proposed action: {approval.action_type} ({approval.risk_level} risk).",
        link=f"/projects/{project.id}/incidents",
        cat_state="warning",
    )
    await hub.broadcast(project.org_id, notification_to_payload(note))
    record_audit(
        db,
        org_id=project.org_id,
        project_id=project.id,
        actor_type="agent",
        actor_id="langgraph-investigator",
        action="investigation.completed",
        resource_type="investigation",
        resource_id=inv_run.id,
        details={"incident_id": inc.id, "proposed_action": approval.action_type},
    )
    return {
        "investigation": {
            "id": inv_run.id, "thread_id": inv_run.thread_id, "status": inv_run.status,
            "hypotheses": inv_run.hypotheses, "evidence_gaps": inv_run.evidence_gaps,
            "retrieved_docs": inv_run.retrieved_docs, "report_md": inv_run.report_md,
            "proposed_action": inv_run.proposed_action, "node_trace": inv_run.node_trace,
        },
        "approval": {
            "id": approval.id, "action_type": approval.action_type, "target": approval.target,
            "risk_level": approval.risk_level, "policy_decision": approval.policy_decision,
            "policy_reason": approval.policy_reason, "status": approval.status,
        },
    }


# ---------------------------------------------------------------------------
# Runbooks (RAG Knowledge Base)
# ---------------------------------------------------------------------------


class CreateRunbookRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    content: str = Field(min_length=10)
    source: str = "upload"
    tags: list[str] = Field(default_factory=list)


@router.get("/projects/{project_id}/runbooks")
def list_runbooks(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    docs = list(
        db.scalars(
            select(RunbookDocument).where(RunbookDocument.project_id == project.id).order_by(RunbookDocument.created_at.desc())
        ).all()
    )
    return [
        {"id": d.id, "title": d.title, "source": d.source, "tags": d.tags, "content_preview": d.content[:240], "created_at": d.created_at.isoformat()}
        for d in docs
    ]


@router.post("/projects/{project_id}/runbooks", status_code=status.HTTP_201_CREATED)
def create_runbook(
    project_id: str,
    payload: CreateRunbookRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    doc = add_runbook_document(
        db,
        org_id=project.org_id,
        project_id=project.id,
        title=payload.title,
        content=payload.content,
        source=payload.source,
        tags=payload.tags,
    )
    return {"id": doc.id, "title": doc.title, "source": doc.source, "tags": doc.tags}


@router.delete("/projects/{project_id}/runbooks/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_runbook(
    project_id: str,
    doc_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    doc = db.scalar(select(RunbookDocument).where(RunbookDocument.id == doc_id, RunbookDocument.project_id == project.id))
    if not doc:
        raise HTTPException(status_code=404, detail="Runbook not found")
    db.delete(doc)
    db.commit()


# ---------------------------------------------------------------------------
# Human-in-the-Loop Approvals & Outcome Verification
# ---------------------------------------------------------------------------


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    reason: str = ""


@router.get("/projects/{project_id}/approvals")
def list_approvals(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    rows = list(
        db.scalars(
            select(ApprovalRequest).where(ApprovalRequest.project_id == project.id).order_by(ApprovalRequest.created_at.desc())
        ).all()
    )
    return [
        {
            "id": a.id, "incident_id": a.incident_id, "investigation_id": a.investigation_id,
            "action_type": a.action_type, "target": a.target, "payload": a.payload,
            "rationale": a.rationale, "risk_level": a.risk_level,
            "policy_decision": a.policy_decision, "policy_reason": a.policy_reason,
            "status": a.status, "execution_result": a.execution_result,
            "decision_reason": a.decision_reason, "decided_by_user_id": a.decided_by_user_id,
            "created_at": a.created_at.isoformat(),
            "decided_at": a.decided_at.isoformat() if a.decided_at else None,
        }
        for a in rows
    ]


@router.post("/projects/{project_id}/approvals/{approval_id}/decide")
async def decide_approval(
    project_id: str,
    approval_id: str,
    payload: ApprovalDecisionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    project, mem = require_project_access(project_id, user, db, min_role="developer")
    approval = db.scalar(
        select(ApprovalRequest).where(ApprovalRequest.id == approval_id, ApprovalRequest.project_id == project.id)
    )
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if approval.status != "pending":
        raise HTTPException(status_code=409, detail=f"Approval is already '{approval.status}'")

    required_role = ALLOWED_ACTIONS.get(approval.action_type, {}).get("min_role", "admin")
    if not can_role_decide(mem.role, required_role):
        raise HTTPException(status_code=403, detail=f"Role '{required_role}' required to decide this action")

    approval.decided_by_user_id = user.id
    approval.decision_reason = payload.reason
    approval.decided_at = datetime.now(UTC)

    inc = db.get(Incident, approval.incident_id) if approval.incident_id else None
    inv = db.get(InvestigationRun, approval.investigation_id) if approval.investigation_id else None
    verification = None

    if payload.decision == "reject":
        approval.status = "rejected"
        if inv:
            inv.status = "rejected"
        if inc:
            inc.status = "open"
        db.commit()
        record_audit(
            db, org_id=project.org_id, project_id=project.id, actor_type="user", actor_id=user.id,
            action="approval.rejected", resource_type="approval", resource_id=approval.id,
            details={"reason": payload.reason},
        )
    else:
        approval.status = "approved"
        try:
            exec_res = await execute_permitted_action(db, approval)
            approval.status = "executed"
            approval.execution_result = exec_res
        except PermissionError as exc:
            approval.status = "denied"
            approval.execution_result = {"error": str(exc)}
        except Exception as exc:
            approval.status = "failed"
            approval.execution_result = {"error": str(exc)}
        if inv:
            inv.status = "completed"
        db.commit()
        verification = verify_outcome(db, store, project.org_id, project.id, inc, approval)
        note = create_notification(
            db,
            org_id=project.org_id,
            project_id=project.id,
            severity="success" if verification.verdict == "improved" else "info",
            category="verification",
            title=f"Action executed — verdict: {verification.verdict}",
            body=verification.summary,
            link=f"/projects/{project.id}/incidents",
            cat_state="success" if verification.verdict == "improved" else "healthy",
        )
        await hub.broadcast(project.org_id, notification_to_payload(note))
        record_audit(
            db, org_id=project.org_id, project_id=project.id, actor_type="user", actor_id=user.id,
            action="approval.executed", resource_type="approval", resource_id=approval.id,
            details={"action_type": approval.action_type, "verdict": verification.verdict},
        )

    return {
        "approval": {
            "id": approval.id, "status": approval.status, "execution_result": approval.execution_result,
            "decided_at": approval.decided_at.isoformat() if approval.decided_at else None,
        },
        "verification": (
            {
                "id": verification.id, "verdict": verification.verdict, "summary": verification.summary,
                "baseline_metrics": verification.baseline_metrics, "post_metrics": verification.post_metrics,
            }
            if verification
            else None
        ),
    }


@router.get("/projects/{project_id}/verifications")
def list_verifications(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    rows = list(
        db.scalars(
            select(VerificationRecord).where(VerificationRecord.project_id == project.id).order_by(VerificationRecord.verified_at.desc())
        ).all()
    )
    return [
        {
            "id": v.id, "incident_id": v.incident_id, "approval_id": v.approval_id,
            "verdict": v.verdict, "summary": v.summary,
            "baseline_metrics": v.baseline_metrics, "post_metrics": v.post_metrics,
            "verified_at": v.verified_at.isoformat(),
        }
        for v in rows
    ]


# ---------------------------------------------------------------------------
# Cost Intelligence & Model Catalog
# ---------------------------------------------------------------------------


class BilledCostRequest(BaseModel):
    environment: str = "production"
    provider: str
    model: str = ""
    cost_type: str = Field(pattern="^(provider_billed|invoice_reconciled)$")
    amount_usd: float = Field(ge=0)
    input_tokens: int = 0
    output_tokens: int = 0
    period_start: datetime
    period_end: datetime
    reference_id: str = ""
    notes: str = ""


@router.get("/projects/{project_id}/costs/summary")
def costs_summary(
    project_id: str,
    environment: str | None = None,
    hours: int = 24,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = require_project_access(project_id, user, db)
    return get_cost_summary(db, store, project.org_id, project.id, environment=environment, hours=hours)


@router.get("/projects/{project_id}/costs/anomalies")
def list_cost_anomalies(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    rows = list(
        db.scalars(
            select(CostAnomaly).where(CostAnomaly.project_id == project.id).order_by(CostAnomaly.detected_at.desc()).limit(50)
        ).all()
    )
    return [
        {
            "id": a.id, "environment": a.environment, "dimension": a.dimension,
            "dimension_value": a.dimension_value, "baseline_cost_usd": a.baseline_cost_usd,
            "observed_cost_usd": a.observed_cost_usd, "delta_pct": a.delta_pct,
            "explanation": a.explanation, "detected_at": a.detected_at.isoformat(),
        }
        for a in rows
    ]


@router.post("/projects/{project_id}/costs/detect-anomalies")
def run_anomaly_detection(
    project_id: str,
    environment: str = "production",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    anomalies = detect_cost_anomalies(db, store, project.org_id, project.id, environment=environment)
    return {"detected": len(anomalies), "ids": [a.id for a in anomalies]}


@router.get("/projects/{project_id}/costs/billed-records")
def list_billed_records(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    rows = list(
        db.scalars(
            select(BilledCostRecord).where(BilledCostRecord.project_id == project.id).order_by(BilledCostRecord.period_end.desc())
        ).all()
    )
    return [
        {
            "id": r.id, "environment": r.environment, "provider": r.provider, "model": r.model,
            "cost_type": r.cost_type, "amount_usd": r.amount_usd, "input_tokens": r.input_tokens,
            "output_tokens": r.output_tokens, "period_start": r.period_start.isoformat(),
            "period_end": r.period_end.isoformat(), "reference_id": r.reference_id, "notes": r.notes,
        }
        for r in rows
    ]


@router.post("/projects/{project_id}/costs/billed-records", status_code=status.HTTP_201_CREATED)
def add_billed_record(
    project_id: str,
    payload: BilledCostRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    rec = BilledCostRecord(org_id=project.org_id, project_id=project.id, **payload.model_dump())
    db.add(rec)
    db.commit()
    return {"id": rec.id, **payload.model_dump(mode="json")}


@router.get("/models/catalog")
def get_model_catalog(db: Session = Depends(get_db)):
    entries = list(db.scalars(select(ModelCatalogEntry).where(ModelCatalogEntry.active.is_(True))).all())
    out = []
    for e in entries:
        snap = db.scalar(
            select(ModelPriceSnapshot)
            .where(ModelPriceSnapshot.model_catalog_id == e.id)
            .order_by(ModelPriceSnapshot.effective_from.desc())
            .limit(1)
        )
        out.append(
            {
                "id": e.id, "provider": e.provider, "model_id": e.model_id,
                "display_name": e.display_name, "capabilities": e.capabilities,
                "context_window": e.context_window, "regions": e.regions,
                "baseline_quality_score": e.baseline_quality_score,
                "baseline_latency_ms": e.baseline_latency_ms,
                "baseline_reliability": e.baseline_reliability,
                "pricing": (
                    {
                        "snapshot_id": snap.id,
                        "input_per_1m_usd": snap.input_per_1m_usd,
                        "output_per_1m_usd": snap.output_per_1m_usd,
                        "cached_input_per_1m_usd": snap.cached_input_per_1m_usd,
                        "source": snap.source,
                        "effective_from": snap.effective_from.isoformat(),
                    }
                    if snap
                    else None
                ),
            }
        )
    return out


@router.post("/admin/models/sync-litellm")
async def trigger_litellm_sync(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    is_admin = db.scalar(
        select(Membership.id).where(
            Membership.user_id == user.id,
            Membership.role.in_(("admin", "owner")),
        ).limit(1)
    )
    if not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requires 'admin' or 'owner' role to sync the model pricing catalog",
        )
    return await sync_litellm_cost_map(db)


# ---------------------------------------------------------------------------
# Model Advisor: Workload Profiles, Eval Datasets, Runs & Recommendations
# ---------------------------------------------------------------------------


class WorkloadProfileRequest(BaseModel):
    name: str
    task_type: str = Field(pattern="^(customer_support|rag_qa|data_extraction|coding|classification|agentic)$")
    required_capabilities: list[str] = Field(default_factory=list)
    max_latency_ms: float = 3000.0
    quality_threshold: float = Field(default=0.80, ge=0.1, le=0.99)
    budget_priority: str = Field(default="balanced", pattern="^(lowest_cost|balanced|best_quality)$")
    allowed_regions: list[str] = Field(default_factory=lambda: ["global"])
    avg_input_tokens: int = 600
    avg_output_tokens: int = 220
    current_model: str = ""


class EvalDatasetRequest(BaseModel):
    name: str
    description: str = ""
    task_type: str = "customer_support"


class EvalCaseRequest(BaseModel):
    prompt_input: str
    expected_output: str = ""
    rubric: str = ""
    expected_json_keys: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class RunEvalRequest(BaseModel):
    workload_profile_id: str
    dataset_id: str | None = None


class RecommendationDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(accept_staging|rollout|reject)$")


@router.get("/projects/{project_id}/workloads")
def list_workloads(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    rows = list(db.scalars(select(WorkloadProfile).where(WorkloadProfile.project_id == project.id)).all())
    return [
        {
            "id": w.id, "name": w.name, "task_type": w.task_type,
            "required_capabilities": w.required_capabilities, "max_latency_ms": w.max_latency_ms,
            "quality_threshold": w.quality_threshold, "budget_priority": w.budget_priority,
            "allowed_regions": w.allowed_regions, "avg_input_tokens": w.avg_input_tokens,
            "avg_output_tokens": w.avg_output_tokens, "current_model": w.current_model,
        }
        for w in rows
    ]


@router.post("/projects/{project_id}/workloads", status_code=status.HTTP_201_CREATED)
def create_workload(
    project_id: str,
    payload: WorkloadProfileRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    wp = WorkloadProfile(org_id=project.org_id, project_id=project.id, **payload.model_dump())
    db.add(wp)
    db.commit()
    return {"id": wp.id, **payload.model_dump()}


@router.get("/projects/{project_id}/eval-datasets")
def list_eval_datasets(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    ds_list = list(db.scalars(select(EvalDataset).where(EvalDataset.project_id == project.id)).all())
    return [
        {
            "id": d.id, "name": d.name, "description": d.description,
            "task_type": d.task_type, "case_count": len(d.cases),
        }
        for d in ds_list
    ]


@router.post("/projects/{project_id}/eval-datasets", status_code=status.HTTP_201_CREATED)
def create_eval_dataset(
    project_id: str,
    payload: EvalDatasetRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    ds = EvalDataset(org_id=project.org_id, project_id=project.id, **payload.model_dump())
    db.add(ds)
    db.commit()
    return {"id": ds.id, **payload.model_dump(), "case_count": 0}


@router.delete("/projects/{project_id}/eval-datasets/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_eval_dataset(
    project_id: str,
    dataset_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    ds = db.scalar(select(EvalDataset).where(EvalDataset.id == dataset_id, EvalDataset.project_id == project.id))
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    db.delete(ds)
    db.commit()


@router.post("/projects/{project_id}/eval-datasets/{dataset_id}/cases", status_code=status.HTTP_201_CREATED)
def add_eval_case(
    project_id: str,
    dataset_id: str,
    payload: EvalCaseRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    ds = db.scalar(select(EvalDataset).where(EvalDataset.id == dataset_id, EvalDataset.project_id == project.id))
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    case = EvalCase(dataset_id=ds.id, **payload.model_dump())
    db.add(case)
    db.commit()
    return {"id": case.id, **payload.model_dump()}


@router.post("/projects/{project_id}/eval-runs", status_code=status.HTTP_201_CREATED)
def create_eval_run(
    project_id: str,
    payload: RunEvalRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    profile = db.scalar(
        select(WorkloadProfile).where(WorkloadProfile.id == payload.workload_profile_id, WorkloadProfile.project_id == project.id)
    )
    if not profile:
        raise HTTPException(status_code=404, detail="Workload profile not found")
    ds = None
    if payload.dataset_id:
        ds = db.scalar(select(EvalDataset).where(EvalDataset.id == payload.dataset_id, EvalDataset.project_id == project.id))
    run = run_model_evaluation(db, store, project.org_id, project.id, profile, dataset=ds)
    return _eval_run_detail(db, run)


def _eval_run_detail(db: Session, run: EvalRun) -> dict[str, Any]:
    results = list(
        db.scalars(select(EvalResult).where(EvalResult.eval_run_id == run.id).order_by(EvalResult.composite_score.desc())).all()
    )
    recs = list(
        db.scalars(select(ModelRecommendation).where(ModelRecommendation.eval_run_id == run.id)).all()
    )
    return {
        "id": run.id, "workload_profile_id": run.workload_profile_id, "status": run.status,
        "evaluation_mode": run.evaluation_mode, "candidate_count": run.candidate_count,
        "summary": run.summary, "started_at": run.started_at.isoformat(),
        "results": [
            {
                "id": r.id, "provider": r.provider, "model_id": r.model_id,
                "quality_score": r.quality_score, "latency_p50_ms": r.latency_p50_ms,
                "latency_p95_ms": r.latency_p95_ms, "reliability_rate": r.reliability_rate,
                "failure_rate": r.failure_rate, "tasks_evaluated": r.tasks_evaluated,
                "tasks_passed": r.tasks_passed, "total_cost_usd": r.total_cost_usd,
                "retry_cost_usd": r.retry_cost_usd, "cost_per_successful_task": r.cost_per_successful_task,
                "composite_score": r.composite_score, "passed_constraints": r.passed_constraints,
                "disqualification_reason": r.disqualification_reason,
            }
            for r in results
        ],
        "recommendations": [
            {
                "id": rec.id, "tier": rec.tier, "provider": rec.provider, "model_id": rec.model_id,
                "rationale": rec.rationale, "evidence": rec.evidence, "status": rec.status,
                "staging_comparison": rec.staging_comparison,
            }
            for rec in recs
        ],
    }


@router.get("/projects/{project_id}/eval-runs")
def list_eval_runs(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    runs = list(db.scalars(select(EvalRun).where(EvalRun.project_id == project.id).order_by(EvalRun.started_at.desc()).limit(20)).all())
    return [_eval_run_detail(db, r) for r in runs]


@router.get("/projects/{project_id}/recommendations")
def list_recommendations(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project, _ = require_project_access(project_id, user, db)
    recs = list(
        db.scalars(
            select(ModelRecommendation)
            .where(ModelRecommendation.project_id == project.id)
            .order_by(ModelRecommendation.created_at.desc())
            .limit(30)
        ).all()
    )
    return [
        {
            "id": rec.id, "eval_run_id": rec.eval_run_id, "tier": rec.tier,
            "provider": rec.provider, "model_id": rec.model_id, "rationale": rec.rationale,
            "evidence": rec.evidence, "status": rec.status, "staging_comparison": rec.staging_comparison,
            "created_at": rec.created_at.isoformat(),
        }
        for rec in recs
    ]


@router.post("/projects/{project_id}/recommendations/{rec_id}/decision")
def decide_recommendation(
    project_id: str,
    rec_id: str,
    payload: RecommendationDecisionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project, _ = require_project_access(project_id, user, db, min_role="developer")
    rec = db.scalar(
        select(ModelRecommendation).where(ModelRecommendation.id == rec_id, ModelRecommendation.project_id == project.id)
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")

    if payload.decision == "accept_staging":
        rec.status = "accepted_staging"
        project.staging_model_config = {"provider": rec.provider, "model_id": rec.model_id, "rec_id": rec.id}
        db.add(ProductMetricEvent(org_id=project.org_id, project_id=project.id, event_name="recommendation_accepted", value=1.0))
    elif payload.decision == "rollout":
        rec.status = "rolled_out"
        project.active_model_config = {"provider": rec.provider, "model_id": rec.model_id, "rec_id": rec.id}
        db.add(ProductMetricEvent(org_id=project.org_id, project_id=project.id, event_name="recommendation_accepted", value=1.0))
    else:
        rec.status = "rejected"
        db.add(ProductMetricEvent(org_id=project.org_id, project_id=project.id, event_name="recommendation_rejected", value=1.0))

    db.commit()
    record_audit(
        db, org_id=project.org_id, project_id=project.id, actor_type="user", actor_id=user.id,
        action=f"recommendation.{payload.decision}", resource_type="model_recommendation",
        resource_id=rec.id, details={"model": f"{rec.provider}/{rec.model_id}"},
    )
    return {"id": rec.id, "status": rec.status, "provider": rec.provider, "model_id": rec.model_id}


@router.post("/projects/{project_id}/recommendations/{rec_id}/compare-staging")
def compare_recommendation_staging(
    project_id: str,
    rec_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    store: AnalyticsStore = Depends(get_store),
):
    project, _ = require_project_access(project_id, user, db)
    rec = db.scalar(
        select(ModelRecommendation).where(ModelRecommendation.id == rec_id, ModelRecommendation.project_id == project.id)
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")
    return compare_staging_against_baseline(db, store, project.org_id, project.id, rec)
