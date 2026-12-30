from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from desktop.companion.state_machine import DECORATIVE_SOURCES, IGNORED_EVENT_TYPES

SEVERITY_PRIORITY: dict[str, int] = {
    "info": 0,
    "success": 1,
    "warning": 2,
    "critical": 3,
}


@dataclass(frozen=True)
class BubbleItem:
    """Presentation item derived strictly from real Sentinel backend or connection events."""

    event_id: str
    dedup_key: str
    severity: str
    category: str
    title: str
    body: str
    link: str
    cat_state: str
    persistent: bool
    duration_ms: int
    timestamp: str

    @property
    def priority(self) -> int:
        return SEVERITY_PRIORITY.get(self.severity, 0)

    @property
    def severity_label(self) -> str:
        if self.severity == "critical":
            return "CRITICAL"
        if self.severity == "warning":
            return "WARNING"
        if self.severity == "success":
            return "RESOLVED"
        return "INFO"


def _normalize_severity(raw: Any, cat_state: str = "") -> str:
    sev = str(raw or "").strip().lower()
    if sev in ("critical", "error"):
        return "critical"
    if sev == "warning":
        return "warning"
    if sev in ("success", "resolved", "improved"):
        return "success"
    if sev in ("info", "healthy"):
        return "info"
    if cat_state == "critical":
        return "critical"
    if cat_state == "warning":
        return "warning"
    if cat_state == "success":
        return "success"
    return "info"


