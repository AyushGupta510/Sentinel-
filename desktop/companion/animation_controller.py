from __future__ import annotations

import random
import time
from dataclasses import dataclass

from desktop.companion.state_machine import CatActivity, CatState, CatStateMachine


@dataclass(frozen=True)
class AnimationFrame:
    """Computed crisp sprite frame state for a single animation tick."""

    pose: str
    offset_x: int
    offset_y: int
    flip_x: bool
    behavior: str


class AnimationController:
    """Expressive animation controller layered cleanly over CatStateMachine.

    Real operational states always take precedence over decorative idle variations:
    1. Critical operational alerts (unless explicitly muted by quiet-mode setting)
    2. Active thinking during a user query
    3. Walking while being dragged/repositioned (never masking a critical alert)
    4. Operational warning / working / offline (concerned `sad` pose)
    5. Quiet mode (`sleeping`)
    6. Transient happy / celebrating completion reaction
    7. User decorative preview (`machine.preview_activity`)
    8. Restrained ambient idle (breathing, blinking, rare look-around)
    """

    def __init__(
        self,
        machine: CatStateMachine,
        *,
        seed: int | None = None,
        clock=time.monotonic,
    ) -> None:
        self.machine = machine
        self._rng = random.Random(seed)
        self._clock = clock
        self._tick = 0
        self._blink_until = 0.0
        self._next_blink_at = self._clock() + 3.6
        self._look_flip_until = 0.0
        self._next_look_at = self._clock() + 9.0
        self._glance_pose: str | None = None
        self._glance_until = 0.0
        self._move_until = 0.0
        self._move_facing_left = False
        self._celebrate_until = 0.0
        self._alert_shake_until = 0.0
        self._thinking_request = False
        self._facing_left = False
        self._last_state: CatState = machine.state

    def notify_movement(self, dx: int, hold_seconds: float = 0.35) -> None:
        """Trigger smooth walking frames while repositioning the character."""
        now = self._clock()
        self._move_until = now + max(0.1, hold_seconds)
        if dx < 0:
            self._move_facing_left = True
            self._facing_left = True
        elif dx > 0:
            self._move_facing_left = False
            self._facing_left = False

    def set_thinking_request(self, active: bool) -> None:
        """Show thinking expression while handling an actual user question."""
        self._thinking_request = bool(active)

    def trigger_celebration(self, duration_seconds: float = 3.2) -> None:
        """Briefly celebrate after a real success/resolution event, then settle to happy/idle."""
        self._celebrate_until = self._clock() + max(0.5, duration_seconds)

    def trigger_alert_pulse(self, duration_seconds: float = 2.0) -> None:
        """Trigger a restrained attention pulse when an important alert arrives."""
        self._alert_shake_until = self._clock() + max(0.3, duration_seconds)

    def on_state_transition(self, previous: CatState, current: CatState) -> None:
        if current == previous:
            return
        if current in (CatState.CRITICAL, CatState.WARNING):
            self.trigger_alert_pulse(2.2 if current == CatState.CRITICAL else 1.4)
            self._celebrate_until = 0.0
            self._glance_pose = None
        elif current == CatState.SUCCESS:
            self.trigger_celebration(3.5)
        elif current == CatState.HEALTHY and previous in (
            CatState.CRITICAL,
            CatState.WARNING,
            CatState.WORKING,
        ):
            self.trigger_celebration(2.6)
        self._last_state = current

    def step(self) -> AnimationFrame:
        now = self._clock()
        self._tick = (self._tick + 1) % 10000
        self.machine.blink_tick = (self.machine.blink_tick + 1) % 72

        if self.machine.state != self._last_state:
            self.on_state_transition(self._last_state, self.machine.state)

        reduced = self.machine.reduced_motion
        quiet = self.machine.quiet_mode
        allow_crit = self.machine.allow_critical_in_quiet
        state = self.machine.state
        is_moving = now < self._move_until

        # 1. Critical alert always takes top priority (unless user disabled critical in quiet mode).
        if state == CatState.CRITICAL and (not quiet or allow_crit):
            ox = 0
            oy = 0
            if not reduced:
                if now < self._alert_shake_until:
                    ox = -2 if (self._tick % 4) < 2 else 2
                oy = -1 if (self._tick // 5) % 2 == 0 else 0
            return AnimationFrame(
                pose=CatActivity.ALERT.value,
                offset_x=ox,
                offset_y=oy,
                flip_x=False,
                behavior="alert",
            )

        # 2. Active user request being processed in the interaction panel.
        if self._thinking_request:
            pose = (
                CatActivity.INVESTIGATING.value
                if (not reduced and (self._tick // 10) % 4 == 3)
                else CatActivity.THINKING.value
            )
            oy = 0 if reduced else (-1 if (self._tick // 8) % 2 == 0 else 0)
            return AnimationFrame(
                pose=pose,
                offset_x=0,
                offset_y=oy,
                flip_x=False,
                behavior="thinking",
            )

        # 3. Drag / repositioning movement triggers smooth walking animation.
        if is_moving and not quiet:
            stride = (
                CatActivity.WALKING.value
                if (self._tick // 3) % 2 == 0
                else CatActivity.IDLE.value
            )
            oy = 0 if reduced else (-2 if stride == CatActivity.WALKING.value else 0)
            return AnimationFrame(
                pose=stride,
                offset_x=0,
                offset_y=oy,
                flip_x=self._move_facing_left,
                behavior="walking",
            )

        # 4. Quiet mode puts the companion to calm rest when no critical override is active.
        if quiet:
            return AnimationFrame(
                pose=CatActivity.SLEEPING.value,
                offset_x=0,
                offset_y=0,
                flip_x=False,
                behavior="sleeping",
            )

        # 5. Live operational states take priority over ambient idle variations.
        if state == CatState.WARNING:
            ox = 0
            if not reduced and now < self._alert_shake_until:
                ox = -1 if (self._tick % 4) < 2 else 1
            pose = (
                CatActivity.ALERT.value
                if (not reduced and (self._tick // 14) % 5 == 0)
                else CatActivity.THINKING.value
            )
            return AnimationFrame(
                pose=pose,
                offset_x=ox,
                offset_y=0,
                flip_x=False,
                behavior="warning",
            )

        if state == CatState.WORKING:
            pose = (
                CatActivity.INVESTIGATING.value
                if self.machine.activity_hint == CatActivity.INVESTIGATING
                else CatActivity.WORKING.value
            )
            if not reduced and (self._tick // 6) % 8 == 7:
                pose = CatActivity.BLINK.value
            oy = 0 if reduced else (-1 if (self._tick // 6) % 2 == 0 else 0)
            return AnimationFrame(
                pose=pose,
                offset_x=0,
                offset_y=oy,
                flip_x=False,
                behavior="working",
            )

        if state == CatState.OFFLINE:
            return AnimationFrame(
                pose=CatActivity.SAD.value,
                offset_x=0,
                offset_y=0,
                flip_x=False,
                behavior="disconnected",
            )

        # 6. Transient celebration / happy burst after success or recovery.
        if state == CatState.SUCCESS or now < self._celebrate_until:
            pose = (
                CatActivity.CELEBRATING.value
                if (not reduced and (self._tick // 5) % 2 == 0)
                else CatActivity.HAPPY.value
            )
            oy = 0 if reduced else (-3 if pose == CatActivity.CELEBRATING.value else -1)
            return AnimationFrame(
                pose=pose,
                offset_x=0,
                offset_y=oy,
                flip_x=False,
                behavior="celebrating",
            )

        # 7. Decorative preview (only when no urgent/active operational state overrides).
        if self.machine.preview_activity is not None:
            return AnimationFrame(
                pose=self.machine.preview_activity.value,
                offset_x=0,
                offset_y=0,
                flip_x=False,
                behavior=self.machine.preview_activity.value,
            )

        # 8. Restrained ambient idle / healthy animation: breathing, blinking, rare look-around.
        if reduced:
            return AnimationFrame(
                pose=CatActivity.IDLE.value,
                offset_x=0,
                offset_y=0,
                flip_x=False,
                behavior="idle",
            )

        if now >= self._next_blink_at:
            self._blink_until = now + 0.18
            self._next_blink_at = now + self._rng.uniform(3.2, 5.2)

        if now >= self._next_look_at:
            self._look_flip_until = now + self._rng.uniform(1.6, 2.8)
            self._facing_left = not self._facing_left
            if self._rng.random() < 0.35:
                self._glance_pose = (
                    CatActivity.HAPPY.value
                    if state == CatState.HEALTHY
                    else CatActivity.INVESTIGATING.value
                )
                self._glance_until = now + 1.4
            self._next_look_at = now + self._rng.uniform(8.5, 14.0)

        base_pose = CatActivity.IDLE.value
        if state == CatState.HEALTHY and now < self._glance_until and self._glance_pose:
            base_pose = self._glance_pose
        elif now < self._glance_until and self._glance_pose:
            base_pose = self._glance_pose
        elif now < self._blink_until:
            base_pose = CatActivity.BLINK.value

        # Gentle 1-2px breathing motion on integer grid.
        oy = -2 if (self._tick // 16) % 2 == 0 else 0
        flip_x = self._facing_left if now < self._look_flip_until else False
        return AnimationFrame(
            pose=base_pose,
            offset_x=0,
            offset_y=oy,
            flip_x=flip_x,
            behavior="idle",
        )
