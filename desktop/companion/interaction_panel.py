from __future__ import annotations

import threading
import time
import webbrowser

from PySide6.QtCore import QEvent, QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from desktop.companion.client import SentinelDesktopClient
from desktop.companion.desktop_controller import (
    RectBox,
    compute_panel_position,
    select_screen_bounds,
)
from desktop.companion.notification_controller import (
    BubbleItem,
    NotificationPresentationController,
)
from desktop.companion.speech_bubble import SEVERITY_COLORS
from desktop.companion.sprite_renderer import SpriteRenderer
from desktop.companion.state_machine import CatState, CatStateMachine
from desktop.companion.universe import CHARACTER_MAP, COLORS

PANEL_WIDTH = 330
PANEL_HEIGHT = 448


class _QueryBridge(QObject):
    finished = Signal(str, object)  # (question, optional fresh_state dict)


def compose_grounded_answer(
    question: str,
    machine: CatStateMachine,
    notifications: NotificationPresentationController,
    *,
    paired: bool,
    dashboard_url: str,
) -> str:
    """Compose an honest answer strictly from live Sentinel state & received events."""
    q = (question or "").strip().lower()
    conn_text = "connected" if machine.online else ("disconnected" if paired else "unpaired")
    history = notifications.history

    if any(k in q for k in ("quiet", "sleep", "mute", "pause")):
        if machine.quiet_mode:
            return "Quiet mode is active. Non-essential bubbles are suppressed while monitoring continues."
        if machine.paused:
            return "Notifications are paused. Monitoring stays connected; resume anytime from Quick Actions."
        return "Quiet mode is off. You can toggle it below to rest non-essential bubbles and animations."

    if any(k in q for k in ("notif", "alert", "event", "recent", "history")):
        if not history:
            return "No notifications have been received during this desktop session."
        top = history[:3]
        lines = [f"Latest {len(top)} received event(s):"]
        for item in top:
            lines.append(f"• [{item.severity_label}] {item.title}")
        return "\n".join(lines)

    if any(k in q for k in ("connect", "ws", "websocket", "online", "offline", "pair", "token")):
        if not paired:
            return (
                "No desktop device token is configured (SENTINEL_DEVICE_TOKEN). "
                f"Pair a device in {dashboard_url} → Settings → Desktop cat companion."
            )
        return (
            f"Backend connection is {conn_text}. "
            f"Operational state: {machine.state.value.upper()} · {machine.open_incidents} open incident(s)."
        )

    if any(k in q for k in ("investigat", "root cause", "cost", "model", "recommend", "eval", "approve")):
        target = f"{dashboard_url}{machine.last_link}" if machine.last_link else dashboard_url
        return (
            f"Current device state: {machine.state.value.upper()} ({machine.open_incidents} open incident(s)). "
            "Deep LangGraph investigations, cost breakdowns, and model advisor actions require user sign-in "
            f"in the Sentinel dashboard: {target}"
        )

    if any(k in q for k in ("incident", "error", "wrong", "issue", "problem", "fail")):
        if not paired:
            return "Unpaired — connect a device token to read live incident counts from Sentinel."
        if not machine.online:
            return "Currently disconnected from Sentinel, so incident counts may be stale."
        if machine.open_incidents > 0:
            latest = f" Latest event: {machine.last_message}." if machine.last_message else ""
            return f"Sentinel reports {machine.open_incidents} open incident(s) (state: {machine.state.value.upper()}).{latest}"
        return "Sentinel reports 0 open incidents right now."

    # Default health / overview response grounded strictly in real state.
    if not paired:
        return (
            "I'm running in standalone mode (no SENTINEL_DEVICE_TOKEN set). "
            f"Pair me from {dashboard_url} → Settings to monitor live health and alerts."
        )
    if not machine.online:
        return (
            "I'm currently disconnected from the Sentinel backend and retrying in the background. "
            "Once reconnected, I'll update my status automatically."
        )
    latest_note = f"\nLatest signal: {machine.last_message}" if machine.last_message else ""
    return (
        f"Status: {machine.state.value.upper()} ({conn_text})\n"
        f"Open incidents: {machine.open_incidents} · Projects: {machine.projects}"
        f"{latest_note}"
    )


