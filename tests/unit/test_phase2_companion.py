from __future__ import annotations

from pathlib import Path

import pytest

from desktop.companion.animation_controller import AnimationController
from desktop.companion.desktop_controller import (
    DragController,
    RectBox,
    clamp_to_bounds,
    compute_bubble_position,
    compute_panel_position,
    select_screen_bounds,
)
from desktop.companion.notification_controller import NotificationPresentationController
from desktop.companion.settings import CompanionSettings, SettingsStore
from desktop.companion.state_machine import CatActivity, CatState, CatStateMachine


def test_settings_persistence_and_corruption_fallback(tmp_path: Path):
    cfg = tmp_path / "companion.json"
    store = SettingsStore(cfg)

    defaults = store.load()
    assert defaults.active_character == "sentinel"
    assert defaults.sprite_scale == 4
    assert defaults.always_on_top is True
    assert defaults.quiet_mode is False

    saved = CompanionSettings(
        pos_x=1420,
        pos_y=780,
        always_on_top=False,
        quiet_mode=True,
        allow_critical_in_quiet=True,
        reduced_motion=True,
        active_character="nova",
        event_filters=["incident", "approval"],
        sprite_scale=99,  # clamps to 6
    )
    assert store.save(saved) is True
    raw_text = cfg.read_text(encoding="utf-8")
    assert "token" not in raw_text.lower()

    reloaded = store.load()
    assert reloaded.pos_x == 1420
    assert reloaded.pos_y == 780
    assert reloaded.always_on_top is False
    assert reloaded.quiet_mode is True
    assert reloaded.reduced_motion is True
    assert reloaded.active_character == "nova"
    assert reloaded.event_filters == ["approval", "incident"]
    assert reloaded.sprite_scale == 6
    assert reloaded.sprite_pixel_size == 192

    # Corrupted file gracefully falls back to defaults
    cfg.write_text("{bad json", encoding="utf-8")
    assert store.load().active_character == "sentinel"


def test_multi_monitor_geometry_and_drag_controller():
    scr1 = RectBox(0, 0, 1920, 1080)
    scr2 = RectBox(1920, 0, 1920, 1080)
    assert select_screen_bounds([scr1, scr2], 2100, 300) == scr2
    assert select_screen_bounds([scr1, scr2], -500, 300) == scr1

    # Clamps off-screen coords cleanly
    cx, cy = clamp_to_bounds(5000, -100, 144, 144, scr1, margin=10)
    assert cx == 1920 - 144 - 10
    assert cy == 10

    # Bubble positioned above cat when room exists (never covering cat)
    cat = RectBox(1700, 880, 144, 144)
    bx, by, side, off = compute_bubble_position(cat, 260, 110, scr1)
    assert side == "bottom"
    assert by + 110 <= cat.top + 4
    assert 20 <= off <= 240
    assert scr1.left <= bx <= scr1.right - 260

    # Bubble positioned below cat when cat is at very top
    top_cat = RectBox(800, 10, 144, 144)
    _bx2, by2, side2, _off2 = compute_bubble_position(top_cat, 260, 110, scr1)
    assert side2 == "top"
    assert by2 >= top_cat.bottom

    # Panel positioned left of cat on right half of screen
    px, py = compute_panel_position(cat, 330, 448, scr1)
    assert px + 330 <= cat.left
    assert py >= 12

    # Drag vs click disambiguation
    drag = DragController(drag_threshold=5)
    drag.begin(100, 100, 50, 50)
    is_drag, _tx, _ty, _dx = drag.update(102, 101)
    assert is_drag is False
    assert drag.end() == (True, False)  # crisp click

    drag.begin(100, 100, 50, 50)
    is_drag, tx, ty, dx = drag.update(120, 100)
    assert is_drag is True
    assert (tx, ty) == (70, 50)
    assert dx == 20
    assert drag.end() == (False, True)  # drag does not trigger click


