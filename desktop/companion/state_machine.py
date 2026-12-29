from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class CatState(StrEnum):
    IDLE = "idle"
    WORKING = "working"
    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"
    SUCCESS = "success"
    OFFLINE = "offline"


STATE_LABELS: dict[CatState, str] = {
    CatState.IDLE: "Idle — watching quietly",
    CatState.WORKING: "Working — investigating incident",
    CatState.HEALTHY: "Healthy — all systems nominal",
    CatState.WARNING: "Warning — attention recommended",
    CatState.CRITICAL: "Critical — incident detected!",
    CatState.SUCCESS: "Success — fix verified!",
    CatState.OFFLINE: "Offline — sleeping (disconnected)",
}

STATE_COLORS: dict[CatState, str] = {
    CatState.IDLE: "#94a3b8",
    CatState.WORKING: "#38bdf8",
    CatState.HEALTHY: "#22c55e",
    CatState.WARNING: "#f59e0b",
    CatState.CRITICAL: "#ef4444",
    CatState.SUCCESS: "#10b981",
    CatState.OFFLINE: "#475569",
}


@dataclass
class CatStateMachine:
    """Headless state machine and notification filter for the Sentinel desktop cat."""

    state: CatState = CatState.OFFLINE
    paused: bool = False
    event_filters: set[str] = field(
        default_factory=lambda: {"incident", "cost", "approval", "verification"}
    )
    last_message: str = ""
    last_link: str = ""
    blink_tick: int = 0

    def transition(self, new_state: str | CatState, message: str = "", link: str = "") -> CatState:
        try:
            target = CatState(str(new_state).lower())
        except ValueError:
            target = CatState.IDLE
        self.state = target
        if message:
            self.last_message = message
        if link:
            self.last_link = link
        return self.state

    def should_notify(self, event: dict[str, Any]) -> bool:
        if self.paused:
            return False
        category = str(event.get("category") or "")
        if category and self.event_filters and category not in self.event_filters:
            return False
        return True

    def handle_event(self, event: dict[str, Any]) -> tuple[CatState, bool]:
        cat_state = event.get("cat_state") or "idle"
        msg = str(event.get("title") or event.get("body") or "")
        link = str(event.get("link") or "")
        self.transition(cat_state, message=msg, link=link)
        return self.state, self.should_notify(event)

    @property
    def label(self) -> str:
        return STATE_LABELS.get(self.state, STATE_LABELS[CatState.IDLE])

    @property
    def accent_color(self) -> str:
        return STATE_COLORS.get(self.state, STATE_COLORS[CatState.IDLE])
