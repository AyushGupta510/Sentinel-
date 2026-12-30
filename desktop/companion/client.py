from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import Callable
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

import httpx

INITIAL_BACKOFF_SECONDS = 1.0
MAX_BACKOFF_SECONDS = 30.0


class SentinelDesktopClient:
    """Connects the PySide6 desktop companion exclusively to Sentinel backend APIs."""

    def __init__(
        self,
        *,
        api_url: str,
        device_token: str,
        on_event: Callable[[dict[str, Any]], None],
        on_connection_change: Callable[[bool], None],
        initial_backoff: float = INITIAL_BACKOFF_SECONDS,
        max_backoff: float = MAX_BACKOFF_SECONDS,
    ) -> None:
        self.api_url = api_url.rstrip("/")
        self.device_token = device_token
        self.on_event = on_event
        self.on_connection_change = on_connection_change
        self.initial_backoff = max(0.05, float(initial_backoff))
        self.max_backoff = max(self.initial_backoff, float(max_backoff))
        self.last_http_status: int | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def __repr__(self) -> str:
        return (
            f"SentinelDesktopClient(api_url={self.api_url!r}, "
            f"device_token='***', running={self.is_running})"
        )

    @property
    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def ws_url(self) -> str:
        parsed = urlsplit(self.api_url)
        scheme = "wss" if parsed.scheme == "https" else "ws"
        base_path = parsed.path.rstrip("/")
        path = f"{base_path}/ws/notifications"
        query = f"token={quote(self.device_token, safe='')}"
        return urlunsplit((scheme, parsed.netloc, path, query, ""))

    def fetch_state(self) -> dict[str, Any] | None:
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.get(
                    f"{self.api_url}/api/v1/desktop/state",
                    headers={"X-Sentinel-Device-Token": self.device_token},
                )
                self.last_http_status = resp.status_code
                resp.raise_for_status()
                data = resp.json()
                return data if isinstance(data, dict) else None
        except httpx.HTTPStatusError as exc:
            self.last_http_status = exc.response.status_code
            return None
        except Exception:
            self.last_http_status = None
            return None

    @staticmethod
    def _build_state_event(state: dict[str, Any]) -> dict[str, Any]:
        event: dict[str, Any] = {
            "type": "state",
            "cat_state": state.get("cat_state"),
            "open_incidents": state.get("open_incidents", 0),
            "projects": state.get("projects", 0),
            "title": f"{state.get('open_incidents', 0)} open incident(s)",
        }
        if "event_filters" in state:
            event["event_filters"] = state["event_filters"]
        if "paused" in state:
            event["device_paused"] = bool(state["paused"])
        return event

    @staticmethod
    def _parse_ws_message(raw: str | bytes) -> dict[str, Any] | None:
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            return None
        if not isinstance(payload, dict):
            return None
        msg_type = str(payload.get("type") or "").strip().lower()
        if msg_type in ("ping", "pong"):
            return None
        return payload

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        if (
            self._thread
            and self._thread.is_alive()
            and threading.current_thread() is not self._thread
        ):
            self._thread.join(timeout=timeout)

    def _run_loop(self) -> None:
        asyncio.run(self._ws_forever())

    async def _sleep_interruptible(self, seconds: float) -> None:
        remaining = max(0.0, float(seconds))
        while remaining > 0 and not self._stop.is_set():
            step = min(0.25, remaining)
            await asyncio.sleep(step)
            remaining -= step

    async def _ws_forever(self) -> None:
        import websockets

        backoff = self.initial_backoff
        while not self._stop.is_set():
            state = self.fetch_state()
            if state is not None:
                backoff = self.initial_backoff
                self.on_connection_change(True)
                self.on_event(self._build_state_event(state))
            elif self.last_http_status == 401:
                self.on_connection_change(False)
                await self._sleep_interruptible(backoff)
                backoff = min(self.max_backoff, backoff * 2.0)
                continue

            if self._stop.is_set():
                break

            try:
                async with websockets.connect(self.ws_url(), ping_interval=20) as ws:
                    backoff = self.initial_backoff
                    self.on_connection_change(True)
                    while not self._stop.is_set():
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=15.0)
                        except TimeoutError:
                            await ws.send("ping")
                            continue
                        parsed = self._parse_ws_message(raw)
                        if parsed is not None:
                            self.on_event(parsed)
            except Exception:
                self.on_connection_change(False)
                await self._sleep_interruptible(backoff)
                backoff = min(self.max_backoff, backoff * 2.0)
