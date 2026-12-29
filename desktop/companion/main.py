from __future__ import annotations

import os
import sys
import webbrowser

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from desktop.companion.cat_widget import FloatingCatWidget
from desktop.companion.client import SentinelDesktopClient
from desktop.companion.state_machine import CatState, CatStateMachine


class EventBridge(QObject):
    event_received = Signal(dict)
    connection_changed = Signal(bool)


def _make_tray_icon(hex_color: str) -> QIcon:
    pix = QPixmap(32, 32)
    pix.fill(QColor(hex_color))
    return QIcon(pix)


def main() -> None:
    api_url = os.getenv("SENTINEL_API_URL", "http://localhost:8000")
    dashboard_url = os.getenv("SENTINEL_PUBLIC_WEB_URL", "http://localhost:3000")
    device_token = os.getenv("SENTINEL_DEVICE_TOKEN", "")

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    machine = CatStateMachine(state=CatState.IDLE if not device_token else CatState.OFFLINE)
    widget = FloatingCatWidget(machine, dashboard_url=dashboard_url)
    widget.show()

    tray = QSystemTrayIcon(_make_tray_icon(machine.accent_color), app)
    menu = QMenu()
    status_action = QAction(machine.label)
    status_action.setEnabled(False)
    menu.addAction(status_action)
    menu.addSeparator()

    open_action = QAction("Open Sentinel Dashboard")
    open_action.triggered.connect(lambda: webbrowser.open(dashboard_url))
    menu.addAction(open_action)

    pause_action = QAction("Pause Notifications")
    pause_action.setCheckable(True)
    pause_action.toggled.connect(lambda checked: setattr(machine, "paused", checked))
    menu.addAction(pause_action)

    toggle_cat = QAction("Show / Hide Cat")
    toggle_cat.triggered.connect(lambda: widget.setVisible(not widget.isVisible()))
    menu.addAction(toggle_cat)

    menu.addSeparator()
    quit_action = QAction("Quit")
    quit_action.triggered.connect(app.quit)
    menu.addAction(quit_action)

    tray.setContextMenu(menu)
    tray.show()

    bridge = EventBridge()

    def on_event(ev: dict) -> None:
        _state, notify = machine.handle_event(ev)
        status_action.setText(machine.label)
        tray.setIcon(_make_tray_icon(machine.accent_color))
        if notify and ev.get("title") and tray.supportsMessages():
            tray.showMessage("Sentinel", str(ev["title"]), QSystemTrayIcon.MessageIcon.Information, 4000)

    def on_conn(online: bool) -> None:
        if not online:
            machine.transition(CatState.OFFLINE)
            status_action.setText(machine.label)
            tray.setIcon(_make_tray_icon(machine.accent_color))

    bridge.event_received.connect(on_event)
    bridge.connection_changed.connect(on_conn)

    client = None
    if device_token:
        client = SentinelDesktopClient(
            api_url=api_url,
            device_token=device_token,
            on_event=bridge.event_received.emit,
            on_connection_change=bridge.connection_changed.emit,
        )
        client.start()

    exit_code = app.exec()
    if client:
        client.stop()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
