from __future__ import annotations

import ipaddress
import socket
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.analytics import AnalyticsStore
from packages.core.config import get_settings
from packages.core.models import (
    AlertRule,
    ApprovalRequest,
    AuditLog,
    Incident,
    ProductMetricEvent,
    Project,
    VerificationRecord,
)
from services.notifications.hub import dispatch_signed_webhook


def _validate_outbound_webhook_url(url: str) -> None:
    """Block SSRF targets (non-HTTP(S), HTTP in prod, loopback/private/link-local IPs)."""
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError("Webhook URL must use http:// or https://")
    if get_settings().env == "production" and scheme != "https":
        raise ValueError("Webhook URL must use https:// in production")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("Webhook URL is missing a valid hostname")
    if host in ("localhost", "metadata.google.internal"):
        raise ValueError("Webhook URL cannot target internal/loopback hosts")
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if scheme == "https" else 80))
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve webhook hostname '{host}'") from exc
    for info in infos:
        ip_str = info[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved or ip_obj.is_multicast:
            raise ValueError(f"Webhook URL resolves to blocked internal IP range ({ip_str})")

# Deterministic action policy allowlist.
# The LLM can ONLY propose actions; this code decides authorization, risk, and required role.
ALLOWED_ACTIONS: dict[str, dict[str, Any]] = {
    "record_staging_model_config": {
        "risk_level": "medium",
        "requires_approval": True,
        "min_role": "developer",
        "description": "Stage a recommended model/provider configuration for controlled testing (never auto-switches production).",
    },
    "update_alert_threshold": {
        "risk_level": "low",
        "requires_approval": True,
        "min_role": "developer",
        "description": "Update an existing alert rule threshold in Sentinel.",
    },
    "create_github_pr": {
        "risk_level": "medium",
        "requires_approval": True,
        "min_role": "developer",
        "description": "Create an instrumentation or model-configuration pull request on GitHub (requires optional write permission).",
    },
    "trigger_staging_eval": {
        "risk_level": "low",
        "requires_approval": True,
        "min_role": "developer",
        "description": "Run a representative model evaluation dataset against candidate models.",
    },
    "dispatch_webhook": {
        "risk_level": "low",
        "requires_approval": True,
        "min_role": "developer",
        "description": "Send a signed outbound incident webhook notification.",
    },
    "read_only_report": {
        "risk_level": "low",
        "requires_approval": False,
        "min_role": "viewer",
        "description": "Read-only incident report with manual remediation checklist.",
    },
}

ROLE_RANK = {"viewer": 0, "developer": 1, "admin": 2, "owner": 3}

# Explicit blocklist: LLM must never trigger direct production mutations or secret access.
DENIED_ACTION_KEYWORDS = (
    "delete_database",
    "drop_table",
    "expose_secret",
    "read_env",
    "auto_deploy_prod",
    "rotate_prod_without_approval",
    "exec_shell",
    "ssh_",
)


def evaluate_action_policy(action_type: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Deterministic policy evaluator — never delegates authorization to an LLM."""
    act = (action_type or "").strip().lower()
    for bad in DENIED_ACTION_KEYWORDS:
        if bad in act:
            return {
                "decision": "denied",
                "risk_level": "high",
                "min_role": "owner",
                "reason": f"Action '{act}' is explicitly prohibited by Sentinel security policy.",
            }

    spec = ALLOWED_ACTIONS.get(act)
    if not spec:
        return {
            "decision": "denied",
            "risk_level": "high",
            "min_role": "owner",
            "reason": f"Action '{act}' is not in the Sentinel permitted action allowlist.",
        }

    # Prevent sneaky production auto-switch inside staging model action.
    if act == "record_staging_model_config" and str((payload or {}).get("environment", "staging")).lower() == "production":
        return {
            "decision": "denied",
            "risk_level": "high",
            "min_role": "owner",
            "reason": "Direct production model switches are forbidden; approve staging testing first.",
        }

    return {
        "decision": "requires_approval" if spec["requires_approval"] else "allowed",
        "risk_level": spec["risk_level"],
        "min_role": spec["min_role"],
        "reason": spec["description"],
    }


def can_role_decide(user_role: str, required_role: str) -> bool:
    return ROLE_RANK.get(user_role.lower(), -1) >= ROLE_RANK.get(required_role.lower(), 99)


def record_audit(
    db: Session,
    *,
    org_id: str,
    project_id: str | None,
    actor_type: str,
    actor_id: str,
    action: str,
    resource_type: str = "",
    resource_id: str = "",
    details: dict[str, Any] | None = None,
    ip_address: str = "",
) -> AuditLog:
    entry = AuditLog(
        org_id=org_id,
        project_id=project_id,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    db.commit()
    return entry


async def execute_permitted_action(
    db: Session,
    approval: ApprovalRequest,
) -> dict[str, Any]:
    """Execute an explicitly human-approved, policy-cleared action."""
    if approval.policy_decision == "denied":
        raise PermissionError("Cannot execute a policy-denied action.")

    action = approval.action_type
    payload = approval.payload or {}
    project = db.get(Project, approval.project_id)
    if not project or project.org_id != approval.org_id:
        raise ValueError("Project not found for tenant.")

    if action == "record_staging_model_config":
        project.staging_model_config = {
            "provider": payload.get("provider", ""),
            "model_id": payload.get("model_id", ""),
            "reason": approval.rationale,
            "approval_id": approval.id,
            "updated_at": datetime.now(UTC).isoformat(),
        }
        db.commit()
        return {"status": "staged", "staging_model_config": project.staging_model_config}

    if action == "update_alert_threshold":
        rule_id = payload.get("rule_id")
        new_threshold = payload.get("new_threshold")
        rule = db.scalar(
            select(AlertRule).where(
                AlertRule.id == rule_id,
                AlertRule.org_id == approval.org_id,
                AlertRule.project_id == approval.project_id,
            )
        )
        if not rule or new_threshold is None:
            return {"status": "skipped", "reason": "Matching alert rule or threshold not provided."}
        old_threshold = rule.threshold
        rule.threshold = float(new_threshold)
        db.commit()
        return {"status": "updated", "rule_id": rule.id, "old_threshold": old_threshold, "new_threshold": rule.threshold}

    if action == "dispatch_webhook":
        url = str(payload.get("webhook_url") or "")
        if not url:
            return {"status": "skipped", "reason": "No webhook_url configured."}
        _validate_outbound_webhook_url(url)
        return await dispatch_signed_webhook(
            url,
            {
                "text": f"[Sentinel] Approved action executed: {approval.rationale}",
                "project_id": approval.project_id,
                "incident_id": approval.incident_id,
                "approval_id": approval.id,
            },
            secret=str(payload.get("webhook_secret") or ""),
        )

    if action == "create_github_pr":
        # Real GitHub PR execution is delegated cleanly to integrations/github when write perm exists.
        return {
            "status": "prepared",
            "note": "PR draft payload validated. Connect a GitHub App with pull_requests:write to open the PR automatically.",
            "branch": payload.get("branch", f"sentinel/fix-{approval.id[:8]}"),
            "files": payload.get("files", []),
        }

    if action == "trigger_staging_eval":
        return {"status": "queued", "workload_profile_id": payload.get("workload_profile_id", "")}

    return {"status": "recorded", "action_type": action}


def verify_outcome(
    db: Session,
    store: AnalyticsStore,
    org_id: str,
    project_id: str,
    incident: Incident | None,
    approval: ApprovalRequest | None,
    window_minutes: int = 30,
    min_requests: int = 3,
) -> VerificationRecord:
    """Compare post-action error rate, p95 latency, and cost against pre-incident baseline."""
    now = datetime.now(UTC)
    env = incident.environment if incident else "production"
    anchor = approval.decided_at if (approval and approval.decided_at) else (incident.started_at if incident else now)
    if anchor.tzinfo is None:
        anchor = anchor.replace(tzinfo=UTC)

    baseline_metrics = store.summarize_window(
        org_id,
        project_id,
        env,
        since=anchor - timedelta(minutes=window_minutes),
        until=anchor,
    )
    post_metrics = store.summarize_window(
        org_id,
        project_id,
        env,
        since=anchor,
        until=now + timedelta(seconds=1),
    )

    if post_metrics["request_count"] < min_requests:
        verdict = "unchanged"
        summary = (
            f"Insufficient post-action telemetry yet ({post_metrics['request_count']}/{min_requests} min requests) "
            "to verify outcome; continuing to monitor."
        )
    else:
        err_diff = post_metrics["error_rate"] - baseline_metrics["error_rate"]
        lat_diff = post_metrics["latency_p95_ms"] - baseline_metrics["latency_p95_ms"]
        cost_diff = post_metrics["cost_per_successful_op_usd"] - baseline_metrics["cost_per_successful_op_usd"]

        if err_diff < -0.005 or lat_diff < -100 or (err_diff <= 0 and cost_diff < 0):
            verdict = "improved"
            summary = (
                f"Post-action verification improved: error rate {baseline_metrics['error_rate']:.1%} → "
                f"{post_metrics['error_rate']:.1%}, p95 latency {baseline_metrics['latency_p95_ms']:.0f}ms → "
                f"{post_metrics['latency_p95_ms']:.0f}ms."
            )
            if incident and incident.status != "resolved":
                incident.status = "resolved"
                incident.resolved_at = now
        elif err_diff > 0.02 or lat_diff > 250:
            verdict = "regressed"
            summary = (
                f"Warning: metrics regressed post-action (error rate {baseline_metrics['error_rate']:.1%} → "
                f"{post_metrics['error_rate']:.1%}, p95 latency {baseline_metrics['latency_p95_ms']:.0f}ms → "
                f"{post_metrics['latency_p95_ms']:.0f}ms)."
            )
        else:
            verdict = "unchanged"
            summary = (
                f"Metrics remain stable relative to baseline (error rate {post_metrics['error_rate']:.1%}, "
                f"p95 latency {post_metrics['latency_p95_ms']:.0f}ms)."
            )

    record = VerificationRecord(
        org_id=org_id,
        project_id=project_id,
        incident_id=incident.id if incident else None,
        approval_id=approval.id if approval else None,
        baseline_metrics=baseline_metrics,
        post_metrics=post_metrics,
        verdict=verdict,
        summary=summary,
    )
    db.add(record)
    if verdict == "improved":
        db.add(
            ProductMetricEvent(
                org_id=org_id,
                project_id=project_id,
                event_name="verified_improvement",
                value=1.0,
                details={"incident_id": incident.id if incident else "", "approval_id": approval.id if approval else ""},
            )
        )
    db.commit()
    db.refresh(record)
    return record
