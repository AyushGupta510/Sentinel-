from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from desktop.companion.universe import ACTIVITY_MAP, COLORS, resolve_character_id


class CatState(StrEnum):
    """Canonical operational Sentinel health state (matches backend VALID_CAT_STATES)."""

    IDLE = "idle"
    WORKING = "working"
    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"
    SUCCESS = "success"
    OFFLINE = "offline"


OperationalState = CatState


class CatActivity(StrEnum):
    """Canonical character animation states matching the 13-frame sprite sheet."""

    IDLE = "idle"
    BLINK = "blink"
    WALKING = "walking"
    HAPPY = "happy"
    THINKING = "thinking"
    SLEEPING = "sleeping"
    RUNNING = "running"
    EXCITED = "excited"
    SAD = "sad"
    ALERT = "alert"
    WORKING = "working"
    INVESTIGATING = "investigating"
    CELEBRATING = "celebrating"


class InteractionState(StrEnum):
    """User interaction state, kept independent of operational health and animation."""

    NORMAL = "normal"
    DRAGGING = "dragging"
    INTERACTING = "interacting"
    PAUSED = "paused"


DEFAULT_EVENT_FILTERS: frozenset[str] = frozenset(
    {"incident", "cost", "approval", "verification"}
)

IGNORED_EVENT_TYPES: frozenset[str] = frozenset(
    {"ping", "pong", "preview", "decorative"}
)

SILENT_EVENT_TYPES: frozenset[str] = IGNORED_EVENT_TYPES | frozenset(
    {"connected", "state"}
)

DECORATIVE_SOURCES: frozenset[str] = frozenset(
    {"preview", "simulated", "decorative"}
)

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
    CatState.IDLE: COLORS["inkMuted"],
    CatState.WORKING: COLORS["electricBlue"],
    CatState.HEALTHY: COLORS["softMint"],
    CatState.WARNING: COLORS["sunsetOrange"],
    CatState.CRITICAL: COLORS["coralPink"],
    CatState.SUCCESS: COLORS["goldenYellow"],
    CatState.OFFLINE: COLORS["borderStrong"],
}

STATE_TO_ACTIVITY: dict[CatState, CatActivity] = {
    CatState.IDLE: CatActivity.IDLE,
    CatState.WORKING: CatActivity.WORKING,
    CatState.HEALTHY: CatActivity.HAPPY,
    CatState.WARNING: CatActivity.THINKING,
    CatState.CRITICAL: CatActivity.ALERT,
    CatState.SUCCESS: CatActivity.CELEBRATING,
    CatState.OFFLINE: CatActivity.SLEEPING,
}

SEVERITY_TO_STATE: dict[str, CatState] = {
    "critical": CatState.CRITICAL,
    "error": CatState.CRITICAL,
    "warning": CatState.WARNING,
    "success": CatState.SUCCESS,
    "healthy": CatState.HEALTHY,
    "info": CatState.HEALTHY,
}

_URGENT_STATES: frozenset[CatState] = frozenset({CatState.CRITICAL, CatState.WARNING})


def _coerce_cat_state(value: Any) -> CatState | None:
    if isinstance(value, CatState):
        return value
    raw = str(value or "").strip().lower()
    if not raw:
        return None
    try:
        return CatState(raw)
    except ValueError:
        return None


def _coerce_activity(value: Any) -> CatActivity | None:
    if isinstance(value, CatActivity):
        return value
    raw = str(value or "").strip().lower()
    if not raw:
        return None
    try:
        return CatActivity(raw)
    except ValueError:
        return None


