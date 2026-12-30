from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from desktop.companion.client import SentinelDesktopClient
from desktop.companion.state_machine import (
    STATE_TO_ACTIVITY,
    CatActivity,
    CatState,
    CatStateMachine,
    InteractionState,
    resolve_animation_pose,
)
from desktop.companion.universe import (
    CHARACTERS,
    FRAME_COUNT,
    POSE_INDEX,
    POSE_ORDER,
    portrait_path,
    resolve_character_id,
    sprite_sheet_path,
)
from services.notifications.hub import NotificationHub


def test_enums_and_sprite_pose_contract():
    assert len(POSE_ORDER) == 13
    assert FRAME_COUNT == 13
    assert {a.value for a in CatActivity} == set(POSE_ORDER)
    assert set(POSE_INDEX.keys()) == set(POSE_ORDER)
    assert set(STATE_TO_ACTIVITY.keys()) == set(CatState)
    assert {s.value for s in InteractionState} == {"normal", "dragging", "interacting", "paused"}


def test_character_resolution_and_sprite_assets():
    ids = {c["id"] for c in CHARACTERS}
    assert ids == {"sentinel", "nova", "pixel", "luna", "byte"}
    assert resolve_character_id("NOVA") == "nova"
    assert resolve_character_id("unknown-cat") == "sentinel"
    assert resolve_character_id(None) == "sentinel"

    for cid in ids:
        assert sprite_sheet_path(cid).exists(), f"Missing sheet for {cid}"
        assert portrait_path(cid).exists(), f"Missing portrait for {cid}"


def test_state_machine_interactions_never_overwrite_health():
    sm = CatStateMachine(state=CatState.CRITICAL)
    sm.online = True

    assert sm.activity == CatActivity.ALERT
    assert sm.interaction_state == InteractionState.NORMAL

    assert sm.pet() == CatActivity.HAPPY
    assert sm.state == CatState.CRITICAL
    assert sm.interaction_state == InteractionState.INTERACTING

    assert sm.feed_treat() == CatActivity.EXCITED
    assert sm.state == CatState.CRITICAL

    assert sm.play() == CatActivity.CELEBRATING
    assert sm.state == CatState.CRITICAL

    assert sm.toggle_sleep() == CatActivity.SLEEPING
    assert sm.state == CatState.CRITICAL

    assert sm.toggle_sleep() == CatActivity.ALERT
    assert sm.state == CatState.CRITICAL

    assert sm.set_activity("walking") == CatActivity.WALKING
    assert sm.state == CatState.CRITICAL

    assert sm.set_activity(None) == CatActivity.ALERT
    assert sm.state == CatState.CRITICAL

    assert sm.toggle_follow() is True
    assert sm.toggle_follow() is False

    sm.set_character("byte")
    assert sm.active_character == "byte"
    sm.set_character("nonexistent")
    assert sm.active_character == "sentinel"


def test_decorative_and_heartbeat_events_do_not_clobber_state():
    sm = CatStateMachine()
    state, notify = sm.handle_event(
        {
            "type": "state",
            "cat_state": "critical",
            "open_incidents": 3,
            "projects": 2,
            "title": "3 open incident(s)",
        }
    )
    assert state == CatState.CRITICAL
    assert notify is False  # state syncs never spam popups
    assert sm.online is True
    assert sm.open_incidents == 3
    assert sm.projects == 2

    # Heartbeat frames must not overwrite state
    assert sm.handle_event({"type": "pong"}) == (CatState.CRITICAL, False)
    assert sm.handle_event({"type": "ping"}) == (CatState.CRITICAL, False)

    # Decorative / simulated / preview events must not overwrite state
    assert sm.handle_event({"type": "preview", "cat_state": "healthy", "title": "Fake"}) == (
        CatState.CRITICAL,
        False,
    )
    assert sm.handle_event(
        {"type": "notification", "cat_state": "healthy", "decorative": True, "title": "Demo"}
    ) == (CatState.CRITICAL, False)
    assert sm.handle_event(
        {"type": "notification", "cat_state": "healthy", "source": "simulated", "title": "Sim"}
    ) == (CatState.CRITICAL, False)

    # Stale handshake frame must not clobber authoritative CRITICAL state
    assert sm.handle_event({"type": "connected", "cat_state": "healthy"}) == (
        CatState.CRITICAL,
        False,
    )

    # Real offline transition updates both online and state
    assert sm.set_online(False) == CatState.OFFLINE
    assert sm.online is False


def test_urgent_notification_clears_decorative_preview():
    sm = CatStateMachine(state=CatState.HEALTHY)
    sm.set_activity("sleeping")
    assert sm.activity == CatActivity.SLEEPING

    state, notify = sm.handle_event(
        {
            "type": "notification",
            "category": "incident",
            "severity": "critical",
            "cat_state": "critical",
            "title": "Error rate spike",
            "link": "/projects/p1/incidents",
        }
    )
    assert state == CatState.CRITICAL
    assert notify is True
    assert sm.preview_activity is None
    assert sm.activity == CatActivity.ALERT
    assert sm.last_link == "/projects/p1/incidents"