def test_animation_controller_priority_and_expressions():
    now = {"t": 100.0}
    sm = CatStateMachine(state=CatState.IDLE)
    ctrl = AnimationController(sm, seed=42, clock=lambda: now["t"])

    # Ambient idle starts calm; blink fires on schedule
    f0 = ctrl.step()
    assert f0.behavior == "idle"
    assert f0.pose == CatActivity.IDLE.value

    now["t"] += 6.0
    f_blink = ctrl.step()
    assert f_blink.pose == CatActivity.BLINK.value

    # Walking triggers on movement and faces drag direction
    ctrl.notify_movement(-10, hold_seconds=0.5)
    f_walk = ctrl.step()
    assert f_walk.behavior == "walking"
    assert f_walk.flip_x is True

    # Thinking overrides idle/walking during user request
    now["t"] += 1.0
    ctrl.set_thinking_request(True)
    f_think = ctrl.step()
    assert f_think.behavior == "thinking"
    assert f_think.pose in (CatActivity.THINKING.value, CatActivity.INVESTIGATING.value)
    ctrl.set_thinking_request(False)

    # Working reflects backend agent task
    sm.transition(CatState.WORKING)
    f_work = ctrl.step()
    assert f_work.behavior == "working"
    assert f_work.pose == CatActivity.WORKING.value

    # Quiet mode puts companion to sleep
    sm.transition(CatState.HEALTHY)
    sm.set_quiet_mode(True, allow_critical=True)
    f_sleep = ctrl.step()
    assert f_sleep.behavior == "sleeping"
    assert f_sleep.pose == CatActivity.SLEEPING.value

    # Critical alert overrides quiet mode, walking, and thinking!
    sm.transition(CatState.CRITICAL)
    ctrl.set_thinking_request(True)
    ctrl.notify_movement(-5)
    f_crit = ctrl.step()
    assert f_crit.behavior == "alert"
    assert f_crit.pose == CatActivity.ALERT.value
    ctrl.set_thinking_request(False)

    # Offline (disconnected) shows concerned sad pose outside quiet mode once drag settles
    now["t"] += 1.0
    sm.set_quiet_mode(False)
    sm.set_online(False)
    f_off = ctrl.step()
    assert f_off.behavior == "disconnected"
    assert f_off.pose == CatActivity.SAD.value

    # Success triggers celebration burst
    sm.online = True
    sm.transition(CatState.SUCCESS)
    f_ok = ctrl.step()
    assert f_ok.behavior == "celebrating"
    assert f_ok.pose in (CatActivity.CELEBRATING.value, CatActivity.HAPPY.value)


def test_notification_controller_queue_dedup_critical_and_quiet_mode():
    now = {"t": 10.0}
    nc = NotificationPresentationController(dedup_window_seconds=60.0, clock=lambda: now["t"])

    # Info event shows immediately
    b1 = nc.ingest_event(
        {"id": "n1", "severity": "info", "category": "system", "title": "System healthy"},
        should_present=True,
    )
    assert b1 is not None and b1.title == "System healthy"
    assert b1.persistent is False

    # Duplicate event id is suppressed
    assert (
        nc.ingest_event(
            {"id": "n1", "severity": "info", "category": "system", "title": "System healthy"},
            should_present=True,
        )
        is None
    )

    # Critical alert preempts active info bubble and persists!
    b_crit = nc.ingest_event(
        {
            "id": "c1",
            "severity": "critical",
            "category": "incident",
            "title": "Error rate spike",
            "body": "Project crossed threshold",
            "link": "/projects/p1/incidents",
            "cat_state": "critical",
        },
        should_present=True,
    )
    assert b_crit is not None and b_crit.persistent is True
    assert nc.active is b_crit
    assert nc.queue_size == 1  # displaced info item kept queued

    # Auto-dismiss must NOT dismiss critical alert
    assert nc.dismiss_current(user_initiated=False) is b_crit
    assert nc.active is b_crit

    # Incoming lower-priority warning queues behind critical alert
    assert (
        nc.ingest_event(
            {"id": "w1", "severity": "warning", "category": "cost", "title": "Cost spike"},
            should_present=True,
        )
        is None
    )
    assert nc.queue_size == 2

    # User acknowledge advances to higher-priority queued warning first
    nxt = nc.dismiss_current(user_initiated=True)
    assert nxt is not None and nxt.event_id == "w1"

    # Clear remaining queue
    nc.dismiss_current(user_initiated=True)
    nc.dismiss_current(user_initiated=True)
    assert nc.active is None

    # Quiet mode suppresses non-essential bubbles (still recorded in history), allows critical
    nc.set_quiet_mode(True, allow_critical=True)
    assert (
        nc.ingest_event(
            {"id": "i2", "severity": "info", "category": "system", "title": "Quiet info"},
            should_present=True,
        )
        is None
    )
    assert any(h.event_id == "i2" for h in nc.history)

    c2 = nc.ingest_event(
        {"id": "c2", "severity": "critical", "category": "incident", "title": "Critical in quiet"},
        should_present=True,
    )
    assert c2 is not None and c2.persistent is True

    # Disconnecting notifies once (no spam on repeated offline ticks) and restoring announces once
    nc.set_quiet_mode(False)
    nc.dismiss_current(user_initiated=True)
    conn_off = nc.notify_connection_change(False)
    assert conn_off is not None and conn_off.title == "Disconnected from Sentinel"
    assert nc.notify_connection_change(False) is None
    conn_on = nc.notify_connection_change(True)
    assert conn_on is not None and conn_on.title == "Connected to Sentinel"