def resolve_animation_pose(
    activity: CatActivity,
    tick: int,
    blink_tick: int,
    *,
    reduced_motion: bool = False,
) -> str:
    """Map an animation state and timers to a sprite-sheet pose key."""
    if reduced_motion:
        return activity.value
    if activity == CatActivity.IDLE:
        return CatActivity.BLINK.value if blink_tick >= 66 else CatActivity.IDLE.value
    if activity == CatActivity.HAPPY:
        return CatActivity.BLINK.value if blink_tick >= 68 else CatActivity.HAPPY.value
    if activity == CatActivity.WALKING:
        cycle = (
            CatActivity.WALKING.value,
            CatActivity.IDLE.value,
            CatActivity.RUNNING.value,
            CatActivity.IDLE.value,
        )
        return cycle[(tick // 4) % len(cycle)]
    if activity == CatActivity.WORKING:
        return CatActivity.BLINK.value if (tick // 5) % 6 == 5 else CatActivity.WORKING.value
    if activity == CatActivity.THINKING:
        return (
            CatActivity.INVESTIGATING.value
            if (tick // 10) % 4 == 3
            else CatActivity.THINKING.value
        )
    if activity == CatActivity.CELEBRATING:
        return (
            CatActivity.HAPPY.value
            if (tick // 6) % 2 == 1
            else CatActivity.CELEBRATING.value
        )
    return activity.value


@dataclass
class CatStateMachine:
    """Canonical state machine separating operational, animation, and interaction states.

    - Operational state (`state: CatState`): real Sentinel backend health only.
    - Animation state (`activity: CatActivity`): sprite pose derived from `state`,
      optionally overridden by a decorative `preview_activity` without altering `state`.
    - Interaction state (`interaction_state: InteractionState`): user interaction mode
      (`normal`, `dragging`, `interacting`, `paused`), orthogonal to operational health.
    """

    state: CatState = CatState.OFFLINE
    paused: bool = False
    event_filters: set[str] = field(default_factory=lambda: set(DEFAULT_EVENT_FILTERS))
    last_message: str = ""
    last_link: str = ""
    blink_tick: int = 0

    online: bool = False
    open_incidents: int = 0
    projects: int = 0
    active_character: str = "sentinel"
    preview_activity: CatActivity | None = None
    activity_hint: CatActivity | None = None
    reduced_motion: bool = False
    quiet_mode: bool = False
    allow_critical_in_quiet: bool = True
    follow_cursor: bool = False
    happiness: int = 75
    last_action_text: str = ""

    _dragging: bool = field(default=False, init=False, repr=False)
    _interacting: bool = field(default=False, init=False, repr=False)
    _has_authoritative_state: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        self.state = _coerce_cat_state(self.state) or CatState.OFFLINE
        self.active_character = resolve_character_id(self.active_character)
        self.happiness = max(0, min(100, int(self.happiness)))

    def transition(self, new_state: str | CatState, message: str = "", link: str = "") -> CatState:
        target = _coerce_cat_state(new_state) or CatState.IDLE
        self.state = target
        if target == CatState.OFFLINE:
            self.online = False
        if message:
            self.last_message = message
        if link:
            self.last_link = link
        return self.state

    def set_online(self, online: bool) -> CatState:
        self.online = bool(online)
        if not self.online:
            self.state = CatState.OFFLINE
            self._has_authoritative_state = False
        return self.state

    def should_notify(self, event: dict[str, Any]) -> bool:
        if not isinstance(event, dict) or self.paused:
            return False
        event_type = str(event.get("type") or "").strip().lower()
        source = str(event.get("source") or "").strip().lower()
        if event_type in SILENT_EVENT_TYPES or source in DECORATIVE_SOURCES:
            return False
        if bool(event.get("decorative")):
            return False
        filters = {str(item).strip().lower() for item in self.event_filters if str(item).strip()}
        if not filters:
            return False
        category = str(event.get("category") or "").strip().lower()
        if category:
            return category in filters
        return True

    def handle_event(self, event: dict[str, Any]) -> tuple[CatState, bool]:
        if not isinstance(event, dict):
            return self.state, False

        event_type = str(event.get("type") or "").strip().lower()
        source = str(event.get("source") or "").strip().lower()

        # Decorative, simulated, and heartbeat events must never overwrite real health.
        if (
            event_type in IGNORED_EVENT_TYPES
            or source in DECORATIVE_SOURCES
            or bool(event.get("decorative"))
        ):
            return self.state, False

        msg = str(event.get("title") or event.get("body") or "")
        link = str(event.get("link") or "")

        if "open_incidents" in event:
            try:
                self.open_incidents = max(0, int(event["open_incidents"]))
            except (TypeError, ValueError):
                pass
        if "projects" in event:
            try:
                self.projects = max(0, int(event["projects"]))
            except (TypeError, ValueError):
                pass

        if event_type == "connected":
            self.online = True
            target = _coerce_cat_state(event.get("cat_state"))
            # Do not let a handshake frame clobber an already-known authoritative state.
            if target is not None and (not self._has_authoritative_state or self.state == CatState.OFFLINE):
                self.transition(target, message=msg, link=link)
                self._has_authoritative_state = True
            return self.state, False

        if event_type == "state":
            self.online = True
            target = _coerce_cat_state(event.get("cat_state"))
            if target is not None:
                self.transition(target, message=msg, link=link)
                self._has_authoritative_state = True
                self.activity_hint = None
                if target in _URGENT_STATES:
                    self.preview_activity = None
            elif msg or link:
                if msg:
                    self.last_message = msg
                if link:
                    self.last_link = link
            return self.state, False

        # Notification or untyped legacy event dict
        target = _coerce_cat_state(event.get("cat_state"))
        if target is None:
            severity = str(event.get("severity") or "").strip().lower()
            category = str(event.get("category") or "").strip().lower()
            if category == "investigation":
                target = CatState.WORKING
            else:
                target = SEVERITY_TO_STATE.get(severity)

        if target is not None:
            self.transition(target, message=msg, link=link)
            self._has_authoritative_state = True
            category = str(event.get("category") or "").strip().lower()
            if target == CatState.WORKING and category in ("investigation", "agent_executing"):
                self.activity_hint = CatActivity.INVESTIGATING
            elif event_type == "recovered":
                self.activity_hint = CatActivity.EXCITED
            else:
                self.activity_hint = None
            if target in _URGENT_STATES:
                self.preview_activity = None
        else:
            if msg:
                self.last_message = msg
            if link:
                self.last_link = link

        return self.state, self.should_notify(event)

    def set_character(self, cat_id: str) -> str:
        self.active_character = resolve_character_id(cat_id)
        return self.active_character

    def set_activity(
        self,
        activity: str | CatActivity | None,
        *,
        action_text: str = "",
    ) -> CatActivity:
        """Set a decorative animation preview without altering operational `state`."""
        if activity is None:
            self.preview_activity = None
            self._interacting = False
            self.last_action_text = action_text or "Following live Sentinel state"
        else:
            coerced = _coerce_activity(activity)
            self.preview_activity = coerced
            if coerced is not None:
                self.last_action_text = action_text or f"Previewing {coerced.value.title()}"
        return self.activity

    def clear_preview(self) -> CatActivity:
        return self.set_activity(None)

    def _bump_happiness(self, amount: int) -> None:
        self.happiness = max(0, min(100, self.happiness + amount))

    def pet(self) -> CatActivity:
        self._bump_happiness(8)
        self._interacting = True
        self.preview_activity = CatActivity.HAPPY
        self.last_action_text = f"Petted {self.active_character.title()} (+8 happiness)"
        return self.activity

    def feed_treat(self) -> CatActivity:
        self._bump_happiness(12)
        self._interacting = True
        self.preview_activity = CatActivity.EXCITED
        self.last_action_text = f"Gave {self.active_character.title()} a star treat (+12 happiness)"
        return self.activity

    def play(self) -> CatActivity:
        self._bump_happiness(10)
        self._interacting = True
        self.preview_activity = CatActivity.CELEBRATING
        self.last_action_text = f"Playing with {self.active_character.title()} (+10 happiness)"
        return self.activity

    def toggle_sleep(self) -> CatActivity:
        if self.preview_activity == CatActivity.SLEEPING:
            self.preview_activity = None
            self._interacting = False
            self.last_action_text = f"{self.active_character.title()} woke up (live state)"
        else:
            self.preview_activity = CatActivity.SLEEPING
            self._interacting = True
            self.last_action_text = f"{self.active_character.title()} is taking a quick nap"
        return self.activity

    def toggle_follow(self) -> bool:
        self.follow_cursor = not self.follow_cursor
        self.last_action_text = (
            "Follow cursor enabled" if self.follow_cursor else "Follow cursor disabled"
        )
        return self.follow_cursor

    def set_dragging(self, dragging: bool) -> InteractionState:
        self._dragging = bool(dragging)
        return self.interaction_state

    def set_interacting(self, interacting: bool) -> InteractionState:
        self._interacting = bool(interacting)
        return self.interaction_state

    def set_paused(self, paused: bool) -> InteractionState:
        self.paused = bool(paused)
        return self.interaction_state

    def set_quiet_mode(
        self,
        enabled: bool,
        *,
        allow_critical: bool | None = None,
    ) -> InteractionState:
        self.quiet_mode = bool(enabled)
        if allow_critical is not None:
            self.allow_critical_in_quiet = bool(allow_critical)
        return self.interaction_state

    @property
    def activity(self) -> CatActivity:
        if self.preview_activity is not None:
            return self.preview_activity
        if self.activity_hint is not None and self.state == CatState.WORKING:
            return self.activity_hint
        return STATE_TO_ACTIVITY.get(self.state, CatActivity.IDLE)

    @property
    def interaction_state(self) -> InteractionState:
        if self._dragging:
            return InteractionState.DRAGGING
        if self.paused:
            return InteractionState.PAUSED
        if self._interacting:
            return InteractionState.INTERACTING
        return InteractionState.NORMAL

    @property
    def mood_label(self) -> str:
        meta = ACTIVITY_MAP.get(self.activity.value)
        if meta:
            return str(meta.get("mood", "Calm"))
        return "Calm"

    @property
    def label(self) -> str:
        base = STATE_LABELS.get(self.state, STATE_LABELS[CatState.IDLE])
        if self.paused:
            return f"{base} (paused)"
        if self.quiet_mode:
            return f"{base} (quiet)"
        return base

    @property
    def accent_color(self) -> str:
        return STATE_COLORS.get(self.state, STATE_COLORS[CatState.IDLE])
