from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from desktop.companion.state_machine import DEFAULT_EVENT_FILTERS
from desktop.companion.universe import resolve_character_id

MIN_SPRITE_SCALE = 2  # 64px (2x 32px)
MAX_SPRITE_SCALE = 6  # 192px (6x 32px)
DEFAULT_SPRITE_SCALE = 4  # 128px native frame size


def default_settings_path() -> Path:
    xdg = os.getenv("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "sentinel" / "companion.json"


@dataclass
class CompanionSettings:
    """Non-sensitive persisted preferences for the Sentinel floating desktop companion."""

    pos_x: int | None = None
    pos_y: int | None = None
    always_on_top: bool = True
    quiet_mode: bool = False
    allow_critical_in_quiet: bool = True
    reduced_motion: bool = False
    active_character: str = "sentinel"
    event_filters: list[str] = field(default_factory=lambda: sorted(DEFAULT_EVENT_FILTERS))
    bubble_duration_ms: int = 6000
    warning_duration_ms: int = 9000
    sprite_scale: int = DEFAULT_SPRITE_SCALE

    def __post_init__(self) -> None:
        self.active_character = resolve_character_id(self.active_character)
        self.sprite_scale = max(MIN_SPRITE_SCALE, min(MAX_SPRITE_SCALE, int(self.sprite_scale)))
        self.bubble_duration_ms = max(2000, min(30000, int(self.bubble_duration_ms)))
        self.warning_duration_ms = max(3000, min(60000, int(self.warning_duration_ms)))
        self.always_on_top = bool(self.always_on_top)
        self.quiet_mode = bool(self.quiet_mode)
        self.allow_critical_in_quiet = bool(self.allow_critical_in_quiet)
        self.reduced_motion = bool(self.reduced_motion)
        if not isinstance(self.event_filters, list):
            self.event_filters = sorted(DEFAULT_EVENT_FILTERS)
        else:
            self.event_filters = sorted(
                {str(c).strip().lower() for c in self.event_filters if str(c).strip()}
            )
        if self.pos_x is not None:
            self.pos_x = int(self.pos_x)
        if self.pos_y is not None:
            self.pos_y = int(self.pos_y)

    @property
    def sprite_pixel_size(self) -> int:
        return 32 * self.sprite_scale


class SettingsStore:
    """Atomic JSON persistence for CompanionSettings (never stores auth tokens or secrets)."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else default_settings_path()

    def load(self) -> CompanionSettings:
        if not self.path.exists():
            return CompanionSettings()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return CompanionSettings()
        if not isinstance(raw, dict):
            return CompanionSettings()

        allowed = {
            "pos_x",
            "pos_y",
            "always_on_top",
            "quiet_mode",
            "allow_critical_in_quiet",
            "reduced_motion",
            "active_character",
            "event_filters",
            "bubble_duration_ms",
            "warning_duration_ms",
            "sprite_scale",
        }
        filtered = {k: v for k, v in raw.items() if k in allowed}
        try:
            return CompanionSettings(**filtered)
        except (TypeError, ValueError):
            return CompanionSettings()

    def save(self, settings: CompanionSettings) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            payload = json.dumps(asdict(settings), indent=2, sort_keys=True)
            tmp.write_text(payload, encoding="utf-8")
            os.replace(tmp, self.path)
            return True
        except Exception:
            return False
