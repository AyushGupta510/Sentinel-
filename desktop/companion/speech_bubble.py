from __future__ import annotations

import webbrowser

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from desktop.companion.desktop_controller import (
    RectBox,
    compute_bubble_position,
    select_screen_bounds,
)
from desktop.companion.notification_controller import BubbleItem
from desktop.companion.universe import COLORS

SEVERITY_COLORS: dict[str, str] = {
    "critical": COLORS["coralPink"],
    "warning": COLORS["sunsetOrange"],
    "success": COLORS["softMint"],
    "info": COLORS["electricCyan"],
}

POINTER_SIZE = 9
BUBBLE_MAX_WIDTH = 296
BUBBLE_MIN_WIDTH = 216


class SpeechBubbleWidget(QWidget):
    """Pixel-inspired frameless speech bubble with directional pointer and controlled animations."""

    dismiss_requested = Signal(bool)  # True when user-initiated (acknowledge / close)

    def __init__(
        self,
        *,
        dashboard_url: str = "http://localhost:3000",
        always_on_top: bool = True,
        reduced_motion: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.dashboard_url = dashboard_url.rstrip("/")
        self._always_on_top = bool(always_on_top)
        self._reduced_motion = bool(reduced_motion)
        self._item: BubbleItem | None = None
        self._queued_count = 0
        self._pointer_side = "bottom"
        self._pointer_offset = 48
        self._last_cat_rect: RectBox | None = None

        self._apply_window_flags()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setMinimumWidth(BUBBLE_MIN_WIDTH)
        self.setMaximumWidth(BUBBLE_MAX_WIDTH)

        outer = QVBoxLayout(self)
        self._outer_layout = outer
        outer.setContentsMargins(12, 10, 12, 10 + POINTER_SIZE)
        outer.setSpacing(5)

        header = QHBoxLayout()
        header.setSpacing(6)

        self.tag_lbl = QLabel("INFO")
        self.tag_lbl.setStyleSheet(
            f"font-family: 'JetBrains Mono', monospace; font-size: 10px; font-weight: 700; "
            f"letter-spacing: 0.8px; color: {COLORS['electricCyan']};"
        )
        header.addWidget(self.tag_lbl)

        self.queue_lbl = QLabel("")
        self.queue_lbl.setStyleSheet(
            f"font-family: 'JetBrains Mono', monospace; font-size: 10px; color: {COLORS['inkMuted']};"
        )
        header.addWidget(self.queue_lbl)
        header.addStretch()

        self.close_btn = QPushButton("×")
        self.close_btn.setFixedSize(20, 20)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setToolTip("Dismiss notification")
        self.close_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {COLORS['inkMuted']}; "
            f"border: none; font-size: 14px; font-weight: 700; padding: 0; }}"
            f"QPushButton:hover {{ color: {COLORS['inkPrimary']}; }}"
        )
        self.close_btn.clicked.connect(lambda: self._emit_dismiss(user_initiated=True))
        header.addWidget(self.close_btn)
        outer.addLayout(header)

        self.title_lbl = QLabel("")
        self.title_lbl.setWordWrap(True)
        self.title_lbl.setStyleSheet(
            f"color: {COLORS['inkPrimary']}; font-family: 'Inter', 'Segoe UI', sans-serif; "
            f"font-size: 12px; font-weight: 700;"
        )
        outer.addWidget(self.title_lbl)

        self.body_lbl = QLabel("")
        self.body_lbl.setWordWrap(True)
        self.body_lbl.setStyleSheet(
            f"color: {COLORS['inkSecondary']}; font-family: 'Inter', 'Segoe UI', sans-serif; "
            f"font-size: 11px; font-weight: 400;"
        )
        outer.addWidget(self.body_lbl)

        footer = QHBoxLayout()
        footer.setSpacing(6)
        self.open_btn = QPushButton("Open →")
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_btn.setStyleSheet(
            f"QPushButton {{ background: {COLORS['surfaceElevated']}; color: {COLORS['electricCyan']}; "
            f"border: 1px solid {COLORS['borderStrong']}; border-radius: 3px; "
            f"padding: 3px 8px; font-size: 10px; font-weight: 600; }}"
            f"QPushButton:hover {{ border-color: {COLORS['electricCyan']}; }}"
        )
        self.open_btn.clicked.connect(self._open_link)
        footer.addWidget(self.open_btn)
        footer.addStretch()

        self.ack_btn = QPushButton("Acknowledge")
        self.ack_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ack_btn.setStyleSheet(
            f"QPushButton {{ background: {COLORS['coralPink']}; color: {COLORS['midnightNavy']}; "
            f"border: 1px solid #F7B5C6; border-radius: 3px; "
            f"padding: 3px 9px; font-size: 10px; font-weight: 700; }}"
            f"QPushButton:hover {{ background: #F09AB1; }}"
        )
        self.ack_btn.clicked.connect(lambda: self._emit_dismiss(user_initiated=True))
        footer.addWidget(self.ack_btn)
        outer.addLayout(footer)

        self._auto_timer = QTimer(self)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.timeout.connect(lambda: self._emit_dismiss(user_initiated=False))

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(180)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim.finished.connect(self._on_fade_finished)
        self._fading_out = False

    def _apply_window_flags(self) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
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

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced_motion = bool(reduced)

    def set_dashboard_url(self, url: str) -> None:
        self.dashboard_url = url.rstrip("/")

    @property
    def current_item(self) -> BubbleItem | None:
        return self._item

    def _accent(self) -> str:
        if self._item is None:
            return COLORS["electricCyan"]
        return SEVERITY_COLORS.get(self._item.severity, COLORS["electricCyan"])

    def _update_margins_for_pointer(self) -> None:
        left, top, right, bottom = 12, 10, 12, 10
        if self._pointer_side == "bottom":
            bottom += POINTER_SIZE
        elif self._pointer_side == "top":
            top += POINTER_SIZE
        elif self._pointer_side == "left":
            left += POINTER_SIZE
        elif self._pointer_side == "right":
            right += POINTER_SIZE
        self._outer_layout.setContentsMargins(left, top, right, bottom)

    def _available_screens(self) -> list[RectBox]:
        boxes: list[RectBox] = []
        for scr in QApplication.screens():
            g = scr.availableGeometry()
            boxes.append(RectBox(g.x(), g.y(), g.width(), g.height()))
        return boxes

    def anchor_to(self, cat_rect: RectBox) -> None:
        self._last_cat_rect = cat_rect
        self.adjustSize()
        bw = max(BUBBLE_MIN_WIDTH, min(BUBBLE_MAX_WIDTH, self.sizeHint().width()))
        bh = self.sizeHint().height()
        bounds = select_screen_bounds(
            self._available_screens(), cat_rect.center_x, cat_rect.center_y
        )
        bx, by, side, offset = compute_bubble_position(cat_rect, bw, bh, bounds)
        changed_side = side != self._pointer_side
        self._pointer_side = side
        self._pointer_offset = offset
        if changed_side:
            self._update_margins_for_pointer()
            self.adjustSize()
            bh = self.sizeHint().height()
            bx, by, side, offset = compute_bubble_position(cat_rect, bw, bh, bounds)
            self._pointer_side = side
            self._pointer_offset = offset
        self.resize(bw, bh)
        self.move(bx, by)
        self.update()

    def present(self, item: BubbleItem, cat_rect: RectBox, *, queued_count: int = 0) -> None:
        self._item = item
        self._queued_count = max(0, int(queued_count))
        accent = self._accent()

        self.tag_lbl.setText(item.severity_label)
        self.tag_lbl.setStyleSheet(
            f"font-family: 'JetBrains Mono', monospace; font-size: 10px; font-weight: 700; "
            f"letter-spacing: 0.8px; color: {accent};"
        )
        self.queue_lbl.setText(f"+{self._queued_count} queued" if self._queued_count > 0 else "")
        self.title_lbl.setText(item.title)
        self.body_lbl.setText(item.body)
        self.body_lbl.setVisible(bool(item.body))
        self.open_btn.setVisible(bool(item.link))
        self.ack_btn.setVisible(item.persistent)

        self._update_margins_for_pointer()
        self.anchor_to(cat_rect)

        self._auto_timer.stop()
        if not item.persistent and item.duration_ms > 0:
            self._auto_timer.start(item.duration_ms)

        self._fading_out = False
        self._fade_anim.stop()
        if self._reduced_motion:
            self.setWindowOpacity(1.0)
            self.show()
        else:
            self.setWindowOpacity(0.0)
            self.show()
            self._fade_anim.setStartValue(0.0)
            self._fade_anim.setEndValue(1.0)
            self._fade_anim.start()

    def update_queue_count(self, queued_count: int) -> None:
        self._queued_count = max(0, int(queued_count))
        self.queue_lbl.setText(f"+{self._queued_count} queued" if self._queued_count > 0 else "")

    def hide_bubble(self) -> None:
        self._auto_timer.stop()
        self._item = None
        if not self.isVisible():
            return
        if self._reduced_motion:
            self.hide()
            return
        self._fading_out = True
        self._fade_anim.stop()
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.start()

    def stop_timers(self) -> None:
        self._auto_timer.stop()
        self._fade_anim.stop()

    def _on_fade_finished(self) -> None:
        if self._fading_out:
            self._fading_out = False
            self.hide()

    def _emit_dismiss(self, *, user_initiated: bool) -> None:
        if self._item is not None and self._item.persistent and not user_initiated:
            return
        self._auto_timer.stop()
        self.dismiss_requested.emit(user_initiated)

    def _open_link(self) -> None:
        if not self._item or not self._item.link:
            return
        link = self._item.link
        target = link if link.startswith(("http://", "https://")) else f"{self.dashboard_url}{link}"
        webbrowser.open(target)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        accent = QColor(self._accent())
        bg = QColor(COLORS["surfaceCard"])
        bg.setAlpha(246)

        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        if self._pointer_side == "bottom":
            rect.setBottom(rect.bottom() - POINTER_SIZE)
        elif self._pointer_side == "top":
            rect.setTop(rect.top() + POINTER_SIZE)
        elif self._pointer_side == "left":
            rect.setLeft(rect.left() + POINTER_SIZE)
        elif self._pointer_side == "right":
            rect.setRight(rect.right() - POINTER_SIZE)

        # Crisp pixel-inspired card with slight rounded corners.
        path = QPainterPath()
        path.addRoundedRect(rect, 4, 4)

        p.setPen(QPen(accent, 2))
        p.setBrush(bg)
        p.drawPath(path)

        # Subtle severity top accent stripe.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(accent)
        p.drawRect(QRectF(rect.x() + 2, rect.y() + 1, rect.width() - 4, 2))

        # Directional pointer triangle aimed at the companion sprite.
        off = float(self._pointer_offset)
        if self._pointer_side == "bottom":
            pts = [
                QPointF(off - 7, rect.bottom() - 1),
                QPointF(off, rect.bottom() + POINTER_SIZE),
                QPointF(off + 7, rect.bottom() - 1),
            ]
        elif self._pointer_side == "top":
            pts = [
                QPointF(off - 7, rect.top() + 1),
                QPointF(off, rect.top() - POINTER_SIZE),
                QPointF(off + 7, rect.top() + 1),
            ]
        elif self._pointer_side == "left":
            pts = [
                QPointF(rect.left() + 1, off - 7),
                QPointF(rect.left() - POINTER_SIZE, off),
                QPointF(rect.left() + 1, off + 7),
            ]
        else:
            pts = [
                QPointF(rect.right() - 1, off - 7),
                QPointF(rect.right() + POINTER_SIZE, off),
                QPointF(rect.right() - 1, off + 7),
            ]

        tri = QPolygonF(pts)
        p.setBrush(bg)
        p.setPen(QPen(accent, 2))
        p.drawPolygon(tri)

        # Cover internal seam so pointer blends cleanly into bubble body.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        if self._pointer_side == "bottom":
            p.drawRect(QRectF(off - 5, rect.bottom() - 3, 10, 4))
        elif self._pointer_side == "top":
            p.drawRect(QRectF(off - 5, rect.top() - 1, 10, 4))
        elif self._pointer_side == "left":
            p.drawRect(QRectF(rect.left() - 1, off - 5, 4, 10))
        else:
            p.drawRect(QRectF(rect.right() - 3, off - 5, 4, 10))
        p.end()
