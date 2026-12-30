from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
from fastapi import WebSocket
from sqlalchemy.orm import Session

from packages.core.logging import get_logger
from packages.core.models import Notification
from packages.core.security import sign_webhook_payload

logger = get_logger(__name__)

# Valid desktop cat states from product specification:
# Idle, Working, Healthy, Warning, Critical, Success, Offline
VALID_CAT_STATES = {"idle", "working", "healthy", "warning", "critical", "success", "offline"}


def severity_to_cat_state(severity: str, category: str = "") -> str:
    if category == "verification" and severity == "success":
        return "success"
    if severity == "critical":
        return "critical"
    if severity == "warning":
        return "warning"
    if severity == "success":
        return "success"
    if category == "investigation":
        return "working"
    return "healthy"


class NotificationHub:
    """In-process WebSocket fan-out hub for browser dashboards and PySide6 desktop companions."""

    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = {}  # org_id -> set[WebSocket]
        self._device_sockets: dict[WebSocket, dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, org_id: str, websocket: WebSocket, device_meta: dict[str, Any] | None = None) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.setdefault(org_id, set()).add(websocket)
            if device_meta:
                self._device_sockets[websocket] = device_meta

    async def disconnect(self, org_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            conns = self._connections.get(org_id)
            if conns:
                conns.discard(websocket)
                if not conns:
                    self._connections.pop(org_id, None)
            self._device_sockets.pop(websocket, None)

    async def broadcast(self, org_id: str, message: dict[str, Any]) -> int:
        async with self._lock:
            targets = list(self._connections.get(org_id, ()))
            metas = {ws: self._device_sockets.get(ws) for ws in targets}
        sent = 0
        stale: list[WebSocket] = []
        cat_category = message.get("category", "")
        for ws in targets:
            meta = metas.get(ws)
            if meta:
                if meta.get("paused") or not meta.get("enabled", True):
                    continue
                filters = meta.get("event_filters")
                if filters is not None and cat_category and cat_category not in filters:
                    continue
            try:
                await ws.send_json(message)
                sent += 1
            except Exception:
                stale.append(ws)
        for ws in stale:
            await self.disconnect(org_id, ws)
        return sent


hub = NotificationHub()


def create_notification(
    db: Session,
    *,
    org_id: str,
    project_id: str | None,
    severity: str,
    category: str,
    title: str,
    body: str,
    link: str = "",
    cat_state: str | None = None,
    user_id: str | None = None,
) -> Notification:
    state = cat_state if cat_state in VALID_CAT_STATES else severity_to_cat_state(severity, category)
    note = Notification(
        org_id=org_id,
        project_id=project_id,
        user_id=user_id,
        severity=severity,
        category=category,
        title=title,
        body=body,
        link=link,
        cat_state=state,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def notification_to_payload(note: Notification) -> dict[str, Any]:
    return {
        "type": "notification",
        "id": note.id,
        "org_id": note.org_id,
        "project_id": note.project_id,
        "severity": note.severity,
        "category": note.category,
        "title": note.title,
        "body": note.body,
        "link": note.link,
        "cat_state": note.cat_state,
        "created_at": note.created_at.isoformat() if note.created_at else "",
    }


async def dispatch_signed_webhook(url: str, payload: dict[str, Any], secret: str = "") -> dict[str, Any]:
    """Dispatch a Slack-compatible signed outbound webhook payload."""
    body = json.dumps(payload, default=str).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "Sentinel-Webhook/0.1"}
    if secret:
        headers["X-Sentinel-Signature-256"] = sign_webhook_payload(body, secret)
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(url, content=body, headers=headers)
        return {"status_code": resp.status_code, "ok": resp.is_success}
