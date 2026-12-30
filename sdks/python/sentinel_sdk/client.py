from __future__ import annotations

import atexit
import re
import threading
import time
import uuid
from collections import deque
from datetime import UTC, datetime
from typing import Any

import httpx

_CLIENT_REDACTION_PATTERNS = [
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\bsnt_[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_SENTINEL_KEY]"),
    (re.compile(r"\bcat_[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_DEVICE_TOKEN]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9\-._~+/]+=*"), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
]

_DROP_PROMPT_KEYS = {
    "prompt", "prompts", "completion", "completions", "messages",
    "raw_prompt", "response_text", "gen_ai.prompt", "gen_ai.completion",
}


def redact_client_text(text: str) -> str:
    cleaned = text or ""
    for pat, rep in _CLIENT_REDACTION_PATTERNS:
        cleaned = pat.sub(rep, cleaned)
    return cleaned


def sanitize_attributes(attrs: dict[str, Any] | None, capture_prompts: bool = False) -> dict[str, Any]:
    if not attrs:
        return {}
    out: dict[str, Any] = {}
    for k, v in attrs.items():
        lk = str(k).lower()
        if lk in ("authorization", "api_key", "apikey", "password", "secret", "token"):
            out[k] = "[REDACTED]"
            continue
        if not capture_prompts and lk in _DROP_PROMPT_KEYS:
            continue
        out[k] = redact_client_text(v) if isinstance(v, str) else v
    return out


class TrackedOperation:
    """Context manager representing a single tracked AI/application operation."""

    def __init__(
        self,
        client: Sentinel,
        *,
        feature: str,
        operation: str = "chat",
        provider: str = "unknown",
        model: str = "unknown",
        user_id: str = "",
        trace_id: str | None = None,
        parent_span_id: str = "",
        attributes: dict[str, Any] | None = None,
    ) -> None:
        self._client = client
        self.feature = feature
        self.operation = operation
        self.provider = provider
        self.model = model
        self.user_id = user_id
        self.trace_id = trace_id or uuid.uuid4().hex
        self.span_id = uuid.uuid4().hex[:16]
        self.parent_span_id = parent_span_id
        self.attributes = dict(attributes or {})
        self.input_tokens = 0
        self.output_tokens = 0
        self.cached_tokens = 0
        self.retry_count = 0
        self.status = "ok"
        self.error_type = ""
        self.error_message = ""
        self.http_status = 200
        self._start = 0.0

    def record_tokens(self, input_tokens: int = 0, output_tokens: int = 0, cached_tokens: int = 0) -> None:
        self.input_tokens = max(0, int(input_tokens))
        self.output_tokens = max(0, int(output_tokens))
        self.cached_tokens = max(0, int(cached_tokens))

    def record_retry(self, count: int = 1) -> None:
        self.retry_count += max(0, int(count))

    def set_model(self, provider: str, model: str) -> None:
        self.provider = provider
        self.model = model

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes[key] = value

    def __enter__(self) -> TrackedOperation:
        self._start = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        latency_ms = max(0.0, (time.perf_counter() - self._start) * 1000.0)
        if exc_type is not None:
            name = exc_type.__name__
            self.status = "timeout" if "timeout" in name.lower() else "error"
            self.error_type = name
            self.error_message = redact_client_text(str(exc_val))[:500]
            self.http_status = 504 if self.status == "timeout" else 500
        self._client.capture_event(
            {
                "trace_id": self.trace_id,
                "span_id": self.span_id,
                "parent_span_id": self.parent_span_id,
                "timestamp": datetime.now(UTC).isoformat(),
                "feature": self.feature,
                "operation": self.operation,
                "provider": self.provider,
                "model": self.model,
                "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens,
                "cached_tokens": self.cached_tokens,
                "retry_count": self.retry_count,
                "latency_ms": round(latency_ms, 2),
                "status": self.status,
                "error_type": self.error_type,
                "error_message": self.error_message,
                "http_status": self.http_status,
                "user_id": self.user_id,
                "attributes": self.attributes,
            }
        )
        return False  # Never swallow host application exceptions.


class Sentinel:
    """Lightweight, non-blocking Python SDK for Project Sentinel.

    Privacy defaults:
    - Raw prompts and completions are NOT captured unless `capture_prompts=True`.
    - Client-side PII and API-key redaction runs before telemetry leaves your app.
    - Bounded in-memory queue prevents telemetry outages from breaking your app.
    """

    def __init__(
        self,
        api_key: str,
        endpoint: str = "http://localhost:8000",
        environment: str = "production",
        service_name: str = "default",
        deployment_id: str = "",
        capture_prompts: bool = False,
        max_buffer_size: int = 2000,
        batch_size: int = 50,
        flush_interval_seconds: float = 2.0,
        auto_flush: bool = False,
        timeout_seconds: float = 5.0,
    ) -> None:
        self.api_key = api_key
        self.endpoint = endpoint.rstrip("/")
        self.environment = environment
        self.service_name = service_name
        self.deployment_id = deployment_id
        self.capture_prompts = capture_prompts
        self.batch_size = batch_size
        self.flush_interval_seconds = flush_interval_seconds
        self.timeout_seconds = timeout_seconds

        self._buffer: deque[dict[str, Any]] = deque(maxlen=max_buffer_size)
        self._lock = threading.Lock()
        self._dropped = 0
        self._stop_event = threading.Event()
        self._bg_thread: threading.Thread | None = None

        if auto_flush:
            self._bg_thread = threading.Thread(target=self._flush_loop, daemon=True)
            self._bg_thread.start()
            atexit.register(self.close)

    def track(
        self,
        feature: str,
        operation: str = "chat",
        provider: str = "unknown",
        model: str = "unknown",
        user_id: str = "",
        trace_id: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> TrackedOperation:
        return TrackedOperation(
            self,
            feature=feature,
            operation=operation,
            provider=provider,
            model=model,
            user_id=user_id,
            trace_id=trace_id,
            attributes=attributes,
        )

    def capture_event(self, event: dict[str, Any]) -> None:
        payload = {
            **event,
            "environment": event.get("environment") or self.environment,
            "service_name": event.get("service_name") or self.service_name,
            "deployment_id": event.get("deployment_id") or self.deployment_id,
            "source": "sdk_python",
            "error_message": redact_client_text(str(event.get("error_message") or "")),
            "attributes": sanitize_attributes(event.get("attributes"), capture_prompts=self.capture_prompts),
        }
        with self._lock:
            if len(self._buffer) == self._buffer.maxlen:
                self._dropped += 1
            self._buffer.append(payload)

    def flush(self) -> dict[str, Any]:
        with self._lock:
            if not self._buffer:
                return {"sent": 0, "dropped": self._dropped}
            batch = []
            while self._buffer and len(batch) < self.batch_size:
                batch.append(self._buffer.popleft())

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(
                    f"{self.endpoint}/api/v1/ingest/events",
                    headers={"X-Sentinel-API-Key": self.api_key},
                    json={"events": batch},
                )
                if resp.status_code == 429 or resp.status_code >= 500:
                    # Transient server/rate-limit failure: requeue best-effort.
                    with self._lock:
                        for item in reversed(batch):
                            self._buffer.appendleft(item)
                    return {"sent": 0, "error": f"HTTP {resp.status_code}", "queued": len(self._buffer)}
                if not resp.is_success:
                    # Permanent 4xx failure (e.g., 401 bad key, 400/413): drop batch instead of retrying forever.
                    with self._lock:
                        self._dropped += len(batch)
                    return {"sent": 0, "dropped": self._dropped, "error": f"HTTP {resp.status_code}"}
                return {"sent": len(batch), "dropped": self._dropped, "response": resp.json()}
        except Exception as exc:
            # Never crash host application; return items to buffer best-effort on network errors.
            with self._lock:
                for item in reversed(batch):
                    self._buffer.appendleft(item)
            return {"sent": 0, "error": str(exc), "queued": len(self._buffer)}

    def _flush_loop(self) -> None:
        while not self._stop_event.wait(self.flush_interval_seconds):
            self.flush()

    def close(self) -> None:
        self._stop_event.set()
        self.flush()

    def buffer_size(self) -> int:
        with self._lock:
            return len(self._buffer)