class NotificationPresentationController:
    """Manages speech-bubble queue, deduplication, critical persistence, quiet mode, and history."""

    def __init__(
        self,
        *,
        info_duration_ms: int = 5500,
        warning_duration_ms: int = 9000,
        success_duration_ms: int = 6000,
        dedup_window_seconds: float = 60.0,
        max_queue: int = 20,
        max_history: int = 50,
        clock=time.monotonic,
    ) -> None:
        self.info_duration_ms = max(2000, int(info_duration_ms))
        self.warning_duration_ms = max(3000, int(warning_duration_ms))
        self.success_duration_ms = max(2500, int(success_duration_ms))
        self.dedup_window_seconds = max(1.0, float(dedup_window_seconds))
        self.max_queue = max(1, int(max_queue))
        self.max_history = max(5, int(max_history))
        self._clock = clock

        self.quiet_mode: bool = False
        self.allow_critical_in_quiet: bool = True

        self._active: BubbleItem | None = None
        self._queue: list[BubbleItem] = []
        self._seen: dict[str, float] = {}
        self._history: deque[BubbleItem] = deque(maxlen=self.max_history)
        self._was_offline: bool = False

    @property
    def active(self) -> BubbleItem | None:
        return self._active

    @property
    def queue_size(self) -> int:
        return len(self._queue)

    @property
    def history(self) -> list[BubbleItem]:
        return list(self._history)

    @property
    def unread_critical_count(self) -> int:
        count = 1 if (self._active and self._active.persistent) else 0
        count += sum(1 for item in self._queue if item.persistent)
        return count

    def set_quiet_mode(self, quiet: bool, *, allow_critical: bool | None = None) -> None:
        self.quiet_mode = bool(quiet)
        if allow_critical is not None:
            self.allow_critical_in_quiet = bool(allow_critical)

    def update_durations(self, *, info_ms: int, warning_ms: int) -> None:
        self.info_duration_ms = max(2000, int(info_ms))
        self.warning_duration_ms = max(3000, int(warning_ms))

    def _prune_seen(self, now: float) -> None:
        cutoff = now - self.dedup_window_seconds
        expired = [k for k, ts in self._seen.items() if ts < cutoff]
        for k in expired:
            del self._seen[k]
        if len(self._seen) > 200:
            oldest = sorted(self._seen.items(), key=lambda kv: kv[1])[: len(self._seen) - 200]
            for k, _ in oldest:
                del self._seen[k]

    def _make_item(self, event: dict[str, Any]) -> BubbleItem | None:
        event_id = str(event.get("id") or "").strip()
        cat_state = str(event.get("cat_state") or "").strip().lower()
        category = str(event.get("category") or "system").strip().lower()
        severity = _normalize_severity(event.get("severity"), cat_state=cat_state)
        title = str(event.get("title") or "").strip()
        body = str(event.get("body") or "").strip()
        if not title and not body:
            return None
        if not title:
            title = body[:96]
            body = ""
        link = str(event.get("link") or "").strip()
        timestamp = str(event.get("created_at") or datetime.now(UTC).isoformat())

        dedup_key = (
            f"id:{event_id}"
            if event_id
            else f"{category}:{severity}:{title.lower()}:{body[:60].lower()}"
        )
        persistent = severity == "critical"
        if persistent:
            duration_ms = 0
        elif severity == "warning":
            duration_ms = self.warning_duration_ms
        elif severity == "success":
            duration_ms = self.success_duration_ms
        else:
            duration_ms = self.info_duration_ms

        return BubbleItem(
            event_id=event_id,
            dedup_key=dedup_key,
            severity=severity,
            category=category,
            title=title[:140],
            body=body[:260],
            link=link,
            cat_state=cat_state,
            persistent=persistent,
            duration_ms=duration_ms,
            timestamp=timestamp,
        )

    def _is_duplicate(self, item: BubbleItem, now: float) -> bool:
        self._prune_seen(now)
        if self._active is not None and self._active.dedup_key == item.dedup_key:
            return True
        if any(q.dedup_key == item.dedup_key for q in self._queue):
            return True
        if item.dedup_key in self._seen:
            return True
        return False

    def _enqueue(self, item: BubbleItem) -> BubbleItem | None:
        now = self._clock()
        if self._is_duplicate(item, now):
            return None

        self._seen[item.dedup_key] = now
        self._history.appendleft(item)

        # Quiet mode suppresses pop-up presentation for non-essential items (still kept in history).
        if self.quiet_mode:
            if not (item.persistent and self.allow_critical_in_quiet):
                return None

        if self._active is None:
            self._active = item
            return item

        # Critical alerts preempt non-critical active bubbles (putting displaced item back in queue).
        if item.persistent and not self._active.persistent:
            displaced = self._active
            self._active = item
            self._insert_queue(displaced)
            return item

        # Never preempt an active critical bubble with a lower-priority event.
        self._insert_queue(item)
        return None

    def _insert_queue(self, item: BubbleItem) -> None:
        if len(self._queue) >= self.max_queue:
            drop_idx = next(
                (i for i, existing in enumerate(self._queue) if not existing.persistent),
                None,
            )
            if drop_idx is None:
                return
            self._queue.pop(drop_idx)
        # Keep higher-priority notifications ahead while preserving FIFO within each priority.
        insert_at = len(self._queue)
        for i, existing in enumerate(self._queue):
            if item.priority > existing.priority:
                insert_at = i
                break
        self._queue.insert(insert_at, item)

    def ingest_event(self, event: dict[str, Any], *, should_present: bool) -> BubbleItem | None:
        """Accept a backend event dict and return the BubbleItem to display now, if any."""
        if not isinstance(event, dict) or not should_present:
            return None
        event_type = str(event.get("type") or "").strip().lower()
        source = str(event.get("source") or "").strip().lower()
        if event_type in IGNORED_EVENT_TYPES or event_type in ("connected", "state"):
            return None
        if source in DECORATIVE_SOURCES or bool(event.get("decorative")):
            return None

        item = self._make_item(event)
        if item is None:
            return None
        return self._enqueue(item)

    def notify_connection_change(self, online: bool) -> BubbleItem | None:
        """Emit concise connection-status speech bubbles strictly on state transitions."""
        if not online:
            if self._was_offline:
                return None
            self._was_offline = True
            return self._enqueue(
                BubbleItem(
                    event_id="",
                    dedup_key="connection:offline",
                    severity="warning",
                    category="connection",
                    title="Disconnected from Sentinel",
                    body="Reconnecting to backend monitoring in the background...",
                    link="",
                    cat_state="offline",
                    persistent=False,
                    duration_ms=self.warning_duration_ms,
                    timestamp=datetime.now(UTC).isoformat(),
                )
            )

        if self._was_offline:
            self._was_offline = False
            self._seen.pop("connection:offline", None)
            if self._active and self._active.category == "connection":
                self._active = None
            return self._enqueue(
                BubbleItem(
                    event_id="",
                    dedup_key=f"connection:online:{int(self._clock())}",
                    severity="success",
                    category="connection",
                    title="Connected to Sentinel",
                    body="Live monitoring connection restored.",
                    link="",
                    cat_state="healthy",
                    persistent=False,
                    duration_ms=4500,
                    timestamp=datetime.now(UTC).isoformat(),
                )
            )
        return None

    def dismiss_current(self, *, user_initiated: bool = False) -> BubbleItem | None:
        """Dismiss the active bubble and advance the queue.

        Persistent critical alerts are never auto-dismissed (`user_initiated=False`).
        """
        if self._active is None:
            return None
        if self._active.persistent and not user_initiated:
            return self._active
        self._active = self._queue.pop(0) if self._queue else None
        return self._active

    def clear_history(self) -> None:
        self._history.clear()
