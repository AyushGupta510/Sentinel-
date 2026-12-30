from __future__ import annotations

import os
import sys
import webbrowser

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from desktop.companion.animation_controller import AnimationController
from desktop.companion.cat_widget import FloatingCatWidget
from desktop.companion.client import SentinelDesktopClient
from desktop.companion.companion_window import SentinelCompanionWindow, SettingsDialog
from desktop.companion.desktop_controller import (
    RectBox,
    clamp_to_bounds,
    default_companion_position,
    select_screen_bounds,
)
from desktop.companion.interaction_panel import InteractionPanelWidget
from desktop.companion.notification_controller import NotificationPresentationController
from desktop.companion.settings import SettingsStore
from desktop.companion.speech_bubble import SpeechBubbleWidget
from desktop.companion.sprite_renderer import SpriteRenderer
from desktop.companion.state_machine import CatState, CatStateMachine
from desktop.companion.universe import COLORS


class EventBridge(QObject):
    event_received = Signal(dict)
    connection_changed = Signal(bool)


def _make_tray_icon(
    hex_color: str,
    renderer: SpriteRenderer | None = None,
    cat_id: str = "sentinel",
) -> QIcon:
    pix = QPixmap(32, 32)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    portrait = renderer.portrait_pixmap(cat_id, size=32) if renderer else None
    if portrait is not None:
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawPixmap(0, 0, portrait)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(QColor(hex_color))
        painter.setPen(QPen(QColor(COLORS["midnightNavy"]), 2))
        painter.drawEllipse(20, 20, 11, 11)
    else:
        painter.fillRect(0, 0, 32, 32, QColor(hex_color))
    painter.end()
    return QIcon(pix)


def _available_screen_boxes() -> list[RectBox]:
    boxes: list[RectBox] = []
    for scr in QApplication.screens():
        g = scr.availableGeometry()
        boxes.append(RectBox(g.x(), g.y(), g.width(), g.height()))
    return boxes