def test_phase2_qt_companion_flow_offscreen(monkeypatch, tmp_path: Path):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from desktop.companion.animation_controller import AnimationController
    from desktop.companion.cat_widget import FloatingCatWidget
    from desktop.companion.desktop_controller import RectBox
    from desktop.companion.interaction_panel import (
        InteractionPanelWidget,
        compose_grounded_answer,
    )
    from desktop.companion.notification_controller import NotificationPresentationController
    from desktop.companion.speech_bubble import SpeechBubbleWidget
    from desktop.companion.sprite_renderer import SpriteRenderer

    app = QApplication.instance() or QApplication([])
    assert app is not None

    sm = CatStateMachine(state=CatState.HEALTHY)
    sm.online = True
    renderer = SpriteRenderer()
    animator = AnimationController(sm, seed=7)
    notif = NotificationPresentationController()

    cat = FloatingCatWidget(sm, renderer=renderer, animator=animator, sprite_scale=4)
    bubble = SpeechBubbleWidget(reduced_motion=True)
    panel = InteractionPanelWidget(sm, notif, renderer, client=None)

    assert cat.width() == 144 and cat.height() == 144
    assert bool(cat.windowFlags() & Qt.WindowType.FramelessWindowHint)
    assert bool(cat.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    assert cat.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    # Present a critical bubble and verify it cannot be auto-dismissed
    item = notif.ingest_event(
        {
            "id": "crit-ui-1",
            "severity": "critical",
            "category": "incident",
            "title": "Elevated error rate on api",
            "body": "4 of 10 requests returned 429.",
            "link": "/projects/p1/incidents",
            "cat_state": "critical",
        },
        should_present=True,
    )
    assert item is not None
    bubble.present(item, RectBox(1500, 760, 144, 144), queued_count=0)
    assert bubble.isVisible()
    assert bubble.ack_btn.isVisible()
    bubble._emit_dismiss(user_initiated=False)
    assert bubble.current_item is item

    # Interaction panel opens near cat and toggles quiet mode cleanly
    panel.open_near(RectBox(1500, 760, 144, 144))
    assert panel.isVisible()
    panel.refresh_ui()
    panel.hide()

    # Scaling changes sprite geometry cleanly on integer 32px grid
    cat.set_sprite_scale(3)
    assert cat.width() == 112 and cat.height() == 112  # 96 + 16 padding

    # Grounded answers stay honest without inventing findings
    ans_unpaired = compose_grounded_answer(
        "is everything healthy?",
        sm,
        notif,
        paired=False,
        dashboard_url="http://localhost:3000",
    )
    assert "SENTINEL_DEVICE_TOKEN" in ans_unpaired

    ans_paired = compose_grounded_answer(
        "recent alerts?",
        sm,
        notif,
        paired=True,
        dashboard_url="http://localhost:3000",
    )
    assert "Elevated error rate on api" in ans_paired

    # Clean shutdown
    cat.stop_timers()
    bubble.stop_timers()
    bubble.close()
    panel.close()
    cat.close()
