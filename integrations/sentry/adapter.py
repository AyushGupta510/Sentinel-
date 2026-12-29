from __future__ import annotations

from typing import Any


def parse_sentry_webhook_to_log(payload: dict[str, Any]) -> dict[str, Any]:
    """Convert an incoming Sentry issue/event webhook into a Sentinel structured log entry."""
    data = payload.get("data") or {}
    issue = data.get("issue") or payload.get("event") or payload
    title = str(issue.get("title") or payload.get("message") or "Sentry error event")
    culprit = str(issue.get("culprit") or "")
    level = str(issue.get("level") or "ERROR").upper()
    return {
        "environment": str(issue.get("environment") or "production"),
        "severity": level if level in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL") else "ERROR",
        "service_name": str(payload.get("project_slug") or "sentry"),
        "message": f"[Sentry] {title}" + (f" ({culprit})" if culprit else ""),
        "attributes": {
            "source": "sentry",
            "sentry_issue_id": str(issue.get("id") or ""),
            "action": str(payload.get("action") or ""),
        },
    }
