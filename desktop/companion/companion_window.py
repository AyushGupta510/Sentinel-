from __future__ import annotations

import time
import webbrowser
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from desktop.companion.settings import (
    MAX_SPRITE_SCALE,
    MIN_SPRITE_SCALE,
    CompanionSettings,
)
from desktop.companion.sprite_renderer import SpriteRenderer
from desktop.companion.state_machine import CatStateMachine
from desktop.companion.universe import (
    ACTIVITIES,
    CHARACTER_MAP,
    CHARACTERS,
    COLORS,
)
from desktop.companion.world_widget import SentinelWorldWidget

try:
    import psutil
except Exception:  # pragma: no cover
    psutil = None


def _style_sheet() -> str:
    return f"""
        QMainWindow, QDialog {{
            background-color: {COLORS['midnightNavy']};
            color: {COLORS['inkPrimary']};
            font-family: "Inter", "Segoe UI", sans-serif;
            font-size: 13px;
        }}
        QFrame#TopBar, QFrame#InfoCard, QFrame#ActionBar {{
            background-color: {COLORS['surfaceCard']};
            border: 1.5px solid {COLORS['borderSubtle']};
            border-radius: 8px;
        }}
        QLabel#Muted {{
            color: {COLORS['inkMuted']};
            font-size: 12px;
        }}
        QLabel#Title {{
            color: {COLORS['inkPrimary']};
            font-size: 16px;
            font-weight: 700;
        }}
        QLabel#MetricValue {{
            color: {COLORS['electricCyan']};
            font-family: "JetBrains Mono", monospace;
            font-size: 15px;
            font-weight: 600;
        }}
        QPushButton {{
            background-color: {COLORS['surfaceElevated']};
            color: {COLORS['inkPrimary']};
            border: 1.5px solid {COLORS['borderStrong']};
            border-radius: 6px;
            padding: 7px 12px;
            font-size: 12px;
            font-weight: 600;
        }}
        QPushButton:hover {{
            border-color: {COLORS['electricCyan']};
            background-color: #2A3261;
        }}
        QPushButton#PrimaryBtn {{
            background-color: {COLORS['electricCyan']};
            color: {COLORS['midnightNavy']};
            border-color: #9FF2EE;
        }}
        QPushButton#PrimaryBtn:hover {{
            background-color: {COLORS['softMint']};
        }}
        QPushButton#SunsetBtn {{
            background-color: {COLORS['goldenYellow']};
            color: {COLORS['midnightNavy']};
            border-color: #FFE4A8;
        }}
        QPushButton#ActiveChip {{
            background-color: #263161;
            border: 1.5px solid {COLORS['neonTurquoise']};
            color: {COLORS['neonTurquoise']};
        }}
        QComboBox {{
            background-color: {COLORS['surfaceInput']};
            color: {COLORS['inkPrimary']};
            border: 1.5px solid {COLORS['borderStrong']};
            border-radius: 6px;
            padding: 5px 8px;
        }}
        QCheckBox {{
            color: {COLORS['inkSecondary']};
            spacing: 8px;
        }}
    """


