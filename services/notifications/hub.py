from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import WebSocket
from sqlalchemy.orm import Session

from packages.core.config import get_settings
from packages.core.logging import get_logger
from packages.core.models import Notification
from packages.core.queue import get_runtime_bus
from packages.core.security import sign_webhook_payload

logger = get_logger(__name__)

NOTIFICATIONS_PUBSUB_CHANNEL = "notifications"


def validate_outbound_webhook_url(url: str) -> None:
    """Block SSRF targets (non-HTTP(S), HTTP in prod, loopback/private/link-local IPs)."""
    parsed = urlparse((url or "").strip())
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

    def is_device_online(self, device_id: str) -> bool:
        if not device_id:
            return False
        return any(meta.get("device_id") == device_id for meta in list(self._device_sockets.values()))

    def update_device_meta(
        self,
        device_id: str,
        *,
        enabled: bool | None = None,
        paused: bool | None = None,
        event_filters: list[str] | None = None,
    ) -> int:
        updated = 0
        for meta in list(self._device_sockets.values()):
            if meta.get("device_id") != device_id:
                continue
            if enabled is not None:
                meta["enabled"] = enabled
            if paused is not None:
                meta["paused"] = paused
            if event_filters is not None:
                meta["event_filters"] = list(event_filters)
            updated += 1
        return updated

    async def disconnect_device(self, device_id: str, code: int = 4401) -> int:
        if not device_id:
            return 0
        to_close: list[tuple[str, WebSocket]] = []
        async with self._lock:
            for org_id, conns in list(self._connections.items()):
                for ws in list(conns):
                    meta = self._device_sockets.get(ws)
                    if meta and meta.get("device_id") == device_id:
                        to_close.append((org_id, ws))
                        conns.discard(ws)
                        self._device_sockets.pop(ws, None)
                if not conns:
                    self._connections.pop(org_id, None)
        for _org_id, ws in to_close:
            try:
                await ws.close(code=code)
            except Exception:
                pass
        return len(to_close)

    async def broadcast(self, org_id: str, message: dict[str, Any]) -> int:
        async with self._lock:
            targets = list(self._connections.get(org_id, ()))
            metas = {ws: dict(self._device_sockets[ws]) for ws in targets if ws in self._device_sockets}
        sent = 0
        stale: list[WebSocket] = []
        msg_type = message.get("type", "")
        bypass_filters = msg_type in ("notification_ack", "device_updated")
        cat_category = message.get("category", "")
        for ws in targets:
            meta = metas.get(ws)
            if meta and not bypass_filters:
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


def publish_notification_event(org_id: str, message: dict[str, Any]) -> int:
    """Publish a notification event to the RuntimeBus Pub/Sub so separate worker/API processes stay synced."""
    envelope = {"org_id": org_id, "message": message}
    return get_runtime_bus().pubsub.publish(NOTIFICATIONS_PUBSUB_CHANNEL, envelope)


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
    norm_severity = (severity or "info").strip().lower()
    norm_category = (category or "system").strip().lower()
    state = cat_state if cat_state in VALID_CAT_STATES else severity_to_cat_state(norm_severity, norm_category)
    note = Notification(
        org_id=org_id,
        project_id=project_id,
        user_id=user_id,
        severity=norm_severity,
        category=norm_category,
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
        "read_at": note.read_at.isoformat() if note.read_at else None,
        "acknowledged_at": note.acknowledged_at.isoformat() if note.acknowledged_at else None,
        "acknowledged_by_type": note.acknowledged_by_type,
        "created_at": note.created_at.isoformat() if note.created_at else "",
    }


async def dispatch_signed_webhook(url: str, payload: dict[str, Any], secret: str = "") -> dict[str, Any]:
    """Dispatch a Slack-compatible signed outbound webhook payload with SSRF protection."""
    validate_outbound_webhook_url(url)
    body = json.dumps(payload, default=str).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "Sentinel-Webhook/0.1"}
    if secret:
        headers["X-Sentinel-Signature-256"] = sign_webhook_payload(body, secret)
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(url, content=body, headers=headers)
        return {"status_code": resp.status_code, "ok": resp.is_success}
