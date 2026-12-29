from __future__ import annotations

import math
import webbrowser

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from desktop.companion.state_machine import CatState, CatStateMachine


class FloatingCatWidget(QWidget):
    """Frameless, translucent, draggable always-on-top Sentinel cat companion."""

    def __init__(self, machine: CatStateMachine, dashboard_url: str = "http://localhost:3000") -> None:
        super().__init__()
        self.machine = machine
        self.dashboard_url = dashboard_url.rstrip("/")
        self._drag_offset: QPoint | None = None
        self._press_pos: QPoint | None = None
        self._phase = 0.0

        # Linux/Wayland note: WindowStaysOnTopHint is respected on X11 and compositors that allow it.
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(136, 136)
        self.setToolTip("Sentinel Companion — click to open dashboard, drag to move")

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(80)

    def _animate(self) -> None:
        self._phase += 0.18
        self.machine.blink_tick = (self.machine.blink_tick + 1) % 60
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.globalPosition().toPoint()
            self._drag_offset = self._press_pos - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._press_pos is not None:
            dist = (event.globalPosition().toPoint() - self._press_pos).manhattanLength()
            if dist < 5:
                target = f"{self.dashboard_url}{self.machine.last_link}" if self.machine.last_link else self.dashboard_url
                webbrowser.open(target)
        self._drag_offset = None
        self._press_pos = None

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        accent = QColor(self.machine.accent_color)
        glow = QColor(accent)
        glow.setAlpha(65 if self.machine.state == CatState.CRITICAL else 40)

        # Halo ring reflecting live reliability state
        pulse = 4 * math.sin(self._phase) if self.machine.state in (CatState.CRITICAL, CatState.WORKING) else 0
        p.setBrush(glow)
        p.setPen(QPen(accent, 2.5))
        p.drawEllipse(18 - int(pulse / 2), 18 - int(pulse / 2), 100 + int(pulse), 100 + int(pulse))

        # Animated tail
        tail_swing = math.sin(self._phase * (2.0 if self.machine.state == CatState.SUCCESS else 1.0)) * 10
        tail = QPainterPath()
        tail.moveTo(86, 94)
        tail.cubicTo(116, 96 + tail_swing, 120, 62 + tail_swing, 104, 52 + tail_swing)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#1e293b"), 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawPath(tail)

        # Body & head
        body_color = QColor("#0f172a")
        p.setBrush(body_color)
        p.setPen(QPen(accent, 2))
        p.drawEllipse(38, 66, 56, 42)
        p.drawEllipse(36, 32, 60, 46)

        # Ears
        ear_l = QPainterPath()
        ear_l.moveTo(42, 42)
        ear_l.lineTo(38, 22)
        ear_l.lineTo(56, 34)
        ear_l.closeSubpath()
        p.drawPath(ear_l)

        ear_r = QPainterPath()
        ear_r.moveTo(90, 42)
        ear_r.lineTo(94, 22)
        ear_r.lineTo(76, 34)
        ear_r.closeSubpath()
        p.drawPath(ear_r)

        # Eyes (blink on tick 56..59 or sleep when offline)
        is_blink = self.machine.blink_tick >= 56 or self.machine.state == CatState.OFFLINE
        p.setPen(QPen(accent, 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(accent if not is_blink else Qt.BrushStyle.NoBrush)
        if is_blink:
            p.drawLine(49, 55, 59, 55)
            p.drawLine(73, 55, 83, 55)
        else:
            eye_h = 8 if self.machine.state != CatState.CRITICAL else 10
            p.drawEllipse(50, 50, 8, eye_h)
            p.drawEllipse(74, 50, 8, eye_h)

        # Nose & tiny expression mouth
        p.setBrush(QColor("#f472b6"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(64, 60, 5, 4)

        p.setPen(QPen(QColor("#e2e8f0"), 1.5))
        if self.machine.state == CatState.CRITICAL:
            p.drawArc(60, 65, 13, 8, 0, 180 * 16)
        else:
            p.drawArc(60, 62, 13, 7, 180 * 16, 180 * 16)

        # Status badge dot
        p.setBrush(accent)
        p.setPen(QPen(QColor("#0f172a"), 2))
        p.drawEllipse(94, 92, 16, 16)
        p.end()
