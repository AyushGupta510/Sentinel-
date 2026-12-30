from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from starlette.websockets import WebSocketDisconnect

from packages.core.db import _ensure_additive_columns, db_session
from packages.core.models import (
    DesktopDevice,
    DesktopPairingSession,
    EvalRun,
    Incident,
    InvestigationRun,
    ModelRecommendation,
    Notification,
    VerificationRecord,
    WorkloadProfile,
)
from packages.core.security import hash_api_key
from services.notifications.hub import NotificationHub, create_notification, notification_to_payload


def _recv_until_type(ws, expected_type: str, max_skip: int = 10) -> dict:
    for _ in range(max_skip):
        msg = ws.receive_json()
        if msg.get("type") == expected_type:
            return msg
    raise AssertionError(f"Did not receive WS message of type {expected_type!r}")


def _register_and_create_project(client, email: str, org_name: str, project_name: str):
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!123",
            "full_name": "Sync Tester",
            "org_name": org_name,
        },
    )
    assert r.status_code == 201, r.text
    auth = r.json()
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    p = client.post("/api/v1/projects", headers=headers, json={"name": project_name})
    assert p.status_code == 201, p.text
    return headers, p.json(), auth


def test_desktop_pairing_sync_end_to_end(client):
    # 1. Sign in & create project
    headers, project, auth = _register_and_create_project(
        client, "pair@acme.io", "Pair Org", "Checkout AI"
    )
    access_token = auth["access_token"]
    org_id = project["org_id"]
    pid = project["id"]

    # 2. Start pairing session -> SNT-XXXX-XXXX, stored hashed only
    start = client.post(
        "/api/v1/desktop/pair/start",
        headers=headers,
        json={
            "device_name": "Work Laptop",
            "org_id": org_id,
            "event_filters": ["incident", "cost", "approval", "verification"],
            "expires_in_days": 30,
        },
    )
    assert start.status_code == 201, start.text
    start_body = start.json()
    code = start_body["pairing_code"]
    assert code.startswith("SNT-") and len(code) == 13
    assert start_body["org_id"] == org_id
    assert start_body["device_name"] == "Work Laptop"

    with db_session() as db:
        sess = db.query(DesktopPairingSession).filter_by(code_hash=hash_api_key(code)).one()
        assert sess.code_hash != code
        assert sess.used_at is None

    # Invalid / malformed codes rejected
    assert (
        client.post("/api/v1/desktop/pair/claim", json={"pairing_code": "bad"}).status_code
        in (400, 401, 422)
    )
    assert (
        client.post("/api/v1/desktop/pair/claim", json={"pairing_code": "SNT-ZZZZ-ZZZZ"}).status_code
        in (400, 401)
    )

    # 3. Claim pairing code -> device token & metadata
    claim = client.post(
        "/api/v1/desktop/pair/claim",
        json={"pairing_code": code, "device_name": "Work Laptop Pro", "platform": "linux"},
    )
    assert claim.status_code == 201, claim.text
    claim_body = claim.json()
    device_id = claim_body["device_id"]
    device_token = claim_body["pairing_token"]
    assert device_token.startswith("cat_")
    assert claim_body["device_name"] == "Work Laptop Pro"
    assert claim_body["enabled"] is True
    assert claim_body["paused"] is False
    assert claim_body["expires_at"]
    assert claim_body["api_url"]
    assert claim_body["dashboard_url"]

    # Reuse rejected
    assert (
        client.post("/api/v1/desktop/pair/claim", json={"pairing_code": code}).status_code
        in (400, 401)
    )

    # Expired pairing code rejected
    exp_start = client.post(
        "/api/v1/desktop/pair/start",
        headers=headers,
        json={"device_name": "Expired Attempt"},
    ).json()
    with db_session() as db:
        s_exp = (
            db.query(DesktopPairingSession)
            .filter_by(code_hash=hash_api_key(exp_start["pairing_code"]))
            .one()
        )
        s_exp.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    assert (
        client.post(
            "/api/v1/desktop/pair/claim",
            json={"pairing_code": exp_start["pairing_code"]},
        ).status_code
        in (400, 401)
    )

    # Legacy pair endpoint still works and sets expires_at + platform
    legacy = client.post("/api/v1/desktop/pair", headers=headers, json={"device_name": "Legacy Box"})
    assert legacy.status_code == 201
    assert legacy.json()["pairing_token"].startswith("cat_")
    assert legacy.json()["expires_at"]

    # 4. Device list shows offline initially and never exposes tokens
    devices = client.get("/api/v1/desktop/devices", headers=headers)
    assert devices.status_code == 200
    dev_map = {d["id"]: d for d in devices.json()}
    assert device_id in dev_map
    assert dev_map[device_id]["online"] is False
    assert dev_map[device_id]["platform"] == "linux"
    assert "pairing_token" not in dev_map[device_id]
    assert "token_hash" not in dev_map[device_id]

    dev_headers = {"X-Sentinel-Device-Token": device_token}
    api_key = client.post(
        f"/api/v1/projects/{pid}/api-keys",
        headers=headers,
        json={"name": "ingest-key"},
    ).json()["api_key"]

    # 5. Connect both web JWT WS and desktop device WS -> online true
    with (
        client.websocket_connect(f"/ws/notifications?token={access_token}") as web_ws,
        client.websocket_connect(f"/ws/notifications?token={device_token}") as desk_ws,
    ):
        web_hello = web_ws.receive_json()
        desk_hello = desk_ws.receive_json()
        assert web_hello["type"] == "connected"
        assert desk_hello["type"] == "connected"

        online_list = client.get("/api/v1/desktop/devices", headers=headers).json()
        assert any(d["id"] == device_id and d["online"] is True for d in online_list)

        # 6. Trigger real alert via telemetry ingestion -> both WS receive it
        now = datetime.now(UTC)
        events = [
            {
                "timestamp": (now - timedelta(seconds=60 - i * 5)).isoformat(),
                "feature": "checkout",
                "provider": "openai",
                "model": "gpt-4o-mini",
                "input_tokens": 500,
                "output_tokens": 120,
                "latency_ms": 3800,
                "status": "error" if i < 5 else "ok",
                "error_type": "Timeout" if i < 5 else "",
                "http_status": 504 if i < 5 else 200,
            }
            for i in range(8)
        ]
        ing = client.post(
            "/api/v1/ingest/events",
            headers={"X-Sentinel-API-Key": api_key},
            json={"events": events},
        )
        assert ing.status_code == 202
        assert len(ing.json()["new_incidents"]) >= 1

        web_alert = web_ws.receive_json()
        desk_alert = desk_ws.receive_json()
        assert web_alert["type"] == "notification"
        assert desk_alert["type"] == "notification"
        assert web_alert["id"] == desk_alert["id"]
        assert web_alert["acknowledged_at"] is None
        alert_id = web_alert["id"]

        # 7. Acknowledge from desktop -> synced to both web & desktop WS
        ack_desk = client.post(
            f"/api/v1/desktop/notifications/{alert_id}/acknowledge",
            headers=dev_headers,
        )
        assert ack_desk.status_code == 200
        ack_body = ack_desk.json()
        assert ack_body["id"] == alert_id
        assert ack_body["acknowledged_by_type"] == "desktop"
        assert ack_body["already_acknowledged"] is False

        web_ack_msg = _recv_until_type(web_ws, "notification_ack")
        desk_ack_msg = _recv_until_type(desk_ws, "notification_ack")
        assert web_ack_msg["id"] == alert_id
        assert desk_ack_msg["id"] == alert_id
        assert web_ack_msg["acknowledged_by_type"] == "desktop"
        assert desk_ack_msg["acknowledged_by_type"] == "desktop"

        # Duplicate ack is idempotent
        ack_again = client.post(
            f"/api/v1/desktop/notifications/{alert_id}/acknowledge",
            headers=dev_headers,
        )
        assert ack_again.status_code == 200
        assert ack_again.json()["already_acknowledged"] is True

        # 8. Second notification acknowledged from web -> synced to both
        with db_session() as db:
            note2 = create_notification(
                db,
                org_id=org_id,
                project_id=pid,
                severity="warning",
                category="cost",
                title="Cost spike detected",
                body="Estimated spend jumped 40%",
            )
            note2_id = note2.id

        ack_web = client.post(
            f"/api/v1/notifications/{note2_id}/acknowledge",
            headers=headers,
        )
        assert ack_web.status_code == 200
        assert ack_web.json()["acknowledged_by_type"] == "user"
        assert ack_web.json()["already_acknowledged"] is False

        web_ack2 = _recv_until_type(web_ws, "notification_ack")
        desk_ack2 = _recv_until_type(desk_ws, "notification_ack")
        assert web_ack2["id"] == note2_id
        assert desk_ack2["id"] == note2_id
        assert desk_ack2["acknowledged_by_type"] == "user"

        # 9. Pause/filter sync via PATCH /devices/{id} and PATCH /desktop/me
        patch_web = client.patch(
            f"/api/v1/desktop/devices/{device_id}",
            headers=headers,
            json={"paused": True, "event_filters": ["incident"]},
        )
        assert patch_web.status_code == 200
        assert patch_web.json()["paused"] is True
        assert patch_web.json()["event_filters"] == ["incident"]

        du_web = _recv_until_type(web_ws, "device_updated")
        du_desk = _recv_until_type(desk_ws, "device_updated")
        assert du_web["paused"] is True
        assert du_desk["event_filters"] == ["incident"]

        patch_self = client.patch(
            "/api/v1/desktop/me",
            headers=dev_headers,
            json={"paused": False, "event_filters": ["incident", "verification"]},
        )
        assert patch_self.status_code == 200
        du_web2 = _recv_until_type(web_ws, "device_updated")
        du_desk2 = _recv_until_type(desk_ws, "device_updated")
        assert du_web2["paused"] is False
        assert du_desk2["event_filters"] == ["incident", "verification"]

    # 10. Historical recovery without duplication + backwards-compatible web list
    hist_desk = client.get(
        "/api/v1/desktop/notifications?limit=30&offset=0",
        headers=dev_headers,
    )
    assert hist_desk.status_code == 200
    hist_body = hist_desk.json()
    assert hist_body["total"] >= 2
    assert hist_body["has_more"] is False
    ids = [item["id"] for item in hist_body["items"]]
    assert len(ids) == len(set(ids))
    assert alert_id in ids and note2_id in ids

    hist_page1 = client.get(
        "/api/v1/desktop/notifications?limit=1&offset=0",
        headers=dev_headers,
    ).json()
    assert len(hist_page1["items"]) == 1
    assert hist_page1["has_more"] is True

    hist_unack = client.get(
        "/api/v1/desktop/notifications?acknowledged=false",
        headers=dev_headers,
    ).json()
    assert all(i["acknowledged_at"] is None for i in hist_unack["items"])
    unack_ids = {i["id"] for i in hist_unack["items"]}
    assert alert_id not in unack_ids and note2_id not in unack_ids

    hist_web = client.get(
        "/api/v1/notifications?limit=50&offset=0&acknowledged=true",
        headers=headers,
    )
    assert hist_web.status_code == 200
    web_items = hist_web.json()
    assert isinstance(web_items, list)
    assert any(i["id"] == alert_id and i["acknowledged_by_type"] == "desktop" for i in web_items)
    assert any(i["id"] == note2_id and i["acknowledged_by_type"] == "user" for i in web_items)

    # 11. Desktop state includes new fields
    st = client.get("/api/v1/desktop/state", headers=dev_headers)
    assert st.status_code == 200
    st_body = st.json()
    assert st_body["device_id"] == device_id
    assert st_body["device_name"] == "Work Laptop Pro"
    assert "unacknowledged_count" in st_body
    assert st_body["expires_at"]
    assert st_body["updated_at"]

    # 12. Grounded /desktop/summary & /desktop/ask (no fabricated LLM text)
    summary_empty = client.get("/api/v1/desktop/summary", headers=dev_headers).json()
    assert summary_empty["source"] in ("sentinel_live_state", "existing_investigation")
    assert summary_empty["projects"] == 1
    assert summary_empty["links"]
    assert summary_empty["generated_at"]

    ask_unmatched = client.post(
        "/api/v1/desktop/ask",
        headers=dev_headers,
        json={"question": "Write me a poem about clouds"},
    ).json()
    assert ask_unmatched["source"] == "dashboard_redirect"
    assert "no generative ai" in ask_unmatched["answer"].lower()

    # Seed real InvestigationRun, VerificationRecord, and ModelRecommendation rows
    with db_session() as db:
        inc = db.query(Incident).filter_by(org_id=org_id).first()
        assert inc is not None
        inv = InvestigationRun(
            org_id=org_id,
            project_id=pid,
            incident_id=inc.id,
            thread_id="thread-sync-test",
            status="completed",
            hypotheses=[{"summary": "Upstream 504 timeout spike on checkout endpoint"}],
            proposed_action={"action_type": "rollback_model"},
        )
        db.add(inv)
        db.add(
            VerificationRecord(
                org_id=org_id,
                project_id=pid,
                incident_id=inc.id,
                verdict="improved",
                summary="Error rate dropped from 62% to 1%",
            )
        )
        wp = WorkloadProfile(
            org_id=org_id,
            project_id=pid,
            name="Checkout Support",
            task_type="customer_support",
        )
        db.add(wp)
        db.flush()
        eval_run = EvalRun(
            org_id=org_id,
            project_id=pid,
            workload_profile_id=wp.id,
            status="completed",
        )
        db.add(eval_run)
        db.flush()
        db.add(
            ModelRecommendation(
                org_id=org_id,
                project_id=pid,
                eval_run_id=eval_run.id,
                tier="lowest_cost",
                provider="google",
                model_id="gemini-2.0-flash",
                rationale="Lower latency and cost",
                status="proposed",
            )
        )
        db.commit()

    ask_inc = client.post(
        "/api/v1/desktop/ask",
        headers=dev_headers,
        json={"question": "Why did the incident happen?"},
    ).json()
    assert ask_inc["source"] == "existing_investigation"
    assert "Upstream 504 timeout spike" in ask_inc["answer"]

    ask_ver = client.post(
        "/api/v1/desktop/ask",
        headers=dev_headers,
        json={"question": "Did the fix verify?"},
    ).json()
    assert ask_ver["source"] == "existing_investigation"
    assert "improved" in ask_ver["answer"]

    ask_model = client.post(
        "/api/v1/desktop/ask",
        headers=dev_headers,
        json={"question": "Is there a cheaper model recommendation?"},
    ).json()
    assert ask_model["source"] == "existing_investigation"
    assert "gemini-2.0-flash" in ask_model["answer"]

    # 13. Revoke disconnects live WS & rejects REST/WS
    with client.websocket_connect(f"/ws/notifications?token={device_token}") as ws_rev:
        assert ws_rev.receive_json()["type"] == "connected"
        rev = client.patch(
            f"/api/v1/desktop/devices/{device_id}",
            headers=headers,
            json={"enabled": False},
        )
        assert rev.status_code == 200
        assert rev.json()["enabled"] is False
        assert rev.json()["online"] is False
        # Receive device_updated then disconnect
        msg = ws_rev.receive_json()
        assert msg["type"] == "device_updated" and msg["enabled"] is False
        with pytest.raises(WebSocketDisconnect):
            ws_rev.receive_json()

    assert client.get("/api/v1/desktop/state", headers=dev_headers).status_code == 401
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/notifications?token={device_token}") as ws_bad:
            ws_bad.receive_json()

    # 14. Expired device token rejected on REST (401) and WS (4401)
    with db_session() as db:
        leg_dev = db.query(DesktopDevice).filter_by(id=legacy.json()["device_id"]).one()
        leg_dev.token_expires_at = datetime.now(UTC) - timedelta(seconds=5)
        db.commit()
    leg_headers = {"X-Sentinel-Device-Token": legacy.json()["pairing_token"]}
    assert client.get("/api/v1/desktop/state", headers=leg_headers).status_code == 401
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/notifications?token={legacy.json()['pairing_token']}") as ws_exp:
            ws_exp.receive_json()

    # 15. DELETE removes device cleanly (204)
    del_res = client.delete(f"/api/v1/desktop/devices/{device_id}", headers=headers)
    assert del_res.status_code == 204
    assert all(d["id"] != device_id for d in client.get("/api/v1/desktop/devices", headers=headers).json())