class SettingsDialog(QDialog):
    """Native PySide6 settings dialog preserving existing event_filters, pause, & character choice."""

    def __init__(
        self,
        machine: CatStateMachine,
        api_url: str,
        dashboard_url: str,
        parent: QWidget | None = None,
        *,
        settings: CompanionSettings | None = None,
    ) -> None:
        super().__init__(parent)
        self.machine = machine
        self.settings = settings
        self.setWindowTitle("Sentinel Companion Settings")
        self.resize(410, 440)
        self.setStyleSheet(_style_sheet())

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        lbl_char = QLabel("Active Astronaut Cat")
        lbl_char.setObjectName("Title")
        self.char_box = QComboBox()
        for c in CHARACTERS:
            self.char_box.addItem(f"{c['name']} — {c['title']}", c["id"])
        idx = self.char_box.findData(machine.active_character)
        if idx >= 0:
            self.char_box.setCurrentIndex(idx)
        layout.addWidget(lbl_char)
        layout.addWidget(self.char_box)

        scale_row = QHBoxLayout()
        scale_lbl = QLabel("Companion Scale (pixel-perfect)")
        self.scale_box = QComboBox()
        for sc in range(MIN_SPRITE_SCALE, MAX_SPRITE_SCALE + 1):
            self.scale_box.addItem(f"{sc}× ({32 * sc}px)", sc)
        cur_scale = settings.sprite_scale if settings else 4
        s_idx = self.scale_box.findData(cur_scale)
        if s_idx >= 0:
            self.scale_box.setCurrentIndex(s_idx)
        scale_row.addWidget(scale_lbl)
        scale_row.addWidget(self.scale_box)
        layout.addLayout(scale_row)

        self.quiet_chk = QCheckBox("Quiet mode (sleep & suppress non-essential bubbles)")
        self.quiet_chk.setChecked(machine.quiet_mode)
        layout.addWidget(self.quiet_chk)

        self.allow_crit_chk = QCheckBox("Show critical alerts even in quiet mode")
        self.allow_crit_chk.setChecked(machine.allow_critical_in_quiet)
        layout.addWidget(self.allow_crit_chk)

        self.pause_chk = QCheckBox("Pause all notifications")
        self.pause_chk.setChecked(machine.paused)
        layout.addWidget(self.pause_chk)

        self.reduced_chk = QCheckBox("Reduced motion (lighter animations)")
        self.reduced_chk.setChecked(machine.reduced_motion)
        layout.addWidget(self.reduced_chk)

        lbl_filt = QLabel("Notification Categories")
        lbl_filt.setStyleSheet("font-weight: 600; margin-top: 6px;")
        layout.addWidget(lbl_filt)
        self.filter_checks: dict[str, QCheckBox] = {}
        for cat in ("incident", "cost", "approval", "verification"):
            cb = QCheckBox(cat.title())
            cb.setChecked(cat in machine.event_filters)
            self.filter_checks[cat] = cb
            layout.addWidget(cb)

        info = QLabel(f"API: {api_url}\nWeb: {dashboard_url}")
        info.setObjectName("Muted")
        layout.addWidget(info)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self) -> None:
        self.machine.set_character(str(self.char_box.currentData()))
        self.machine.set_quiet_mode(
            self.quiet_chk.isChecked(),
            allow_critical=self.allow_crit_chk.isChecked(),
        )
        self.machine.set_paused(self.pause_chk.isChecked())
        self.machine.reduced_motion = self.reduced_chk.isChecked()
        self.machine.event_filters = {
            k for k, cb in self.filter_checks.items() if cb.isChecked()
        }
        if self.settings is not None:
            self.settings.active_character = self.machine.active_character
            self.settings.quiet_mode = self.machine.quiet_mode
            self.settings.allow_critical_in_quiet = self.machine.allow_critical_in_quiet
            self.settings.reduced_motion = self.machine.reduced_motion
            self.settings.event_filters = sorted(self.machine.event_filters)
            self.settings.sprite_scale = int(self.scale_box.currentData())
        self.accept()