def _panel_stylesheet() -> str:
    return f"""
        QLabel {{
            color: {COLORS['inkPrimary']};
            font-family: "Inter", "Segoe UI", sans-serif;
            background: transparent;
        }}
        QLabel#Muted {{
            color: {COLORS['inkMuted']};
            font-size: 10px;
        }}
        QLabel#StatVal {{
            color: {COLORS['electricCyan']};
            font-family: "JetBrains Mono", monospace;
            font-size: 11px;
            font-weight: 700;
        }}
        QFrame#StatusBox {{
            background-color: {COLORS['surfaceInput']};
            border: 1px solid {COLORS['borderSubtle']};
            border-radius: 5px;
        }}
        QFrame#ChatBubbleUser {{
            background-color: #24305A;
            border: 1px solid {COLORS['electricBlue']};
            border-radius: 6px;
        }}
        QFrame#ChatBubbleBot {{
            background-color: {COLORS['surfaceInput']};
            border: 1px solid {COLORS['borderSubtle']};
            border-radius: 6px;
        }}
        QLineEdit {{
            background-color: {COLORS['surfaceInput']};
            color: {COLORS['inkPrimary']};
            border: 1px solid {COLORS['borderStrong']};
            border-radius: 4px;
            padding: 6px 8px;
            font-size: 11px;
        }}
        QLineEdit:focus {{
            border-color: {COLORS['electricCyan']};
        }}
        QPushButton {{
            background-color: {COLORS['surfaceElevated']};
            color: {COLORS['inkPrimary']};
            border: 1px solid {COLORS['borderStrong']};
            border-radius: 4px;
            padding: 4px 8px;
            font-size: 10px;
            font-weight: 600;
        }}
        QPushButton:hover {{
            border-color: {COLORS['electricCyan']};
        }}
        QPushButton#PrimaryBtn {{
            background-color: {COLORS['electricCyan']};
            color: {COLORS['midnightNavy']};
            border-color: #9FF2EE;
        }}
        QPushButton#TabActive {{
            background-color: #24305A;
            color: {COLORS['electricCyan']};
            border-color: {COLORS['electricCyan']};
        }}
        QScrollArea {{
            background: transparent;
            border: none;
        }}
    """


