from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import Callable
from typing import Any

import httpx


class SentinelDesktopClient:
    """Connects the PySide6 desktop cat exclusively to Sentinel backend APIs (no DB or provider keys)."""

    def __init__(
        self,
        *,
        api_url: str,
        device_token: str,
        on_event: Callable[[dict[str, Any]], None],
        on_connection_change: Callable[[bool], None],
    ) -> None:
        self.api_url = api_url.rstrip("/")
        self.device_token = device_token
        self.on_event = on_event
        self.on_connection_change = on_connection_change
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def ws_url(self) -> str:
        base = self.api_url.replace("https://", "wss://").replace("http://", "ws://")
        return f"{base}/ws/notifications?token={self.device_token}"

    def fetch_state(self) -> dict[str, Any] | None:
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.get(
                    f"{self.api_url}/api/v1/desktop/state",
                    headers={"X-Sentinel-Device-Token": self.device_token},
                )
                resp.raise_for_status()
                return resp.json()
        except Exception:
            return None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run_loop(self) -> None:
        asyncio.run(self._ws_forever())

    async def _ws_forever(self) -> None:
        import websockets

        while not self._stop.is_set():
            state = self.fetch_state()
            if state:
                self.on_connection_change(True)
                self.on_event({"type": "state", "cat_state": state.get("cat_state", "healthy"), "title": f"{state.get('open_incidents', 0)} open incident(s)"})
            try:
                async with websockets.connect(self.ws_url(), ping_interval=20) as ws:
                    self.on_connection_change(True)
                    while not self._stop.is_set():
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=15.0)
                            self.on_event(json.loads(raw))
                        except TimeoutError:
                            await ws.send("ping")
            except Exception:
                self.on_connection_change(False)
                await asyncio.sleep(5)