class SentinelCompanionWindow(QMainWindow):
    """Full native PySide6 desktop companion experience unified with Sentinel's Web AI Universe."""

    def __init__(
        self,
        machine: CatStateMachine,
        *,
        api_url: str,
        dashboard_url: str,
        renderer: SpriteRenderer | None = None,
        on_toggle_mini=None,
        on_settings_changed=None,
    ) -> None:
        super().__init__()
        self.machine = machine
        self.api_url = api_url.rstrip("/")
        self.dashboard_url = dashboard_url.rstrip("/")
        self._renderer = renderer or SpriteRenderer()
        self.on_toggle_mini = on_toggle_mini
        self.on_settings_changed = on_settings_changed
        self._start_time = time.monotonic()

        self.setWindowTitle("Sentinel — AI Desktop Companion")
        self.resize(1080, 680)
        self.setMinimumSize(860, 560)
        self.setStyleSheet(_style_sheet())

        root = QWidget()
        main_layout = QVBoxLayout(root)
        main_layout.setContentsMargins(14, 14, 14, 14)
        main_layout.setSpacing(12)

        # 1. Top Navigation Bar
        top = QFrame()
        top.setObjectName("TopBar")
        top_row = QHBoxLayout(top)
        top_row.setContentsMargins(14, 10, 14, 10)

        brand = QLabel("SENTINEL")
        brand.setStyleSheet(f"font-weight: 800; font-size: 16px; letter-spacing: 2px; color: {COLORS['electricCyan']};")
        sub = QLabel("AI Desktop Companion")
        sub.setObjectName("Muted")
        top_row.addWidget(brand)
        top_row.addSpacing(8)
        top_row.addWidget(sub)
        top_row.addStretch()

        self.clock_lbl = QLabel("")
        self.clock_lbl.setStyleSheet("font-family: 'JetBrains Mono', monospace; font-size: 12px;")
        self.status_pill = QLabel("● OFFLINE")
        self.status_pill.setStyleSheet(f"color: {COLORS['inkMuted']}; font-weight: 700; font-size: 12px;")
        top_row.addWidget(self.clock_lbl)
        top_row.addSpacing(12)
        top_row.addWidget(self.status_pill)
        top_row.addSpacing(12)

        btn_web = QPushButton("Open Dashboard")
        btn_web.setObjectName("PrimaryBtn")
        btn_web.clicked.connect(lambda: webbrowser.open(self.dashboard_url))
        top_row.addWidget(btn_web)

        if self.on_toggle_mini:
            btn_mini = QPushButton("Mini-Cat")
            btn_mini.clicked.connect(self.on_toggle_mini)
            top_row.addWidget(btn_mini)

        btn_settings = QPushButton("Settings")
        btn_settings.clicked.connect(self.open_settings)
        top_row.addWidget(btn_settings)

        main_layout.addWidget(top)

        # 2. Center Split: Interactive Moonlit World + Companion Info Panel
        center = QHBoxLayout()
        center.setSpacing(12)

        self.world = SentinelWorldWidget(self.machine, renderer=self._renderer)
        self.world.object_clicked.connect(self._on_world_click)
        center.addWidget(self.world, stretch=3)

        # Right Companion Info Card
        info = QFrame()
        info.setObjectName("InfoCard")
        info.setFixedWidth(290)
        info_layout = QVBoxLayout(info)
        info_layout.setContentsMargins(16, 16, 16, 16)
        info_layout.setSpacing(10)

        head_row = QHBoxLayout()
        self.avatar_lbl = QLabel()
        self.avatar_lbl.setFixedSize(68, 68)
        self.avatar_lbl.setStyleSheet(f"background: {COLORS['surfaceInput']}; border: 1.5px solid {COLORS['electricCyan']}; border-radius: 8px;")
        head_text = QVBoxLayout()
        self.char_name_lbl = QLabel("Sentinel")
        self.char_name_lbl.setObjectName("Title")
        self.char_title_lbl = QLabel("The Guardian")
        self.char_title_lbl.setStyleSheet(f"color: {COLORS['electricCyan']}; font-weight: 600; font-size: 12px;")
        head_text.addWidget(self.char_name_lbl)
        head_text.addWidget(self.char_title_lbl)
        head_row.addWidget(self.avatar_lbl)
        head_row.addLayout(head_text)
        info_layout.addLayout(head_row)

        # Character Switcher
        self.char_combo = QComboBox()
        for c in CHARACTERS:
            self.char_combo.addItem(f"{c['name']} — {c['title']}", c["id"])
        self.char_combo.currentIndexChanged.connect(self._on_char_changed)
        info_layout.addWidget(self.char_combo)

        # Mood / Activity / Health readout
        self.mood_lbl = QLabel("Mood: Calm")
        self.activity_lbl = QLabel("Activity: Idle")
        self.health_lbl = QLabel("System: Standby")
        self.health_lbl.setWordWrap(True)
        for w in (self.mood_lbl, self.activity_lbl, self.health_lbl):
            w.setStyleSheet(f"color: {COLORS['inkSecondary']}; font-size: 13px;")
            info_layout.addWidget(w)

        # Real System Telemetry (CPU, RAM, Uptime via psutil)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.cpu_val = QLabel("—")
        self.ram_val = QLabel("—")
        self.uptime_val = QLabel("00:00")
        self.inc_val = QLabel("0")
        for val_lbl in (self.cpu_val, self.ram_val, self.uptime_val, self.inc_val):
            val_lbl.setObjectName("MetricValue")

        for r, (name, widget) in enumerate([
            ("CPU Usage", self.cpu_val),
            ("RAM Usage", self.ram_val),
            ("Uptime", self.uptime_val),
            ("Open Incidents", self.inc_val),
        ]):
            nl = QLabel(name)
            nl.setObjectName("Muted")
            grid.addWidget(nl, r, 0)
            grid.addWidget(widget, r, 1, Qt.AlignmentFlag.AlignRight)
        info_layout.addLayout(grid)

        self.last_event_lbl = QLabel("Waiting for Sentinel signals...")
        self.last_event_lbl.setObjectName("Muted")
        self.last_event_lbl.setWordWrap(True)
        info_layout.addWidget(self.last_event_lbl)
        info_layout.addStretch()

        center.addWidget(info)
        main_layout.addLayout(center, stretch=1)

        # 3. Quick Actions Bar
        actions = QFrame()
        actions.setObjectName("ActionBar")
        act_layout = QVBoxLayout(actions)
        act_layout.setContentsMargins(14, 10, 14, 10)
        act_layout.setSpacing(8)

        quick_row = QHBoxLayout()
        btn_pet = QPushButton("Pet Companion")
        btn_pet.setObjectName("PrimaryBtn")
        btn_pet.clicked.connect(lambda: (self.machine.pet(), self.world.spawn_burst("♥", "#E77B99", 5), self.refresh_ui()))
        btn_feed = QPushButton("Feed Treat")
        btn_feed.setObjectName("SunsetBtn")
        btn_feed.clicked.connect(lambda: (self.machine.feed_treat(), self.world.spawn_burst("★", "#FFC66B", 5), self.refresh_ui()))
        btn_sleep = QPushButton("Sleep")
        btn_sleep.clicked.connect(lambda: (self.machine.toggle_sleep(), self.world.spawn_burst("z", "#779CFF", 3), self.refresh_ui()))
        self.btn_follow = QPushButton("Follow Cursor")
        self.btn_follow.clicked.connect(self._toggle_follow)
        btn_play = QPushButton("Play")
        btn_play.clicked.connect(lambda: (self.machine.play(), self.world.spawn_burst("✦", "#54E6D0", 5), self.refresh_ui()))
        btn_cfg = QPushButton("Settings")
        btn_cfg.clicked.connect(self.open_settings)

        for b in (btn_pet, btn_feed, btn_sleep, self.btn_follow, btn_play, btn_cfg):
            quick_row.addWidget(b)
        act_layout.addLayout(quick_row)

        # 4. Activity Preview Selector (8 core quick chips + extra states)
        act_row = QHBoxLayout()
        act_lbl = QLabel("Activity:")
        act_lbl.setObjectName("Muted")
        act_row.addWidget(act_lbl)
        self._act_buttons: dict[str, QPushButton] = {}
        for item in ACTIVITIES[:8]:
            b = QPushButton(item["label"])
            b.clicked.connect(lambda _=False, aid=item["id"]: self._select_activity(aid))
            self._act_buttons[item["id"]] = b
            act_row.addWidget(b)
        reset_b = QPushButton("Auto")
        reset_b.setToolTip("Follow live Sentinel system state")
        reset_b.clicked.connect(lambda: self._select_activity(None))
        act_row.addWidget(reset_b)
        act_layout.addLayout(act_row)

        main_layout.addWidget(actions)
        self.setCentralWidget(root)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self.refresh_ui)
        self._refresh_timer.start(1000)
        self.refresh_ui()

    def _on_world_click(self, name: str) -> None:
        if name == "lighthouse":
            webbrowser.open(self.dashboard_url)
        elif name == "terminal":
            target = f"{self.dashboard_url}{self.machine.last_link}" if self.machine.last_link else self.dashboard_url
            webbrowser.open(target)
        self.refresh_ui()

    def _on_char_changed(self, _idx: int) -> None:
        cid = str(self.char_combo.currentData())
        self.machine.set_character(cid)
        if self.on_settings_changed:
            self.on_settings_changed()
        self.refresh_ui()

    def _toggle_follow(self) -> None:
        active = self.machine.toggle_follow()
        self.btn_follow.setObjectName("ActiveChip" if active else "")
        self.btn_follow.style().polish(self.btn_follow)
        self.refresh_ui()

    def _select_activity(self, aid: str | None) -> None:
        self.machine.set_activity(aid)
        self.refresh_ui()

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.machine, self.api_url, self.dashboard_url, self)
        if dlg.exec():
            idx = self.char_combo.findData(self.machine.active_character)
            if idx >= 0:
                self.char_combo.setCurrentIndex(idx)
            if self.on_settings_changed:
                self.on_settings_changed()
            self.refresh_ui()

    def refresh_ui(self) -> None:
        self.clock_lbl.setText(datetime.now().strftime("%Y-%m-%d  %H:%M:%S"))

        if self.machine.online:
            self.status_pill.setText("● ONLINE")
            self.status_pill.setStyleSheet(f"color: {COLORS['softMint']}; font-weight: 700; font-size: 12px;")
        else:
            self.status_pill.setText("● OFFLINE")
            self.status_pill.setStyleSheet(f"color: {COLORS['inkMuted']}; font-weight: 700; font-size: 12px;")

        meta = CHARACTER_MAP.get(self.machine.active_character, CHARACTERS[0])
        self.char_name_lbl.setText(meta["name"])
        self.char_title_lbl.setText(meta["title"])
        self.char_title_lbl.setStyleSheet(f"color: {meta['trim']}; font-weight: 600; font-size: 12px;")

        pix = self._renderer.portrait_pixmap(meta["id"], size=64)
        if pix is not None:
            self.avatar_lbl.setPixmap(pix)
            self.avatar_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.mood_lbl.setText(f"Mood: {self.machine.mood_label} ({self.machine.happiness}%)")
        self.activity_lbl.setText(f"Activity: {self.machine.activity.value.title()}")
        self.health_lbl.setText(f"System: {self.machine.label}")
        self.inc_val.setText(str(self.machine.open_incidents))
        if self.machine.last_message:
            self.last_event_lbl.setText(self.machine.last_message)

        elapsed = int(time.monotonic() - self._start_time)
        mins, secs = divmod(elapsed, 60)
        hrs, mins = divmod(mins, 60)
        self.uptime_val.setText(f"{hrs:02d}:{mins:02d}:{secs:02d}" if hrs else f"{mins:02d}:{secs:02d}")

        if psutil is not None:
            try:
                self.cpu_val.setText(f"{psutil.cpu_percent(interval=None):.0f}%")
                self.ram_val.setText(f"{psutil.virtual_memory().percent:.0f}%")
            except Exception:
                pass

        current_act = self.machine.activity.value
        for aid, btn in self._act_buttons.items():
            btn.setObjectName("ActiveChip" if aid == current_act else "")
            btn.style().polish(btn)
