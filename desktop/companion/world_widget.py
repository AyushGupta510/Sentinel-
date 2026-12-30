from __future__ import annotations

import math
import random
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QToolTip, QWidget

from desktop.companion.sprite_renderer import SpriteRenderer
from desktop.companion.state_machine import (
    CatActivity,
    CatStateMachine,
    resolve_animation_pose,
)
from desktop.companion.universe import (
    CHARACTER_MAP,
    CHARACTERS,
    COLORS,
)


@dataclass
class FloatingParticle:
    x: float
    y: float
    vy: float
    life: float
    max_life: float
    text: str
    color: str


class SentinelWorldWidget(QWidget):
    """Multi-layer moonlit futuristic pixel-art universe painted natively in PySide6.

    Features parallax skyline, glowing moon, floating sci-fi platforms with waterfalls,
    pixel trees, glowing flora, clickable environmental objects, shared transparent
    astronaut cat sprite sheets, and subtle interactive particles.
    """

    object_clicked = Signal(str)

    def __init__(
        self,
        machine: CatStateMachine,
        parent: QWidget | None = None,
        *,
        renderer: SpriteRenderer | None = None,
    ) -> None:
        super().__init__(parent)
        self.machine = machine
        self._renderer = renderer or SpriteRenderer()
        self.setMinimumSize(640, 420)
        self.setMouseTracking(True)

        self._phase = 0.0
        self._tick_count = 0
        self._cat_x = 0.48
        self._target_x = 0.48
        self._mouse_nx = 0.0
        self._mouse_ny = 0.0
        self._particles: list[FloatingParticle] = []
        self._stars = [
            (random.Random(i * 17).random(), random.Random(i * 31).random() * 0.56, i % 4 == 0, i * 1.1)
            for i in range(64)
        ]

        self._hotspots: dict[str, QRectF] = {}

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(50)  # smooth 20 FPS, very light CPU usage

    def spawn_burst(self, text: str, color: str = "#FFC66B", count: int = 4) -> None:
        w = max(self.width(), 640)
        h = max(self.height(), 420)
        cx = w * self._cat_x
        cy = h * 0.68
        for i in range(count):
            dx = (i - (count - 1) / 2.0) * 20
            self._particles.append(
                FloatingParticle(
                    x=cx + dx,
                    y=cy - 18,
                    vy=-1.4 - (i % 2) * 0.45,
                    life=1.0,
                    max_life=1.0,
                    text=text,
                    color=color,
                )
            )
        self.update()

    def _tick(self) -> None:
        self._tick_count = (self._tick_count + 1) % 240
        if not self.machine.reduced_motion:
            self._phase += 0.1
        self.machine.blink_tick = (self.machine.blink_tick + 1) % 72

        act = self.machine.activity
        if self.machine.follow_cursor:
            self._cat_x += (self._target_x - self._cat_x) * 0.08
        elif act in (CatActivity.WALKING, CatActivity.RUNNING):
            speed = 0.008 if act == CatActivity.RUNNING else 0.0035
            self._cat_x = 0.48 + math.sin(self._phase * (speed * 90)) * 0.22
        elif act == CatActivity.SLEEPING:
            self._cat_x += (0.24 - self._cat_x) * 0.06
        else:
            self._cat_x += (0.48 - self._cat_x) * 0.04

        alive: list[FloatingParticle] = []
        for pt in self._particles:
            pt.y += pt.vy
            pt.life -= 0.032
            if pt.life > 0:
                alive.append(pt)
        self._particles = alive
        self.update()

    def mouseMoveEvent(self, event) -> None:
        w = max(self.width(), 1)
        h = max(self.height(), 1)
        pos = event.position()
        self._mouse_nx = (pos.x() / w) - 0.5
        self._mouse_ny = (pos.y() / h) - 0.5
        if self.machine.follow_cursor:
            self._target_x = max(0.14, min(0.86, pos.x() / w))

        hints = {
            "lighthouse": "Health Lighthouse — click to open web dashboard",
            "terminal": "Agent Terminal — click to check incidents",
            "bed": "Rest Pod — click to toggle sleep",
            "bowl": "Star Treat Bowl — click to feed treat",
            "main_cat": f"{self.machine.active_character.title()} — click to pet!",
        }
        for name, rect in self._hotspots.items():
            if rect.contains(pos):
                self.setCursor(Qt.CursorShape.PointingHandCursor)
                QToolTip.showText(event.globalPosition().toPoint(), hints.get(name, name), self)
                return
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        for name, rect in self._hotspots.items():
            if rect.contains(pos):
                if name == "main_cat":
                    self.machine.pet()
                    self.spawn_burst("♥", "#E77B99", 5)
                elif name == "bowl":
                    self.machine.feed_treat()
                    self.spawn_burst("★", "#FFC66B", 5)
                elif name == "bed":
                    self.machine.toggle_sleep()
                    self.spawn_burst("z", "#779CFF", 3)
                self.object_clicked.emit(name)
                self.update()
                return

    def _draw_sprite(self, p: QPainter, cat_id: str, pose: str, rect: QRectF) -> None:
        self._renderer.draw_pose(p, cat_id, pose, rect)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = self.width()
        h = self.height()
        px_shift = -self._mouse_nx * 14 if not self.machine.reduced_motion else 0.0
        py_shift = -self._mouse_ny * 8 if not self.machine.reduced_motion else 0.0

        # 1. Deep navy-to-violet moonlit sky gradient
        sky = QLinearGradient(0, 0, 0, h * 0.72)
        sky.addColorStop(0.0, QColor(COLORS["midnightNavy"]))
        sky.addColorStop(0.38, QColor(COLORS["deepIndigo"]))
        sky.addColorStop(0.72, QColor(COLORS["darkPurple"]))
        sky.addColorStop(1.0, QColor("#543269"))
        p.fillRect(0, 0, w, h, sky)

        # 2. Twinkling stars
        for sx, sy, big, ph in self._stars:
            tw = 0.5 + 0.5 * math.sin(self._phase * 1.4 + ph)
            c = QColor(COLORS["inkPrimary"])
            c.setAlphaF(0.35 + tw * 0.6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            sz = 3 if big else 2
            p.drawRect(int(sx * w + px_shift * 0.25), int(sy * h + py_shift * 0.25), sz, sz)

        # 3. Glowing Moon
        mx, my = w * 0.78 + px_shift * 0.3, h * 0.18 + py_shift * 0.25
        moon_glow = QRadialGradient(mx, my, 82)
        moon_glow.addColorStop(0.0, QColor(255, 226, 168, 95))
        moon_glow.addColorStop(0.55, QColor(167, 121, 239, 34))
        moon_glow.addColorStop(1.0, QColor(167, 121, 239, 0))
        p.setBrush(moon_glow)
        p.drawEllipse(QPointF(mx, my), 82, 82)
        p.setBrush(QColor("#FFF2CE"))
        p.drawEllipse(QPointF(mx, my), 30, 30)
        p.setBrush(QColor(COLORS["deepIndigo"]))
        p.drawEllipse(QPointF(mx + 10, my - 6), 24, 24)

        # 4. Distant neon city skyline (parallax layer)
        skyline_y = h * 0.68
        p.setBrush(QColor("#141935"))
        buildings = [
            (0.03, 0.06, 0.22), (0.10, 0.07, 0.32), (0.18, 0.05, 0.19),
            (0.26, 0.08, 0.28), (0.37, 0.06, 0.21), (0.60, 0.07, 0.26),
            (0.69, 0.08, 0.36), (0.79, 0.06, 0.24), (0.87, 0.09, 0.30),
        ]
        for bx, bw, bh in buildings:
            rx = bx * w + px_shift * 0.5
            rw = bw * w
            rh = bh * h
            ry = skyline_y - rh
            p.setBrush(QColor("#141A33"))
            p.drawRect(QRectF(rx, ry, rw, rh + 24))
            # Neon roof accent
            p.setBrush(QColor(COLORS["electricCyan"] if int(bx * 100) % 2 == 0 else COLORS["violet"]))
            p.drawRect(QRectF(rx, ry, rw, 3))
            # Tiny lit windows
            p.setBrush(QColor(COLORS["goldenYellow"]))
            for row in range(3):
                for col in range(2):
                    if (row + col + int(bx * 20)) % 2 == 0:
                        p.drawRect(QRectF(rx + 8 + col * (rw * 0.42), ry + 14 + row * 22, 6, 8))

        # 5. Floating sci-fi platforms with glowing thrusters & animated waterfalls
        float_bob_l = math.sin(self._phase * 0.7) * 5
        float_bob_r = math.cos(self._phase * 0.65) * 6

        # Left floating platform (Nova hangs out here!)
        lp = QRectF(w * 0.08 + px_shift * 0.7, h * 0.42 + float_bob_l, w * 0.20, 18)
        p.setBrush(QColor("#22284F"))
        p.setPen(QPen(QColor(COLORS["electricBlue"]), 1.5))
        p.drawRoundedRect(lp, 4, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(COLORS["neonTurquoise"]))
        p.drawRect(QRectF(lp.x() + 14, lp.bottom(), lp.width() - 28, 4))
        # Animated waterfall dropping from left platform
        wf_x = lp.x() + lp.width() * 0.52
        wf_grad = QLinearGradient(wf_x, lp.bottom() + 4, wf_x, h * 0.78)
        wf_grad.addColorStop(0.0, QColor(84, 230, 208, 175))
        wf_grad.addColorStop(1.0, QColor(119, 156, 255, 20))
        p.setBrush(wf_grad)
        p.drawRect(QRectF(wf_x, lp.bottom() + 4, 14, h * 0.78 - lp.bottom()))
        # Companion cat on left platform (exact 2x nearest-neighbor scale = 64x64)
        left_cat = "nova" if self.machine.active_character != "nova" else "sentinel"
        self._draw_sprite(p, left_cat, "investigating", QRectF(round(lp.center().x() - 32), round(lp.top() - 62), 64, 64))

        # Right floating platform (Byte / Luna hangs out here!)
        rp = QRectF(w * 0.72 + px_shift * 0.7, h * 0.39 + float_bob_r, w * 0.20, 18)
        p.setBrush(QColor("#22284F"))
        p.setPen(QPen(QColor(COLORS["goldenYellow"]), 1.5))
        p.drawRoundedRect(rp, 4, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(COLORS["sunsetOrange"]))
        p.drawRect(QRectF(rp.x() + 16, rp.bottom(), rp.width() - 32, 4))
        right_cat = "byte" if self.machine.active_character != "byte" else "luna"
        self._draw_sprite(p, right_cat, "thinking", QRectF(round(rp.center().x() - 32), round(rp.top() - 62), 64, 64))

        # 6. Main Foreground Cliffside Deck & Shimmering Horizon Band
        deck_y = h * 0.74
        p.setBrush(QColor("#171B38"))
        p.drawRect(QRectF(0, deck_y, w, h - deck_y))
        p.setBrush(QColor(COLORS["neonTurquoise"]))
        p.drawRect(QRectF(0, deck_y, w, 3))

        # Pixel-art glowing flora & trees along deck edges
        for tx in (0.06, 0.14, 0.85, 0.92):
            bx = w * tx
            p.setBrush(QColor("#2C224A"))
            p.drawRect(QRectF(bx - 5, deck_y - 42, 10, 42))
            p.setBrush(QColor(COLORS["softMint"] if tx < 0.5 else COLORS["violet"]))
            p.drawEllipse(QPointF(bx, deck_y - 50), 22, 18)
            p.setBrush(QColor(COLORS["neonTurquoise"] if tx < 0.5 else COLORS["coralPink"]))
            p.drawEllipse(QPointF(bx + 6, deck_y - 54), 11, 9)

        # 7. Interactive Lighthouse (right mid-ground)
        lh_x = w * 0.78
        lh_rect = QRectF(lh_x - 18, deck_y - 108, 36, 108)
        self._hotspots["lighthouse"] = lh_rect
        p.setBrush(QColor("#EDF2FA"))
        p.drawRect(QRectF(lh_x - 12, deck_y - 90, 24, 90))
        p.setBrush(QColor(COLORS["coralPink"]))
        p.drawRect(QRectF(lh_x - 12, deck_y - 68, 24, 14))
        p.drawRect(QRectF(lh_x - 12, deck_y - 36, 24, 14))
        beacon_col = QColor(self.machine.accent_color)
        p.setBrush(beacon_col)
        p.drawRect(QRectF(lh_x - 11, deck_y - 104, 22, 14))
        # Sweeping beam
        beam_dir = -1 if math.sin(self._phase * 0.55) >= 0 else 1
        beam = QPainterPath()
        beam.moveTo(lh_x, deck_y - 97)
        beam.lineTo(lh_x + beam_dir * 220, deck_y - 138)
        beam.lineTo(lh_x + beam_dir * 220, deck_y - 66)
        beam.closeSubpath()
        bc = QColor(beacon_col)
        bc.setAlpha(42)
        p.setBrush(bc)
        p.drawPath(beam)

        # 8. Interactive Rest Bed (left)
        bed_rect = QRectF(w * 0.19, deck_y - 22, 74, 24)
        self._hotspots["bed"] = bed_rect
        p.setBrush(QColor("#2D2554"))
        p.setPen(QPen(QColor(COLORS["violet"]), 1.5))
        p.drawRoundedRect(bed_rect, 6, 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#F5F7FF"))
        p.drawRoundedRect(QRectF(bed_rect.x() + 6, bed_rect.y() + 4, 18, 12), 4, 4)

        # 9. Interactive Treat Bowl (left-center)
        bowl_rect = QRectF(w * 0.34, deck_y - 16, 42, 18)
        self._hotspots["bowl"] = bowl_rect
        p.setBrush(QColor(COLORS["sunsetOrange"]))
        p.drawRoundedRect(bowl_rect, 5, 5)
        p.setBrush(QColor(COLORS["goldenYellow"]))
        p.drawEllipse(QPointF(bowl_rect.center().x(), bowl_rect.y() + 2), 14, 5)

        # 10. Interactive Agent Monitoring Terminal (right-center)
        term_rect = QRectF(w * 0.61, deck_y - 66, 68, 66)
        self._hotspots["terminal"] = term_rect
        p.setBrush(QColor("#22284F"))
        p.setPen(QPen(QColor(COLORS["electricCyan"]), 1.5))
        p.drawRoundedRect(QRectF(term_rect.x(), term_rect.y() + 4, 64, 44), 4, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#10182B"))
        p.drawRect(QRectF(term_rect.x() + 6, term_rect.y() + 10, 52, 32))
        # Animated live telemetry bars inside CRT screen
        bar_cols = [COLORS["electricCyan"], COLORS["softMint"], COLORS["goldenYellow"], COLORS["coralPink"]]
        for bi in range(4):
            bh = 8 + abs(math.sin(self._phase * 1.4 + bi)) * 18
            p.setBrush(QColor(bar_cols[bi]))
            p.drawRect(QRectF(term_rect.x() + 12 + bi * 11, term_rect.y() + 38 - bh, 7, bh))
        p.setBrush(QColor("#333A66"))
        p.drawRect(QRectF(term_rect.x() + 22, term_rect.y() + 48, 20, 18))

        # 11. Primary Interactive Astronaut Cat (exact 4x native frame size = 128x128)
        cat_act = self.machine.activity
        pose = resolve_animation_pose(
            cat_act,
            self._tick_count,
            self.machine.blink_tick,
            reduced_motion=self.machine.reduced_motion,
        )
        bob = 0
        if not self.machine.reduced_motion:
            bob = round(
                abs(math.sin(self._phase * 2.4)) * -10
                if cat_act in (CatActivity.EXCITED, CatActivity.CELEBRATING)
                else math.sin(self._phase * 1.6) * 3
            )
        cat_size = 128
        cat_rect = QRectF(round(w * self._cat_x - cat_size / 2), round(deck_y - cat_size + 10 + bob), cat_size, cat_size)
        self._hotspots["main_cat"] = cat_rect

        # Subtle ground shadow & accent halo
        p.setBrush(QColor(16, 24, 43, 120))
        p.drawEllipse(QPointF(cat_rect.center().x(), deck_y + 4), 38, 8)
        cat_meta = CHARACTER_MAP.get(self.machine.active_character, CHARACTERS[0])
        halo_c = QColor(cat_meta.get("trim", COLORS["electricCyan"]))
        halo_c.setAlpha(45)
        p.setBrush(halo_c)
        p.drawEllipse(QPointF(cat_rect.center().x(), cat_rect.center().y() + 4), 54, 48)

        self._draw_sprite(p, self.machine.active_character, pose, cat_rect)

        # 12. Floating particles (hearts, stars, zZz)
        font = p.font()
        font.setPointSize(14)
        font.setBold(True)
        p.setFont(font)
        for pt in self._particles:
            c = QColor(pt.color)
            c.setAlphaF(max(0.0, min(1.0, pt.life)))
            p.setPen(c)
            p.drawText(QPointF(pt.x, pt.y), pt.text)

        # 13. Subtle action toast at bottom-left inside world
        if self.machine.last_action_text:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(16, 24, 43, 225))
            p.drawRoundedRect(QRectF(16, h - 42, min(320, w - 32), 28), 6, 6)
            p.setPen(QColor(COLORS["electricCyan"]))
            f2 = p.font()
            f2.setPointSize(10)
            f2.setBold(True)
            p.setFont(f2)
            p.drawText(
                QRectF(26, h - 42, min(300, w - 52), 28),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self.machine.last_action_text,
            )

        p.end()