def main() -> None:
    api_url = os.getenv("SENTINEL_API_URL", "http://localhost:8000")
    dashboard_url = os.getenv("SENTINEL_PUBLIC_WEB_URL", "http://localhost:3000")
    device_token = os.getenv("SENTINEL_DEVICE_TOKEN", "")

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    settings_store = SettingsStore()
    settings = settings_store.load()

    machine = CatStateMachine(
        state=CatState.IDLE if not device_token else CatState.OFFLINE,
        event_filters=set(settings.event_filters),
        active_character=settings.active_character,
        reduced_motion=settings.reduced_motion,
        quiet_mode=settings.quiet_mode,
        allow_critical_in_quiet=settings.allow_critical_in_quiet,
    )
    renderer = SpriteRenderer()
    animator = AnimationController(machine)
    notif_ctrl = NotificationPresentationController(
        info_duration_ms=settings.bubble_duration_ms,
        warning_duration_ms=settings.warning_duration_ms,
    )
    notif_ctrl.set_quiet_mode(settings.quiet_mode, allow_critical=settings.allow_critical_in_quiet)

    widget = FloatingCatWidget(
        machine,
        dashboard_url=dashboard_url,
        renderer=renderer,
        animator=animator,
        sprite_scale=settings.sprite_scale,
        always_on_top=settings.always_on_top,
    )

    # Restore saved position safely across multi-monitor setups, else land bottom-right.
    screens = _available_screen_boxes()
    if settings.pos_x is not None and settings.pos_y is not None:
        bounds = select_screen_bounds(
            screens,
            settings.pos_x + widget.width() // 2,
            settings.pos_y + widget.height() // 2,
        )
        sx, sy = clamp_to_bounds(settings.pos_x, settings.pos_y, widget.width(), widget.height(), bounds)
    else:
        primary = screens[0] if screens else RectBox(0, 0, 1920, 1080)
        sx, sy = default_companion_position(widget.width(), widget.height(), primary)
    widget.move(sx, sy)

    bubble = SpeechBubbleWidget(
        dashboard_url=dashboard_url,
        always_on_top=settings.always_on_top,
        reduced_motion=settings.reduced_motion,
    )

    client: SentinelDesktopClient | None = None
    panel = InteractionPanelWidget(
        machine,
        notif_ctrl,
        renderer,
        client=None,
        dashboard_url=dashboard_url,
        always_on_top=settings.always_on_top,
    )
    companion_window: SentinelCompanionWindow | None = None

    tray = QSystemTrayIcon(
        _make_tray_icon(machine.accent_color, renderer, machine.active_character),
        app,
    )
    menu = QMenu()
    status_action = QAction(machine.label)
    status_action.setEnabled(False)
    menu.addAction(status_action)
    menu.addSeparator()

    quiet_action = QAction("Quiet Mode")
    quiet_action.setCheckable(True)
    quiet_action.setChecked(machine.quiet_mode)

    always_on_top_action = QAction("Always on Top")
    always_on_top_action.setCheckable(True)
    always_on_top_action.setChecked(settings.always_on_top)

    def persist_settings() -> None:
        settings.pos_x = widget.x()
        settings.pos_y = widget.y()
        settings.always_on_top = widget.always_on_top
        settings.quiet_mode = machine.quiet_mode
        settings.allow_critical_in_quiet = machine.allow_critical_in_quiet
        settings.reduced_motion = machine.reduced_motion
        settings.active_character = machine.active_character
        settings.event_filters = sorted(machine.event_filters)
        settings.sprite_scale = widget.sprite_scale
        settings_store.save(settings)

    def show_active_bubble() -> None:
        active = notif_ctrl.active
        if active is None:
            bubble.hide_bubble()
            return
        bubble.present(active, widget.rect_box(), queued_count=notif_ctrl.queue_size)

    def on_bubble_dismiss(user_initiated: bool) -> None:
        prev = notif_ctrl.active
        next_item = notif_ctrl.dismiss_current(user_initiated=user_initiated)
        if next_item is not None and next_item is not prev:
            bubble.present(next_item, widget.rect_box(), queued_count=notif_ctrl.queue_size)
        elif next_item is None:
            bubble.hide_bubble()
        panel.refresh_ui()

    bubble.dismiss_requested.connect(on_bubble_dismiss)

    def sync_ui() -> None:
        status_action.setText(machine.label)
        tray.setIcon(_make_tray_icon(machine.accent_color, renderer, machine.active_character))
        tray.setToolTip(f"Sentinel — {machine.label}")
        quiet_action.blockSignals(True)
        quiet_action.setChecked(machine.quiet_mode)
        quiet_action.blockSignals(False)
        always_on_top_action.blockSignals(True)
        always_on_top_action.setChecked(widget.always_on_top)
        always_on_top_action.blockSignals(False)
        notif_ctrl.set_quiet_mode(
            machine.quiet_mode,
            allow_critical=machine.allow_critical_in_quiet,
        )
        bubble.set_reduced_motion(machine.reduced_motion)
        bubble.set_always_on_top(widget.always_on_top)
        panel.set_always_on_top(widget.always_on_top)
        widget.refresh()
        panel.refresh_ui()
        if companion_window is not None:
            companion_window.refresh_ui()

    def set_quiet_mode(enabled: bool) -> None:
        machine.set_quiet_mode(enabled)
        notif_ctrl.set_quiet_mode(enabled, allow_critical=machine.allow_critical_in_quiet)
        if enabled and notif_ctrl.active and not notif_ctrl.active.persistent:
            bubble.hide_bubble()
        persist_settings()
        sync_ui()

    def toggle_panel() -> None:
        if panel.isVisible():
            panel.hide()
            return
        if panel.was_just_hidden():
            return
        panel.open_near(widget.rect_box())

    def show_companion() -> None:
        widget.show()
        widget.raise_()
        if notif_ctrl.active is not None:
            bubble.anchor_to(widget.rect_box())
            bubble.show()

    def hide_companion() -> None:
        panel.hide()
        bubble.hide_bubble()
        widget.hide()

    def show_mini_cat() -> None:
        if companion_window is not None:
            companion_window.hide()
        show_companion()

    def open_companion_world() -> None:
        nonlocal companion_window
        panel.hide()
        if companion_window is None:
            companion_window = SentinelCompanionWindow(
                machine,
                api_url=api_url,
                dashboard_url=dashboard_url,
                renderer=renderer,
                on_toggle_mini=show_mini_cat,
                on_settings_changed=lambda: (persist_settings(), sync_ui()),
            )
        companion_window.refresh_ui()
        companion_window.show()
        companion_window.raise_()
        companion_window.activateWindow()

    def open_settings() -> None:
        parent = companion_window if companion_window and companion_window.isVisible() else None
        dlg = SettingsDialog(machine, api_url, dashboard_url, parent, settings=settings)
        if dlg.exec():
            widget.set_sprite_scale(settings.sprite_scale)
            notif_ctrl.update_durations(
                info_ms=settings.bubble_duration_ms,
                warning_ms=settings.warning_duration_ms,
            )
            persist_settings()
            sync_ui()

    def on_cat_moved(rect: RectBox) -> None:
        if bubble.isVisible() and notif_ctrl.active is not None:
            bubble.anchor_to(rect)
        if panel.isVisible():
            panel.anchor_to(rect)

    def on_pos_committed(nx: int, ny: int) -> None:
        settings.pos_x = nx
        settings.pos_y = ny
        settings_store.save(settings)

    def on_always_on_top_toggled(checked: bool) -> None:
        widget.set_always_on_top(checked)
        bubble.set_always_on_top(checked)
        panel.set_always_on_top(checked)
        persist_settings()

    def on_fresh_state_from_panel(state_payload: dict) -> None:
        machine.handle_event(SentinelDesktopClient._build_state_event(state_payload))
        sync_ui()

    widget.clicked.connect(toggle_panel)
    widget.moved.connect(on_cat_moved)
    widget.position_committed.connect(on_pos_committed)
    panel.thinking_changed.connect(animator.set_thinking_request)
    panel.quiet_mode_requested.connect(set_quiet_mode)
    panel.settings_requested.connect(open_settings)
    panel.open_dashboard_requested.connect(lambda: webbrowser.open(dashboard_url))
    panel.acknowledge_requested.connect(lambda: on_bubble_dismiss(user_initiated=True))
    panel.state_refreshed.connect(on_fresh_state_from_panel)

    # Tray menu (complements the floating companion, never replaces it).
    show_action = QAction("Show Companion")
    show_action.triggered.connect(show_companion)
    menu.addAction(show_action)

    hide_action = QAction("Hide Companion")
    hide_action.triggered.connect(hide_companion)
    menu.addAction(hide_action)

    quiet_action.toggled.connect(set_quiet_mode)
    menu.addAction(quiet_action)

    always_on_top_action.toggled.connect(on_always_on_top_toggled)
    menu.addAction(always_on_top_action)

    menu.addSeparator()

    open_action = QAction("Open Sentinel Dashboard")
    open_action.triggered.connect(lambda: webbrowser.open(dashboard_url))
    menu.addAction(open_action)

    world_action = QAction("Open Companion World")
    world_action.triggered.connect(open_companion_world)
    menu.addAction(world_action)

    settings_action = QAction("Settings…")
    settings_action.triggered.connect(open_settings)
    menu.addAction(settings_action)

    menu.addSeparator()
    quit_action = QAction("Quit Sentinel")
    quit_action.triggered.connect(app.quit)
    menu.addAction(quit_action)

    widget.set_context_menu(menu)
    widget.show()
    tray.setContextMenu(menu)
    tray.setToolTip(f"Sentinel — {machine.label}")
    tray.show()

    bridge = EventBridge()

    def on_event(ev: dict) -> None:
        prev_state = machine.state
        new_state, notify = machine.handle_event(ev)
        animator.on_state_transition(prev_state, new_state)

        item = notif_ctrl.ingest_event(ev, should_present=notify)
        if item is not None:
            show_active_bubble()
        elif notif_ctrl.active is not None:
            bubble.update_queue_count(notif_ctrl.queue_size)
        sync_ui()

    def on_conn(online: bool) -> None:
        prev_state = machine.state
        new_state = machine.set_online(online)
        animator.on_state_transition(prev_state, new_state)

        item = notif_ctrl.notify_connection_change(online)
        if item is not None and widget.isVisible():
            show_active_bubble()
        elif online and notif_ctrl.active is None:
            bubble.hide_bubble()
        sync_ui()

    bridge.event_received.connect(on_event)
    bridge.connection_changed.connect(on_conn)

    if device_token:
        client = SentinelDesktopClient(
            api_url=api_url,
            device_token=device_token,
            on_event=bridge.event_received.emit,
            on_connection_change=bridge.connection_changed.emit,
        )
        panel.set_client(client)
        client.start()

    cleaned = {"done": False}

    def cleanup() -> None:
        if cleaned["done"]:
            return
        cleaned["done"] = True
        if client is not None:
            client.stop()
        widget.stop_timers()
        bubble.stop_timers()
        persist_settings()

    app.aboutToQuit.connect(cleanup)

    exit_code = app.exec()
    cleanup()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