class InteractionPanelWidget(QWidget):
    """Compact floating interaction panel anchored beside the Sentinel desktop companion."""

    thinking_changed = Signal(bool)
    quiet_mode_requested = Signal(bool)
    settings_requested = Signal()
    open_dashboard_requested = Signal()
    acknowledge_requested = Signal()
    state_refreshed = Signal(dict)

    def __init__(
        self,
        machine: CatStateMachine,
        notifications: NotificationPresentationController,
        renderer: SpriteRenderer,
        *,
        client: SentinelDesktopClient | None = None,
        dashboard_url: str = "http://localhost:3000",
        always_on_top: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.machine = machine
        self.notifications = notifications
        self._renderer = renderer
        self._client = client
        self.dashboard_url = dashboard_url.rstrip("/")
        self._always_on_top = bool(always_on_top)
        self._busy = False
        self._last_hidden_at = 0.0
        self._query_bridge = _QueryBridge()
        self._query_bridge.finished.connect(self._on_query_finished)

        self._apply_window_flags()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(PANEL_WIDTH, PANEL_HEIGHT)
        self.setStyleSheet(_panel_stylesheet())

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        # Header
        header = QHBoxLayout()
        header.setSpacing(8)
        self.avatar_lbl = QLabel()
        self.avatar_lbl.setFixedSize(36, 36)
        self.avatar_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar_lbl.setStyleSheet(
            f"background: {COLORS['surfaceInput']}; border: 1px solid {COLORS['electricCyan']}; "
            f"border-radius: 6px;"
        )
        header.addWidget(self.avatar_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.name_lbl = QLabel("Sentinel")
        self.name_lbl.setStyleSheet("font-size: 13px; font-weight: 700;")
        self.subtitle_lbl = QLabel("The Guardian")
        self.subtitle_lbl.setStyleSheet(f"color: {COLORS['electricCyan']}; font-size: 10px; font-weight: 600;")
        title_col.addWidget(self.name_lbl)
        title_col.addWidget(self.subtitle_lbl)
        header.addLayout(title_col)
        header.addStretch()

        self.state_pill = QLabel("IDLE")
        self.state_pill.setFixedHeight(20)
        self.state_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.state_pill.setStyleSheet(
            f"font-family: 'JetBrains Mono', monospace; font-size: 9px; font-weight: 700; "
            f"color: {COLORS['midnightNavy']}; background: {COLORS['electricCyan']}; "
            f"border-radius: 3px; padding: 0px 7px;"
        )
        header.addWidget(self.state_pill, alignment=Qt.AlignmentFlag.AlignVCenter)

        close_btn = QPushButton("×")
        close_btn.setFixedSize(22, 22)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setToolTip("Close panel (Esc)")
        close_btn.clicked.connect(self.hide)
        header.addWidget(close_btn)
        root.addLayout(header)

        # Compact 2x2 quick status box
        status_box = QFrame()
        status_box.setObjectName("StatusBox")
        sg = QGridLayout(status_box)
        sg.setContentsMargins(8, 6, 8, 6)
        sg.setHorizontalSpacing(10)
        sg.setVerticalSpacing(4)

        self.health_val = QLabel("IDLE")
        self.health_val.setObjectName("StatVal")
        self.activity_val = QLabel("Idle")
        self.activity_val.setObjectName("StatVal")
        self.conn_val = QLabel("Unpaired")
        self.conn_val.setObjectName("StatVal")
        self.recent_val = QLabel("None yet")
        self.recent_val.setStyleSheet(f"color: {COLORS['inkSecondary']}; font-size: 10px;")

        lbl_h = QLabel("Health")
        lbl_h.setObjectName("Muted")
        lbl_a = QLabel("Activity")
        lbl_a.setObjectName("Muted")
        lbl_c = QLabel("Link")
        lbl_c.setObjectName("Muted")
        lbl_e = QLabel("Recent")
        lbl_e.setObjectName("Muted")

        sg.addWidget(lbl_h, 0, 0)
        sg.addWidget(self.health_val, 0, 1, Qt.AlignmentFlag.AlignRight)
        sg.addWidget(lbl_a, 0, 2)
        sg.addWidget(self.activity_val, 0, 3, Qt.AlignmentFlag.AlignRight)
        sg.addWidget(lbl_c, 1, 0)
        sg.addWidget(self.conn_val, 1, 1, Qt.AlignmentFlag.AlignRight)
        sg.addWidget(lbl_e, 1, 2)
        sg.addWidget(self.recent_val, 1, 3, Qt.AlignmentFlag.AlignRight)
        root.addWidget(status_box)

        # View toggle: Chat vs Notifications
        tabs = QHBoxLayout()
        tabs.setSpacing(6)
        self.tab_chat_btn = QPushButton("Ask Sentinel")
        self.tab_chat_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tab_chat_btn.clicked.connect(lambda: self._switch_tab(0))
        self.tab_notif_btn = QPushButton("Notifications")
        self.tab_notif_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tab_notif_btn.clicked.connect(lambda: self._switch_tab(1))
        tabs.addWidget(self.tab_chat_btn)
        tabs.addWidget(self.tab_notif_btn)
        root.addLayout(tabs)

        # Stacked content area
        self.stack = QStackedWidget()

        # Page 0: Conversation view
        chat_page = QWidget()
        chat_layout = QVBoxLayout(chat_page)
        chat_layout.setContentsMargins(0, 0, 0, 0)
        chat_layout.setSpacing(6)

        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        chat_inner = QWidget()
        chat_inner.setStyleSheet("background: transparent;")
        self.chat_messages_layout = QVBoxLayout(chat_inner)
        self.chat_messages_layout.setContentsMargins(2, 2, 2, 2)
        self.chat_messages_layout.setSpacing(6)
        self.chat_messages_layout.addStretch()
        self.chat_scroll.setWidget(chat_inner)
        chat_layout.addWidget(self.chat_scroll, stretch=1)

        self.processing_lbl = QLabel("")
        self.processing_lbl.setStyleSheet(
            f"color: {COLORS['violet']}; font-family: 'JetBrains Mono', monospace; font-size: 10px;"
        )
        self.processing_lbl.setVisible(False)
        chat_layout.addWidget(self.processing_lbl)

        input_row = QHBoxLayout()
        input_row.setSpacing(6)
        self.input_edit = QLineEdit()
        self.input_edit.setPlaceholderText("Ask about health, incidents, or link…")
        self.input_edit.returnPressed.connect(self._submit_question)
        self.send_btn = QPushButton("Ask")
        self.send_btn.setObjectName("PrimaryBtn")
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.clicked.connect(self._submit_question)
        input_row.addWidget(self.input_edit, stretch=1)
        input_row.addWidget(self.send_btn)
        chat_layout.addLayout(input_row)
        self.stack.addWidget(chat_page)

        # Page 1: Recent notifications view
        notif_page = QWidget()
        notif_layout = QVBoxLayout(notif_page)
        notif_layout.setContentsMargins(0, 0, 0, 0)
        notif_layout.setSpacing(6)

        self.notif_scroll = QScrollArea()
        self.notif_scroll.setWidgetResizable(True)
        notif_inner = QWidget()
        notif_inner.setStyleSheet("background: transparent;")
        self.notif_list_layout = QVBoxLayout(notif_inner)
        self.notif_list_layout.setContentsMargins(2, 2, 2, 2)
        self.notif_list_layout.setSpacing(5)
        self.notif_list_layout.addStretch()
        self.notif_scroll.setWidget(notif_inner)
        notif_layout.addWidget(self.notif_scroll, stretch=1)

        notif_actions = QHBoxLayout()
        self.ack_panel_btn = QPushButton("Acknowledge Alert")
        self.ack_panel_btn.clicked.connect(self.acknowledge_requested.emit)
        clear_btn = QPushButton("Clear History")
        clear_btn.clicked.connect(self._clear_notifications)
        notif_actions.addWidget(self.ack_panel_btn)
        notif_actions.addStretch()
        notif_actions.addWidget(clear_btn)
        notif_layout.addLayout(notif_actions)
        self.stack.addWidget(notif_page)

        root.addWidget(self.stack, stretch=1)

        # Quick actions bar
        actions = QHBoxLayout()
        actions.setSpacing(5)
        btn_dash = QPushButton("Dashboard")
        btn_dash.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_dash.clicked.connect(self.open_dashboard_requested.emit)
        self.btn_quiet = QPushButton("Quiet Mode")
        self.btn_quiet.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_quiet.clicked.connect(
            lambda: self.quiet_mode_requested.emit(not self.machine.quiet_mode)
        )
        btn_settings = QPushButton("Settings")
        btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_settings.clicked.connect(self.settings_requested.emit)

        actions.addWidget(btn_dash)
        actions.addWidget(self.btn_quiet)
        actions.addWidget(btn_settings)
        root.addLayout(actions)

        self._append_message(
            "bot",
            "Ready to check live Sentinel health, open incidents, connection status, "
            "or recent received notifications.",
        )
        self._switch_tab(0)
        self.refresh_ui()

    def _apply_window_flags(self) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self._always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    def set_always_on_top(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled == self._always_on_top:
            return
        was_visible = self.isVisible()
        self._always_on_top = enabled
        self._apply_window_flags()
        if was_visible:
            self.show()

    def set_client(self, client: SentinelDesktopClient | None) -> None:
        self._client = client

    def was_just_hidden(self, threshold_seconds: float = 0.22) -> bool:
        return (time.monotonic() - self._last_hidden_at) < threshold_seconds

    def _switch_tab(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.tab_chat_btn.setObjectName("TabActive" if index == 0 else "")
        self.tab_notif_btn.setObjectName("TabActive" if index == 1 else "")
        self.tab_chat_btn.style().polish(self.tab_chat_btn)
        self.tab_notif_btn.style().polish(self.tab_notif_btn)
        if index == 1:
            self._rebuild_notifications_list()

    def _append_message(self, role: str, text: str) -> None:
        card = QFrame()
        card.setObjectName("ChatBubbleUser" if role == "user" else "ChatBubbleBot")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(8, 6, 8, 6)
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(
            f"font-size: 11px; color: {COLORS['inkPrimary'] if role == 'user' else COLORS['inkSecondary']};"
        )
        lay.addWidget(lbl)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        if role == "user":
            row.addSpacing(28)
            row.addWidget(card, stretch=1)
        else:
            row.addWidget(card, stretch=1)
            row.addSpacing(20)
        count = self.chat_messages_layout.count()
        self.chat_messages_layout.insertLayout(max(0, count - 1), row)
        bar = self.chat_scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _submit_question(self) -> None:
        question = self.input_edit.text().strip()
        if not question or self._busy:
            return
        self.input_edit.clear()
        self._append_message("user", question)
        self._busy = True
        self.send_btn.setEnabled(False)
        self.processing_lbl.setText("Checking live Sentinel state…")
        self.processing_lbl.setVisible(True)
        self.thinking_changed.emit(True)

        client = self._client

        def _worker() -> None:
            fresh_state = client.fetch_state() if client is not None else None
            self._query_bridge.finished.emit(question, fresh_state)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_query_finished(self, question: str, fresh_state: object) -> None:
        if isinstance(fresh_state, dict):
            self.state_refreshed.emit(fresh_state)
        answer = compose_grounded_answer(
            question,
            self.machine,
            self.notifications,
            paired=self._client is not None,
            dashboard_url=self.dashboard_url,
        )
        if isinstance(fresh_state, dict):
            open_inc = fresh_state.get("open_incidents", self.machine.open_incidents)
            cat_st = str(fresh_state.get("cat_state") or self.machine.state.value)
            projects = fresh_state.get("projects", self.machine.projects)
            if not any(
                k in question.lower()
                for k in ("quiet", "sleep", "mute", "pause", "notif", "alert", "recent", "history")
            ):
                answer = (
                    f"{answer}\n(Synced live: {cat_st.upper()} · "
                    f"{open_inc} incident(s) · {projects} project(s))"
                )
        self._append_message("bot", answer)
        self._busy = False
        self.send_btn.setEnabled(True)
        self.processing_lbl.setVisible(False)
        self.thinking_changed.emit(False)
        self.refresh_ui()

    def _clear_notifications(self) -> None:
        self.notifications.clear_history()
        self._rebuild_notifications_list()
        self.refresh_ui()

    def _rebuild_notifications_list(self) -> None:
        while self.notif_list_layout.count() > 1:
            child = self.notif_list_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.deleteLater()

        history: list[BubbleItem] = self.notifications.history
        if not history:
            empty = QLabel("No notifications received in this session yet.")
            empty.setObjectName("Muted")
            empty.setWordWrap(True)
            self.notif_list_layout.insertWidget(0, empty)
        else:
            for item in history[:20]:
                card = QFrame()
                accent = SEVERITY_COLORS.get(item.severity, COLORS["electricCyan"])
                card.setStyleSheet(
                    f"QFrame {{ background: {COLORS['surfaceInput']}; "
                    f"border: 1px solid {COLORS['borderSubtle']}; "
                    f"border-left: 3px solid {accent}; border-radius: 4px; }}"
                )
                lay = QVBoxLayout(card)
                lay.setContentsMargins(8, 5, 8, 5)
                lay.setSpacing(2)
                t_lbl = QLabel(f"[{item.severity_label}] {item.title}")
                t_lbl.setWordWrap(True)
                t_lbl.setStyleSheet(f"font-size: 10px; font-weight: 700; color: {accent}; border: none;")
                lay.addWidget(t_lbl)
                if item.body:
                    b_lbl = QLabel(item.body)
                    b_lbl.setWordWrap(True)
                    b_lbl.setStyleSheet(f"font-size: 10px; color: {COLORS['inkSecondary']}; border: none;")
                    lay.addWidget(b_lbl)
                if item.link:
                    open_btn = QPushButton("Open in dashboard →")
                    open_btn.setStyleSheet(
                        f"padding: 2px 6px; font-size: 9px; color: {COLORS['electricCyan']}; "
                        f"border: 1px solid {COLORS['borderStrong']};"
                    )
                    target = (
                        item.link
                        if item.link.startswith(("http://", "https://"))
                        else f"{self.dashboard_url}{item.link}"
                    )
                    open_btn.clicked.connect(lambda _=False, url=target: webbrowser.open(url))
                    lay.addWidget(open_btn, alignment=Qt.AlignmentFlag.AlignLeft)
                self.notif_list_layout.insertWidget(self.notif_list_layout.count() - 1, card)

        self.ack_panel_btn.setVisible(
            self.notifications.active is not None and self.notifications.active.persistent
        )

    def refresh_ui(self) -> None:
        meta = CHARACTER_MAP.get(self.machine.active_character, CHARACTER_MAP["sentinel"])
        self.name_lbl.setText(meta["name"])
        self.subtitle_lbl.setText(meta["title"])
        self.subtitle_lbl.setStyleSheet(
            f"color: {meta['trim']}; font-size: 10px; font-weight: 600;"
        )
        portrait = self._renderer.portrait_pixmap(meta["id"], size=32)
        if portrait is not None:
            self.avatar_lbl.setPixmap(portrait)

        accent = self.machine.accent_color
        self.state_pill.setText(self.machine.state.value.upper())
        self.state_pill.setStyleSheet(
            f"font-family: 'JetBrains Mono', monospace; font-size: 9px; font-weight: 700; "
            f"color: {COLORS['midnightNavy']}; background: {accent}; "
            f"border-radius: 3px; padding: 0px 7px;"
        )
        self.health_val.setText(self.machine.state.value.upper())
        self.health_val.setStyleSheet(
            f"color: {accent}; font-family: 'JetBrains Mono', monospace; font-size: 11px; font-weight: 700;"
        )
        self.activity_val.setText(
            "Sleeping" if self.machine.quiet_mode else self.machine.activity.value.title()
        )
        if self._client is None:
            self.conn_val.setText("Unpaired")
        elif self.machine.online:
            self.conn_val.setText("Online")
        else:
            self.conn_val.setText("Offline")

        history = self.notifications.history
        if history:
            short = history[0].title
            self.recent_val.setText(short[:16] + "…" if len(short) > 16 else short)
            self.tab_notif_btn.setText(f"Notifications ({len(history)})")
        else:
            self.recent_val.setText("None yet")
            self.tab_notif_btn.setText("Notifications")

        if self.machine.quiet_mode:
            self.btn_quiet.setText("Resume")
        else:
            self.btn_quiet.setText("Quiet Mode")

        if self.stack.currentIndex() == 1:
            self._rebuild_notifications_list()

    def anchor_to(self, cat_rect: RectBox) -> None:
        screens = [
            RectBox(s.availableGeometry().x(), s.availableGeometry().y(),
                    s.availableGeometry().width(), s.availableGeometry().height())
            for s in QApplication.screens()
        ]
        bounds = select_screen_bounds(screens, cat_rect.center_x, cat_rect.center_y)
        px, py = compute_panel_position(cat_rect, self.width(), self.height(), bounds)
        self.move(px, py)

    def open_near(self, cat_rect: RectBox, *, show_notifications: bool = False) -> None:
        self.refresh_ui()
        if show_notifications:
            self._switch_tab(1)
        self.anchor_to(cat_rect)
        self.show()
        self.raise_()
        self.activateWindow()
        if not show_notifications:
            self.input_edit.setFocus()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            if self.isVisible():
                self.hide()
        super().changeEvent(event)

    def hideEvent(self, event) -> None:
        self._last_hidden_at = time.monotonic()
        super().hideEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bg = QColor(COLORS["midnightNavy"])
        bg.setAlpha(246)
        border = QColor(COLORS["electricCyan"] if not self.machine.state == CatState.CRITICAL else COLORS["coralPink"])
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        p.setBrush(bg)
        p.setPen(QPen(border, 1.5))
        p.drawRoundedRect(rect, 8, 8)
        p.end()