def test_pause_resume_dragging_and_event_filters():
    sm = CatStateMachine(state=CatState.HEALTHY, event_filters={"incident", "approval"})
    assert sm.interaction_state == InteractionState.NORMAL

    assert sm.set_paused(True) == InteractionState.PAUSED
    assert sm.paused is True
    assert sm.should_notify({"category": "incident", "title": "Alert"}) is False

    # Dragging while paused must keep notifications paused afterwards
    assert sm.set_dragging(True) == InteractionState.DRAGGING
    assert sm.paused is True
    assert sm.set_dragging(False) == InteractionState.PAUSED
    assert sm.should_notify({"category": "incident", "title": "Alert"}) is False

    assert sm.set_paused(False) == InteractionState.NORMAL
    assert sm.should_notify({"category": "INCIDENT", "title": "Alert"}) is True
    assert sm.should_notify({"category": "cost", "title": "Spend"}) is False

    # Empty filter set must suppress categorized notifications (regression test)
    sm.event_filters = set()
    assert sm.should_notify({"category": "incident", "title": "Alert"}) is False
    assert sm.should_notify({"type": "notification", "title": "Generic"}) is False


def test_resolve_animation_pose():
    assert resolve_animation_pose(CatActivity.IDLE, tick=0, blink_tick=10) == "idle"
    assert resolve_animation_pose(CatActivity.IDLE, tick=0, blink_tick=68) == "blink"
    assert (
        resolve_animation_pose(CatActivity.IDLE, tick=0, blink_tick=68, reduced_motion=True)
        == "idle"
    )
    assert resolve_animation_pose(CatActivity.ALERT, 0, 0) == "alert"
    assert resolve_animation_pose(CatActivity.WALKING, tick=8, blink_tick=0) == "running"
    assert resolve_animation_pose(CatActivity.CELEBRATING, tick=6, blink_tick=0) == "happy"


def test_desktop_client_url_redaction_and_parsing():
    token = "cat_secret_token+with/chars"
    client = SentinelDesktopClient(
        api_url="https://sentinel.example.com/api/",
        device_token=token,
        on_event=lambda _ev: None,
        on_connection_change=lambda _ok: None,
    )
    ws_url = client.ws_url()
    assert ws_url.startswith("wss://sentinel.example.com/api/ws/notifications?token=")
    assert "cat_secret_token%2Bwith%2Fchars" in ws_url
    assert token not in repr(client)

    assert client._parse_ws_message(json.dumps({"type": "pong"})) is None
    assert client._parse_ws_message(json.dumps({"type": "ping"})) is None
    assert client._parse_ws_message("not-json") is None
    assert client._parse_ws_message(json.dumps(["unexpected", "list"])) is None
    parsed = client._parse_ws_message(json.dumps({"type": "notification", "cat_state": "warning"}))
    assert parsed == {"type": "notification", "cat_state": "warning"}


def test_desktop_client_reconnects_after_disconnect():
    events: list[dict] = []
    conns: list[bool] = []
    attempts = {"count": 0}

    client = SentinelDesktopClient(
        api_url="http://localhost:8000",
        device_token="cat_test_token",
        on_event=events.append,
        on_connection_change=conns.append,
        initial_backoff=0.05,
        max_backoff=0.1,
    )

    class _FakeWS:
        def __init__(self, messages: list[str], fail_after: bool = False):
            self._messages = list(messages)
            self._fail_after = fail_after

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def recv(self):
            if self._messages:
                return self._messages.pop(0)
            if self._fail_after:
                raise ConnectionError("socket dropped")
            client._stop.set()
            return json.dumps({"type": "pong"})

        async def send(self, _data: str):
            return None

    def fake_connect(_url, **_kwargs):
        attempts["count"] += 1
        if attempts["count"] == 1:
            return _FakeWS(
                [json.dumps({"type": "pong"}), json.dumps({"type": "notification", "cat_state": "warning", "title": "Heads up"})],
                fail_after=True,
            )
        return _FakeWS(
            [json.dumps({"type": "notification", "cat_state": "success", "title": "Recovered"})],
            fail_after=False,
        )

    fake_websockets = SimpleNamespace(connect=fake_connect)

    with (
        patch.object(
            client,
            "fetch_state",
            return_value={
                "cat_state": "healthy",
                "open_incidents": 0,
                "projects": 1,
                "event_filters": ["incident"],
            },
        ),
        patch.dict("sys.modules", {"websockets": fake_websockets}),
    ):
        asyncio.run(client._ws_forever())

    assert attempts["count"] == 2
    assert False in conns
    assert True in conns
    assert all(ev.get("type") != "pong" for ev in events)
    assert any(ev.get("type") == "state" and ev.get("event_filters") == ["incident"] for ev in events)
    assert any(ev.get("title") == "Heads up" for ev in events)
    assert any(ev.get("title") == "Recovered" for ev in events)


