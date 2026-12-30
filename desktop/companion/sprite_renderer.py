from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap

from desktop.companion.universe import (
    CHARACTERS,
    FRAME_COUNT,
    POSE_INDEX,
    portrait_path,
    resolve_character_id,
    sprite_sheet_path,
)


class SpriteRenderer:
    """Canonical nearest-neighbor sprite sheet & portrait renderer for Sentinel's astronaut cats."""

    def __init__(self, frame_count: int = FRAME_COUNT) -> None:
        self.frame_count = max(1, int(frame_count))
        self._sheets: dict[str, QPixmap] = {}
        self._portraits: dict[str, QPixmap] = {}

    def available_characters(self) -> list[str]:
        return [str(c["id"]) for c in CHARACTERS]

    def _get_sheet(self, cat_id: str) -> QPixmap | None:
        resolved = resolve_character_id(cat_id)
        if resolved in self._sheets:
            sheet = self._sheets[resolved]
            return None if sheet.isNull() else sheet
        path = sprite_sheet_path(resolved)
        if not path.exists():
            return None
        pix = QPixmap(str(path))
        if pix.isNull() or pix.width() < self.frame_count or pix.height() <= 0:
            return None
        if pix.width() % self.frame_count != 0:
            return None
        self._sheets[resolved] = pix
        return pix

    def _get_portrait(self, cat_id: str) -> QPixmap | None:
        resolved = resolve_character_id(cat_id)
        if resolved in self._portraits:
            pix = self._portraits[resolved]
            return None if pix.isNull() else pix
        path = portrait_path(resolved)
        if not path.exists():
            return None
        pix = QPixmap(str(path))
        if pix.isNull():
            return None
        self._portraits[resolved] = pix
        return pix

    def has_sprite(self, cat_id: str) -> bool:
        return self._get_sheet(cat_id) is not None

    def frame_size(self, cat_id: str = "sentinel") -> tuple[int, int]:
        sheet = self._get_sheet(cat_id)
        if sheet is None:
            return (0, 0)
        return (sheet.width() // self.frame_count, sheet.height())

    def frame_pixmap(self, cat_id: str, pose: str, size: int | None = None) -> QPixmap | None:
        sheet = self._get_sheet(cat_id)
        if sheet is None:
            return None
        idx = POSE_INDEX.get(str(pose).lower(), 0)
        fw = sheet.width() // self.frame_count
        fh = sheet.height()
        frame = sheet.copy(idx * fw, 0, fw, fh)
        if size is not None and size > 0 and (frame.width() != size or frame.height() != size):
            return frame.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
        return frame

    def portrait_pixmap(self, cat_id: str, size: int | None = None) -> QPixmap | None:
        pix = self._get_portrait(cat_id)
        if pix is None:
            return None
        if size is not None and size > 0 and (pix.width() != size or pix.height() != size):
            return pix.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
        return pix

    def draw_pose(
        self,
        painter: QPainter,
        cat_id: str,
        pose: str,
        rect: QRectF,
        *,
        flip_x: bool = False,
    ) -> bool:
        """Draw a single pose frame using crisp nearest-neighbor scaling and alpha transparency."""
        sheet = self._get_sheet(cat_id)
        if sheet is None:
            return False
        idx = POSE_INDEX.get(str(pose).lower(), 0)
        fw = sheet.width() // self.frame_count
        fh = sheet.height()
        src = QRectF(idx * fw, 0, fw, fh)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        if flip_x:
            painter.translate(rect.x() + rect.width(), rect.y())
            painter.scale(-1.0, 1.0)
            painter.drawPixmap(QRectF(0, 0, rect.width(), rect.height()), sheet, src)
        else:
            painter.drawPixmap(rect, sheet, src)
        painter.restore()
        return True
