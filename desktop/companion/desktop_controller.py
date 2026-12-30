from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RectBox:
    """Toolkit-agnostic integer rectangle for multi-monitor clamping and anchoring."""

    x: int
    y: int
    width: int
    height: int

    @property
    def left(self) -> int:
        return self.x

    @property
    def top(self) -> int:
        return self.y

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    @property
    def center_x(self) -> int:
        return self.x + self.width // 2

    @property
    def center_y(self) -> int:
        return self.y + self.height // 2

    def contains(self, px: int, py: int) -> bool:
        return self.left <= px < self.right and self.top <= py < self.bottom


def select_screen_bounds(screens: list[RectBox], px: int, py: int) -> RectBox:
    """Select the monitor containing (px, py), falling back to the primary (first) screen."""
    if not screens:
        return RectBox(0, 0, 1920, 1080)
    for box in screens:
        if box.contains(px, py):
            return box
    return screens[0]


def clamp_to_bounds(
    x: int,
    y: int,
    width: int,
    height: int,
    bounds: RectBox,
    margin: int = 8,
) -> tuple[int, int]:
    """Clamp a window's top-left coordinates so it stays fully within screen bounds."""
    min_x = bounds.left + margin
    min_y = bounds.top + margin
    max_x = max(min_x, bounds.right - width - margin)
    max_y = max(min_y, bounds.bottom - height - margin)
    return (max(min_x, min(max_x, int(x))), max(min_y, min(max_y, int(y))))


def default_companion_position(
    width: int,
    height: int,
    primary_bounds: RectBox,
    margin: int = 24,
) -> tuple[int, int]:
    """Default bottom-right corner landing position for first launch."""
    x = primary_bounds.right - width - margin
    y = primary_bounds.bottom - height - margin
    return clamp_to_bounds(x, y, width, height, primary_bounds, margin=margin)


def compute_bubble_position(
    cat_rect: RectBox,
    bubble_w: int,
    bubble_h: int,
    screen_bounds: RectBox,
    *,
    gap: int = 10,
    margin: int = 10,
) -> tuple[int, int, str, int]:
    """Position a speech bubble near the cat without covering it.

    Returns `(x, y, pointer_side, pointer_offset)` where `pointer_side` is the side of the
    bubble facing the cat (`"bottom"`, `"top"`, `"left"`, or `"right"`), and
    `pointer_offset` is the pixel offset along that edge aimed at the cat's center.
    """
    space_above = cat_rect.top - screen_bounds.top - margin
    space_below = screen_bounds.bottom - cat_rect.bottom - margin

    if space_above >= bubble_h + gap or space_above >= space_below:
        raw_x = cat_rect.center_x - bubble_w // 2
        raw_y = cat_rect.top - bubble_h - gap
        bx, by = clamp_to_bounds(raw_x, raw_y, bubble_w, bubble_h, screen_bounds, margin=margin)
        if by + bubble_h <= cat_rect.top + 4:
            offset = max(20, min(bubble_w - 20, cat_rect.center_x - bx))
            return bx, by, "bottom", offset

    if space_below >= bubble_h + gap:
        raw_x = cat_rect.center_x - bubble_w // 2
        raw_y = cat_rect.bottom + gap
        bx, by = clamp_to_bounds(raw_x, raw_y, bubble_w, bubble_h, screen_bounds, margin=margin)
        offset = max(20, min(bubble_w - 20, cat_rect.center_x - bx))
        return bx, by, "top", offset

    # Fallback: place horizontally beside the cat when vertical space is tight.
    if cat_rect.center_x >= screen_bounds.center_x:
        raw_x = cat_rect.left - bubble_w - gap
        pointer_side = "right"
    else:
        raw_x = cat_rect.right + gap
        pointer_side = "left"
    raw_y = cat_rect.center_y - bubble_h // 2
    bx, by = clamp_to_bounds(raw_x, raw_y, bubble_w, bubble_h, screen_bounds, margin=margin)
    offset = max(18, min(bubble_h - 18, cat_rect.center_y - by))
    return bx, by, pointer_side, offset


def compute_panel_position(
    cat_rect: RectBox,
    panel_w: int,
    panel_h: int,
    screen_bounds: RectBox,
    *,
    gap: int = 12,
    margin: int = 12,
) -> tuple[int, int]:
    """Position the compact interaction panel beside the cat, staying on-screen."""
    space_left = cat_rect.left - screen_bounds.left - margin
    space_right = screen_bounds.right - cat_rect.right - margin

    if space_left >= panel_w + gap and (
        cat_rect.center_x >= screen_bounds.center_x or space_right < panel_w + gap
    ):
        raw_x = cat_rect.left - panel_w - gap
    elif space_right >= panel_w + gap:
        raw_x = cat_rect.right + gap
    else:
        raw_x = cat_rect.center_x - panel_w // 2

    raw_y = cat_rect.bottom - panel_h
    return clamp_to_bounds(raw_x, raw_y, panel_w, panel_h, screen_bounds, margin=margin)


class DragController:
    """Disambiguates crisp left-clicks from drags and reports horizontal movement direction."""

    def __init__(self, drag_threshold: int = 5) -> None:
        self.drag_threshold = max(2, int(drag_threshold))
        self.active = False
        self.dragged = False
        self.press_x = 0
        self.press_y = 0
        self.last_x = 0
        self.last_y = 0
        self.offset_x = 0
        self.offset_y = 0
        self.last_dx = 0

    def begin(self, global_x: int, global_y: int, win_x: int, win_y: int) -> None:
        self.active = True
        self.dragged = False
        self.press_x = global_x
        self.press_y = global_y
        self.last_x = global_x
        self.last_y = global_y
        self.offset_x = global_x - win_x
        self.offset_y = global_y - win_y
        self.last_dx = 0

    def update(self, global_x: int, global_y: int) -> tuple[bool, int, int, int]:
        """Return `(is_dragging, target_win_x, target_win_y, dx)`."""
        if not self.active:
            return False, 0, 0, 0
        dist = abs(global_x - self.press_x) + abs(global_y - self.press_y)
        if dist >= self.drag_threshold:
            self.dragged = True
        dx = global_x - self.last_x
        self.last_x = global_x
        self.last_y = global_y
        if dx != 0:
            self.last_dx = dx
        return self.dragged, global_x - self.offset_x, global_y - self.offset_y, dx

    def end(self) -> tuple[bool, bool]:
        """Return `(was_click, was_drag)` and reset drag state."""
        if not self.active:
            return False, False
        was_drag = self.dragged
        was_click = not was_drag
        self.active = False
        self.dragged = False
        self.last_dx = 0
        return was_click, was_drag