def test_hub_device_tracking_and_payload_fields():
    local_hub = NotificationHub()

    class _WS:
        def __init__(self) -> None:
            self.sent: list[dict] = []
            self.closed_code: int | None = None

        async def accept(self) -> None:
            pass

        async def send_json(self, message: dict) -> None:
            self.sent.append(message)

        async def close(self, code: int = 1000) -> None:
            self.closed_code = code

    ws = _WS()

    async def _run() -> None:
        await local_hub.connect(
            "org-x",
            ws,
            device_meta={"device_id": "dev-1", "enabled": True, "paused": False, "event_filters": ["incident"]},
        )
        assert local_hub.is_device_online("dev-1") is True
        assert local_hub.is_device_online("dev-missing") is False

        # Pause suppresses notifications, but ack still delivered
        local_hub.update_device_meta("dev-1", paused=True)
        assert await local_hub.broadcast("org-x", {"type": "notification", "category": "incident"}) == 0
        assert await local_hub.broadcast("org-x", {"type": "notification_ack", "id": "n1"}) == 1

        closed = await local_hub.disconnect_device("dev-1", code=4401)
        assert closed == 1
        assert ws.closed_code == 4401
        assert local_hub.is_device_online("dev-1") is False

    asyncio.run(_run())

    note = Notification(
        id="n-123",
        org_id="org-x",
        project_id="p-1",
        severity="warning",
        category="incident",
        title="Test",
        body="Body",
        cat_state="warning",
        acknowledged_at=datetime(2026, 1, 1, tzinfo=UTC),
        acknowledged_by_type="desktop",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    payload = notification_to_payload(note)
    assert payload["acknowledged_at"] == "2026-01-01T00:00:00+00:00"
    assert payload["acknowledged_by_type"] == "desktop"


def test_additive_sqlite_migration_preserves_existing_rows(tmp_path: Path):
    db_file = tmp_path / "legacy.db"
    eng = create_engine(f"sqlite:///{db_file}")
    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE notifications ("
                "id VARCHAR(36) PRIMARY KEY, org_id VARCHAR(36), severity VARCHAR(16), "
                "category VARCHAR(48), title VARCHAR(255), body TEXT, link VARCHAR(255), "
                "cat_state VARCHAR(32), read_at DATETIME, created_at DATETIME)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO notifications (id, org_id, severity, category, title, body, link, cat_state) "
                "VALUES ('old-1', 'org-1', 'info', 'system', 'Legacy', '', '', 'idle')"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE desktop_devices ("
                "id VARCHAR(36) PRIMARY KEY, org_id VARCHAR(36), user_id VARCHAR(36), "
                "device_name VARCHAR(120), token_hash VARCHAR(64), enabled BOOLEAN, "
                "paused BOOLEAN, event_filters JSON, last_seen_at DATETIME, created_at DATETIME)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO desktop_devices (id, org_id, user_id, device_name, token_hash, enabled, paused, event_filters) "
                "VALUES ('dev-old', 'org-1', 'u-1', 'Old PC', 'abc', 1, 0, '[]')"
            )
        )

    _ensure_additive_columns(eng)

    insp = inspect(eng)
    notif_cols = {c["name"] for c in insp.get_columns("notifications")}
    dev_cols = {c["name"] for c in insp.get_columns("desktop_devices")}
    assert {"acknowledged_at", "acknowledged_by_type"}.issubset(notif_cols)
    assert {"platform", "token_expires_at", "revoked_at"}.issubset(dev_cols)

    with eng.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM notifications WHERE id='old-1'")).scalar() == 1
        assert conn.execute(text("SELECT platform FROM desktop_devices WHERE id='dev-old'")).scalar() == "unknown"
    eng.dispose()