def test_notification_hub_empty_event_filters_suppresses_push():
    hub = NotificationHub()

    class _FakeWebSocket:
        def __init__(self) -> None:
            self.accepted = False
            self.sent: list[dict] = []

        async def accept(self) -> None:
            self.accepted = True

        async def send_json(self, message: dict) -> None:
            self.sent.append(message)

    ws_empty = _FakeWebSocket()
    ws_incident = _FakeWebSocket()

    async def _run() -> None:
        await hub.connect("org1", ws_empty, device_meta={"enabled": True, "paused": False, "event_filters": []})
        await hub.connect(
            "org1",
            ws_incident,
            device_meta={"enabled": True, "paused": False, "event_filters": ["incident"]},
        )
        sent = await hub.broadcast("org1", {"type": "notification", "category": "incident", "title": "Boom"})
        assert sent == 1

    asyncio.run(_run())
    assert ws_empty.sent == []
    assert len(ws_incident.sent) == 1


def test_desktop_state_and_ws_connected_report_real_health(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "cat@acme.io", "password": "StrongPassword!123", "full_name": "Cat", "org_name": "Cat Org"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # No project yet -> idle
    pair = client.post(
        "/api/v1/desktop/pair",
        headers=headers,
        json={"device_name": "Test Desk", "event_filters": ["incident"]},
    )
    assert pair.status_code == 201
    device_token = pair.json()["pairing_token"]

    st = client.get("/api/v1/desktop/state", headers={"X-Sentinel-Device-Token": device_token})
    assert st.status_code == 200
    body = st.json()
    assert body["cat_state"] == "idle"
    assert body["event_filters"] == ["incident"]

    with client.websocket_connect(f"/ws/notifications?token={device_token}") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "connected"
        assert hello["cat_state"] == "idle"
        assert hello["open_incidents"] == 0
        ws.send_text("ping")
        assert ws.receive_json() == {"type": "pong"}

    # Create a project -> healthy
    proj = client.post("/api/v1/projects", headers=headers, json={"name": "Demo"}).json()
    assert proj["id"]
    with client.websocket_connect(f"/ws/notifications?token={device_token}") as ws:
        hello = ws.receive_json()
        assert hello["cat_state"] == "healthy"

    # Insert an open critical incident -> both REST state and WS handshake report critical
    from packages.core.db import db_session
    from packages.core.models import Incident

    with db_session() as db:
        db.add(
            Incident(
                org_id=proj["org_id"],
                project_id=proj["id"],
                severity="critical",
                status="open",
                title="Synthetic spike",
                description="High error rate",
            )
        )
        db.commit()

    st_crit = client.get("/api/v1/desktop/state", headers={"X-Sentinel-Device-Token": device_token})
    assert st_crit.status_code == 200
    assert st_crit.json()["cat_state"] == "critical"
    assert st_crit.json()["open_incidents"] == 1
    with client.websocket_connect(f"/ws/notifications?token={device_token}") as ws:
        hello = ws.receive_json()
        assert hello["cat_state"] == "critical"
        assert hello["open_incidents"] == 1


def test_qt_widgets_and_sprites_load_offscreen(monkeypatch):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtWidgets import QApplication

    from desktop.companion import main as companion_main
    from desktop.companion.cat_widget import FloatingCatWidget
    from desktop.companion.companion_window import SentinelCompanionWindow
    from desktop.companion.sprite_renderer import SpriteRenderer
    from desktop.companion.world_widget import SentinelWorldWidget

    assert callable(companion_main.main)
    assert callable(companion_main._make_tray_icon)

    app = QApplication.instance() or QApplication([])
    assert app is not None

    renderer = SpriteRenderer()
    for cid in ("sentinel", "nova", "pixel", "luna", "byte"):
        assert renderer.has_sprite(cid)
        assert renderer.frame_size(cid) == (128, 128)
        frame = renderer.frame_pixmap(cid, "idle", size=64)
        assert frame is not None and frame.width() == 64 and frame.height() == 64
        portrait = renderer.portrait_pixmap(cid, size=64)
        assert portrait is not None and portrait.width() == 64 and portrait.height() == 64

    machine = CatStateMachine(state=CatState.HEALTHY)
    floating = FloatingCatWidget(machine, renderer=renderer)
    world = SentinelWorldWidget(machine, renderer=renderer)
    window = SentinelCompanionWindow(
        machine,
        api_url="http://localhost:8000",
        dashboard_url="http://localhost:3000",
        renderer=renderer,
    )

    floating.refresh()
    world.repaint()
    window.refresh_ui()
    floating.set_always_on_top(False)
    assert floating.always_on_top is False

    # Close cleanly so timers stop
    floating._timer.stop()
    world._timer.stop()
    window._refresh_timer.stop()
    window.close()
    world.close()
    floating.close()
