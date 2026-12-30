from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from desktop.companion.animation_controller import AnimationController
from desktop.companion.desktop_controller import (
    DragController,
    RectBox,
    clamp_to_bounds,
    select_screen_bounds,
)
from desktop.companion.sprite_renderer import SpriteRenderer
from desktop.companion.state_machine import CatStateMachine
from desktop.companion.universe import CHARACTER_MAP, COLORS

PADDING = 16  # 8px margin on each side around exact integer-scaled sprite
DEFAULT_SPRITE_DRAW_SIZE = 128  # Exact 4x nearest-neighbor scale of 32x32 sprite


class FloatingCatWidget(QWidget):
    """Frameless, translucent, draggable always-on-top Sentinel astronaut cat companion."""

    clicked = Signal()
    moved = Signal(object)  # emits RectBox of current window geometry
    position_committed = Signal(int, int)  # emitted only when drag ends

    def __init__(
        self,
        machine: CatStateMachine,
        dashboard_url: str = "http://localhost:3000",
        *,
        renderer: SpriteRenderer | None = None,
        animator: AnimationController | None = None,
        sprite_scale: int = 4,
        always_on_top: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.machine = machine
        self.dashboard_url = dashboard_url.rstrip("/")
        self._renderer = renderer or SpriteRenderer()
        self.animator = animator or AnimationController(machine)
        self._drag = DragController(drag_threshold=5)
        self._context_menu: QMenu | None = None
        self._always_on_top = bool(always_on_top)
        self._sprite_scale = max(2, min(6, int(sprite_scale)))
        self._sprite_size = 32 * self._sprite_scale
        self._frame = self.animator.step()

        self._apply_window_flags()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(self._sprite_size + PADDING, self._sprite_size + PADDING)
        self.update_tooltip()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(65)  # ~15 FPS, very light CPU usage

    def _apply_window_flags(self) -> None:
        # Linux/Wayland note: WindowStaysOnTopHint is respected on X11 and compositors that allow it.
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self._always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    @property
    def always_on_top(self) -> bool:
        return self._always_on_top

    @property
    def sprite_scale(self) -> int:
        return self._sprite_scale

    def set_sprite_scale(self, scale: int) -> None:
        clamped = max(2, min(6, int(scale)))
        if clamped == self._sprite_scale:
            return
        self._sprite_scale = clamped
        self._sprite_size = 32 * clamped
        self.setFixedSize(self._sprite_size + PADDING, self._sprite_size + PADDING)
        self.clamp_to_screen()
        self.moved.emit(self.rect_box())
        self.update()

    def set_always_on_top(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled == self._always_on_top:
            return
        was_visible = self.isVisible()
        self._always_on_top = enabled
        self._apply_window_flags()
        if was_visible:
            self.show()

    def set_context_menu(self, menu: QMenu | None) -> None:
        self._context_menu = menu

    def rect_box(self) -> RectBox:
        g = self.frameGeometry()
        return RectBox(g.x(), g.y(), g.width(), g.height())

    def _available_screens(self) -> list[RectBox]:
        boxes: list[RectBox] = []
        for scr in QApplication.screens():
            g = scr.availableGeometry()
            boxes.append(RectBox(g.x(), g.y(), g.width(), g.height()))
        return boxes

    def clamp_to_screen(self, x: int | None = None, y: int | None = None) -> tuple[int, int]:
        tx = self.x() if x is None else int(x)
        ty = self.y() if y is None else int(y)
        cx = tx + self.width() // 2
        cy = ty + self.height() // 2
        bounds = select_screen_bounds(self._available_screens(), cx, cy)
        nx, ny = clamp_to_bounds(tx, ty, self.width(), self.height(), bounds, margin=8)
        self.move(nx, ny)
        return nx, ny

    def update_tooltip(self) -> None:
        meta = CHARACTER_MAP.get(self.machine.active_character, CHARACTER_MAP["sentinel"])
        inc_note = (
            f" · {self.machine.open_incidents} open incident(s)"
            if self.machine.open_incidents > 0
            else ""
        )
        self.setToolTip(
            f"{meta['name']} ({meta['title']}) — {self.machine.label}{inc_note}\n"
            "Click to interact · Drag to move · Right-click for menu"
        )

    def refresh(self) -> None:
        self._frame = self.animator.step()
        self.update_tooltip()
        self.update()

    def stop_timers(self) -> None:
        self._timer.stop()

    def _animate(self) -> None:
        self._frame = self.animator.step()
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.globalPosition().toPoint()
            self._drag.begin(pos.x(), pos.y(), self.x(), self.y())
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton and self._context_menu is not None:
            self._context_menu.exec(event.globalPosition().toPoint())
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag.active and (event.buttons() & Qt.MouseButton.LeftButton):
            pos = event.globalPosition().toPoint()
            is_dragging, target_x, target_y, dx = self._drag.update(pos.x(), pos.y())
            if is_dragging:
                self.machine.set_dragging(True)
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.animator.notify_movement(dx)
                self.clamp_to_screen(target_x, target_y)
                self.moved.emit(self.rect_box())
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            was_click, was_drag = self._drag.end()
            self.machine.set_dragging(False)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            if was_drag:
                nx, ny = self.clamp_to_screen()
                self.position_committed.emit(nx, ny)
                self.moved.emit(self.rect_box())
            elif was_click:
                self.clicked.emit()
            event.accept()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        w = self.width()
        h = self.height()
        accent = QColor(self.machine.accent_color)

        # Subtle ground shadow anchored under sprite.
        shadow = QColor(COLORS["midnightNavy"])
        shadow.setAlpha(105)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(shadow)
        shadow_w = max(44, self._sprite_size - 48)
        p.drawEllipse((w - shadow_w) // 2, h - 14, shadow_w, 8)

        # Crisp nearest-neighbor sprite rendered via shared SpriteRenderer.
        sprite_x = (w - self._sprite_size) // 2 + self._frame.offset_x
        sprite_y = 6 + self._frame.offset_y
        sprite_rect = QRectF(sprite_x, sprite_y, self._sprite_size, self._sprite_size)
        self._renderer.draw_pose(
            p,
            self.machine.active_character,
            self._frame.pose,
            sprite_rect,
            flip_x=self._frame.flip_x,
        )

        # Restrained operational health status dot (always reflects real CatState).
        dot_size = 13
        dot_x = w - dot_size - 10
        dot_y = h - dot_size - 10
        dot_border = QColor(COLORS["midnightNavy"])
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setBrush(accent)
        p.setPen(QPen(dot_border, 2))
        p.drawEllipse(dot_x, dot_y, dot_size, dot_size)

        if self.machine.quiet_mode or self.machine.paused:
            p.setPen(QPen(dot_border, 1.8))
            p.drawLine(dot_x + 4, dot_y + 4, dot_x + 4, dot_y + dot_size - 4)
            p.drawLine(dot_x + dot_size - 4, dot_y + 4, dot_x + dot_size - 4, dot_y + dot_size - 4)
        p.end()
