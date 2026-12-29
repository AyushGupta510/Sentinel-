from __future__ import annotations

import json
import threading
import time
from collections import deque
from typing import Any

from packages.core.config import get_settings
from packages.core.logging import get_logger

logger = get_logger(__name__)


class RateLimiter:
    """Sliding-window rate limiter backed by Redis in production or in-process memory locally."""

    def __init__(self, redis_client: Any = None) -> None:
        self._redis = redis_client
        self._lock = threading.Lock()
        self._windows: dict[str, deque[float]] = {}

    def allow(self, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
        now = time.time()
        if self._redis is not None:
            rkey = f"sentinel:rl:{key}"
            pipe = self._redis.pipeline()
            pipe.zremrangebyscore(rkey, 0, now - window_seconds)
            pipe.zadd(rkey, {str(now): now})
            pipe.zcard(rkey)
            pipe.expire(rkey, window_seconds)
            _, _, count, _ = pipe.execute()
            remaining = max(0, limit - int(count))
            return int(count) <= limit, remaining

        with self._lock:
            dq = self._windows.setdefault(key, deque())
            cutoff = now - window_seconds
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= limit:
                return False, 0
            dq.append(now)
            return True, limit - len(dq)


class JobQueue:
    """Simple reliable queue backed by Redis lists in production or memory locally."""

    def __init__(self, redis_client: Any = None) -> None:
        self._redis = redis_client
        self._lock = threading.Lock()
        self._queues: dict[str, deque[str]] = {}

    def enqueue(self, queue_name: str, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, default=str)
        if self._redis is not None:
            self._redis.rpush(f"sentinel:q:{queue_name}", raw)
            return
        with self._lock:
            self._queues.setdefault(queue_name, deque()).append(raw)

    def dequeue(self, queue_name: str, timeout_seconds: int = 0) -> dict[str, Any] | None:
        if self._redis is not None:
            if timeout_seconds > 0:
                item = self._redis.blpop(f"sentinel:q:{queue_name}", timeout=timeout_seconds)
                return json.loads(item[1]) if item else None
            raw = self._redis.lpop(f"sentinel:q:{queue_name}")
            return json.loads(raw) if raw else None
        with self._lock:
            dq = self._queues.get(queue_name)
            if not dq:
                return None
            return json.loads(dq.popleft())

    def depth(self, queue_name: str) -> int:
        if self._redis is not None:
            return int(self._redis.llen(f"sentinel:q:{queue_name}"))
        with self._lock:
            return len(self._queues.get(queue_name, ()))


class CacheStore:
    def __init__(self, redis_client: Any = None) -> None:
        self._redis = redis_client
        self._lock = threading.Lock()
        self._mem: dict[str, tuple[str, float]] = {}

    def get(self, key: str) -> Any | None:
        if self._redis is not None:
            raw = self._redis.get(f"sentinel:cache:{key}")
            return json.loads(raw) if raw else None
        with self._lock:
            entry = self._mem.get(key)
            if not entry:
                return None
            raw, exp = entry
            if time.time() > exp:
                self._mem.pop(key, None)
                return None
            return json.loads(raw)

    def set(self, key: str, value: Any, ttl_seconds: int = 60) -> None:
        raw = json.dumps(value, default=str)
        if self._redis is not None:
            self._redis.setex(f"sentinel:cache:{key}", ttl_seconds, raw)
            return
        with self._lock:
            self._mem[key] = (raw, time.time() + ttl_seconds)

    def delete(self, key: str) -> None:
        if self._redis is not None:
            self._redis.delete(f"sentinel:cache:{key}")
            return
        with self._lock:
            self._mem.pop(key, None)


class RuntimeBus:
    def __init__(self) -> None:
        self.redis_client: Any = None
        settings = get_settings()
        if settings.redis_url:
            try:
                import redis  # type: ignore[import-not-found]

                client = redis.from_url(settings.redis_url, decode_responses=True)
                client.ping()
                self.redis_client = client
                logger.info("redis_connected")
            except Exception as exc:
                if settings.storage_mode == "production":
                    raise
                logger.warning("redis_unavailable_using_local_bus", error=str(exc))

        self.rate_limiter = RateLimiter(self.redis_client)
        self.queue = JobQueue(self.redis_client)
        self.cache = CacheStore(self.redis_client)

    @property
    def backend_name(self) -> str:
        return "redis" if self.redis_client is not None else "memory_local"

    def healthcheck(self) -> bool:
        if self.redis_client is None:
            return True
        try:
            return bool(self.redis_client.ping())
        except Exception:
            return False


_bus: RuntimeBus | None = None


def get_runtime_bus() -> RuntimeBus:
    global _bus
    if _bus is None:
        _bus = RuntimeBus()
    return _bus


def reset_runtime_bus() -> RuntimeBus:
    global _bus
    _bus = RuntimeBus()
    return _bus
