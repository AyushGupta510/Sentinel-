from __future__ import annotations

import json
import math
import sqlite3
import threading
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from packages.core.config import get_settings
from packages.core.logging import get_logger

logger = get_logger(__name__)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(ordered[lo], 2)
    weight = idx - lo
    return round(ordered[lo] * (1 - weight) + ordered[hi] * weight, 2)


def _to_iso(value: datetime | str | None) -> str:
    if value is None:
        return datetime.now(UTC).isoformat()
    if isinstance(value, str):
        try:
            return _parse_dt(value).isoformat()
        except ValueError:
            return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat()


def _parse_dt(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class AnalyticsStore(ABC):
    """Repository interface implemented by ClickHouse (production) and SQLite (local dev/tests)."""

    backend_name: str = "abstract"

    @abstractmethod
    def insert_events(self, events: list[dict[str, Any]]) -> int: ...

    @abstractmethod
    def insert_spans(self, spans: list[dict[str, Any]]) -> int: ...

    @abstractmethod
    def insert_metrics(self, metrics: list[dict[str, Any]]) -> int: ...

    @abstractmethod
    def insert_logs(self, logs: list[dict[str, Any]]) -> int: ...

    @abstractmethod
    def query_events(
        self,
        org_id: str,
        project_id: str,
        environment: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    def query_logs(
        self,
        org_id: str,
        project_id: str,
        environment: str | None = None,
        severity: str | None = None,
        since: datetime | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    def query_spans(
        self,
        org_id: str,
        project_id: str,
        trace_id: str | None = None,
        since: datetime | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    def query_metrics(
        self,
        org_id: str,
        project_id: str,
        environment: str | None = None,
        metric_name: str | None = None,
        since: datetime | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    def summarize_window(
        self,
        org_id: str,
        project_id: str,
        environment: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> dict[str, Any]: ...

    @abstractmethod
    def timeseries_buckets(
        self,
        org_id: str,
        project_id: str,
        environment: str | None = None,
        since: datetime | None = None,
        bucket_minutes: int = 5,
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    def cost_breakdown(
        self,
        org_id: str,
        project_id: str,
        environment: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        group_by: str = "model",
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    def delete_older_than(
        self,
        project_id: str,
        cutoff: datetime,
        *,
        org_id: str | None = None,
        force: bool = False,
    ) -> int: ...

    @abstractmethod
    def healthcheck(self) -> bool: ...


class LocalAnalyticsStore(AnalyticsStore):
    """Persistent SQLite analytical store mirroring ClickHouse tables for local dev & tests."""

    backend_name = "sqlite_local_analytics"

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or get_settings().analytics_sqlite_path
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        if self.db_path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS telemetry_events (
                    event_id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    environment TEXT NOT NULL,
                    service_name TEXT NOT NULL,
                    deployment_id TEXT NOT NULL,
                    trace_id TEXT NOT NULL,
                    span_id TEXT NOT NULL,
                    parent_span_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    source TEXT NOT NULL,
                    feature TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    input_tokens INTEGER NOT NULL,
                    output_tokens INTEGER NOT NULL,
                    cached_tokens INTEGER NOT NULL,
                    retry_count INTEGER NOT NULL,
                    latency_ms REAL NOT NULL,
                    status TEXT NOT NULL,
                    error_type TEXT NOT NULL,
                    error_message_redacted TEXT NOT NULL,
                    http_status INTEGER NOT NULL,
                    estimated_cost_usd REAL NOT NULL,
                    price_snapshot_id TEXT NOT NULL,
                    cost_type TEXT NOT NULL,
                    user_hash TEXT NOT NULL,
                    attributes_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_te_proj_env_ts
                    ON telemetry_events(org_id, project_id, environment, timestamp);

                CREATE TABLE IF NOT EXISTS otel_spans (
                    span_id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    trace_id TEXT NOT NULL,
                    parent_span_id TEXT NOT NULL,
                    service_name TEXT NOT NULL,
                    name TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    duration_ms REAL NOT NULL,
                    status TEXT NOT NULL,
                    attributes_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_os_proj_trace
                    ON otel_spans(org_id, project_id, trace_id, start_time);

                CREATE TABLE IF NOT EXISTS app_metrics (
                    metric_id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    environment TEXT NOT NULL,
                    metric_name TEXT NOT NULL,
                    value REAL NOT NULL,
                    unit TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    attributes_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_am_proj_ts
                    ON app_metrics(org_id, project_id, environment, metric_name, timestamp);

                CREATE TABLE IF NOT EXISTS app_logs (
                    log_id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    environment TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    service_name TEXT NOT NULL,
                    trace_id TEXT NOT NULL,
                    message TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    attributes_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_al_proj_ts
                    ON app_logs(org_id, project_id, environment, severity, timestamp);
                """
            )

    def insert_events(self, events: list[dict[str, Any]]) -> int:
        if not events:
            return 0
        rows = [
            (
                ev.get("event_id") or str(uuid.uuid4()),
                ev["org_id"],
                ev["project_id"],
                ev.get("environment", "production"),
                ev.get("service_name", "default"),
                ev.get("deployment_id", ""),
                ev.get("trace_id") or uuid.uuid4().hex,
                ev.get("span_id") or uuid.uuid4().hex[:16],
                ev.get("parent_span_id", ""),
                _to_iso(ev.get("timestamp")),
                ev.get("source", "sdk_python"),
                ev.get("feature", "default"),
                ev.get("operation", "chat"),
                ev.get("provider", "unknown"),
                ev.get("model", "unknown"),
                int(ev.get("input_tokens", 0)),
                int(ev.get("output_tokens", 0)),
                int(ev.get("cached_tokens", 0)),
                int(ev.get("retry_count", 0)),
                float(ev.get("latency_ms", 0.0)),
                ev.get("status", "ok"),
                ev.get("error_type", ""),
                ev.get("error_message_redacted", ""),
                int(ev.get("http_status", 200)),
                float(ev.get("estimated_cost_usd", 0.0)),
                ev.get("price_snapshot_id", ""),
                ev.get("cost_type", "estimated"),
                ev.get("user_hash", ""),
                json.dumps(ev.get("attributes") or {}),
            )
            for ev in events
        ]
        with self._lock, self._conn:
            self._conn.executemany(
                """
                INSERT OR REPLACE INTO telemetry_events VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                rows,
            )
        return len(rows)

    def insert_spans(self, spans: list[dict[str, Any]]) -> int:
        if not spans:
            return 0
        rows = [
            (
                sp.get("span_id") or uuid.uuid4().hex[:16],
                sp["org_id"],
                sp["project_id"],
                sp.get("trace_id") or uuid.uuid4().hex,
                sp.get("parent_span_id", ""),
                sp.get("service_name", "default"),
                sp.get("name", "span"),
                sp.get("kind", "CLIENT"),
                _to_iso(sp.get("start_time")),
                _to_iso(sp.get("end_time")),
                float(sp.get("duration_ms", 0.0)),
                sp.get("status", "ok"),
                json.dumps(sp.get("attributes") or {}),
            )
            for sp in spans
        ]
        with self._lock, self._conn:
            self._conn.executemany(
                "INSERT OR REPLACE INTO otel_spans VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
        return len(rows)

    def insert_metrics(self, metrics: list[dict[str, Any]]) -> int:
        if not metrics:
            return 0
        rows = [
            (
                m.get("metric_id") or str(uuid.uuid4()),
                m["org_id"],
                m["project_id"],
                m.get("environment", "production"),
                m["metric_name"],
                float(m.get("value", 0.0)),
                m.get("unit", ""),
                _to_iso(m.get("timestamp")),
                json.dumps(m.get("attributes") or {}),
            )
            for m in metrics
        ]
        with self._lock, self._conn:
            self._conn.executemany(
                "INSERT OR REPLACE INTO app_metrics VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
        return len(rows)

    def insert_logs(self, logs: list[dict[str, Any]]) -> int:
        if not logs:
            return 0
        rows = [
            (
                entry.get("log_id") or str(uuid.uuid4()),
                entry["org_id"],
                entry["project_id"],
                entry.get("environment", "production"),
                entry.get("severity", "INFO"),
                entry.get("service_name", "default"),
                entry.get("trace_id", ""),
                entry.get("message", ""),
                _to_iso(entry.get("timestamp")),
                json.dumps(entry.get("attributes") or {}),
            )
            for entry in logs
        ]
        with self._lock, self._conn:
            self._conn.executemany(
                "INSERT OR REPLACE INTO app_logs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
        return len(rows)

    def _row_to_event(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["attributes"] = json.loads(d.pop("attributes_json", "{}"))
        return d

    def query_events(
        self,
        org_id: str,
        project_id: str,
        environment: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        clauses = ["org_id = ?", "project_id = ?"]
        params: list[Any] = [org_id, project_id]
        if environment:
            clauses.append("environment = ?")
            params.append(environment)
        if since:
            clauses.append("timestamp >= ?")
            params.append(_to_iso(since))
        if until:
            clauses.append("timestamp <= ?")
            params.append(_to_iso(until))
        sql = f"SELECT * FROM telemetry_events WHERE {' AND '.join(clauses)} ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_event(r) for r in rows]

    def query_logs(
        self,
        org_id: str,
        project_id: str,
        environment: str | None = None,
        severity: str | None = None,
        since: datetime | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        clauses = ["org_id = ?", "project_id = ?"]
        params: list[Any] = [org_id, project_id]
        if environment:
            clauses.append("environment = ?")
            params.append(environment)
        if severity:
            clauses.append("severity = ?")
            params.append(severity.upper())
        if since:
            clauses.append("timestamp >= ?")
            params.append(_to_iso(since))
        sql = f"SELECT * FROM app_logs WHERE {' AND '.join(clauses)} ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["attributes"] = json.loads(d.pop("attributes_json", "{}"))
            out.append(d)
        return out

    def query_spans(
        self,
        org_id: str,
        project_id: str,
        trace_id: str | None = None,
        since: datetime | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        clauses = ["org_id = ?", "project_id = ?"]
        params: list[Any] = [org_id, project_id]
        if trace_id:
            clauses.append("trace_id = ?")
            params.append(trace_id)
        if since:
            clauses.append("start_time >= ?")
            params.append(_to_iso(since))
        sql = f"SELECT * FROM otel_spans WHERE {' AND '.join(clauses)} ORDER BY start_time DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["attributes"] = json.loads(d.pop("attributes_json", "{}"))
            out.append(d)
        return out

    def query_metrics(
        self,
        org_id: str,
        project_id: str,
        environment: str | None = None,
        metric_name: str | None = None,
        since: datetime | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        clauses = ["org_id = ?", "project_id = ?"]
        params: list[Any] = [org_id, project_id]
        if environment:
            clauses.append("environment = ?")
            params.append(environment)
        if metric_name:
            clauses.append("metric_name = ?")
            params.append(metric_name)
        if since:
            clauses.append("timestamp >= ?")
            params.append(_to_iso(since))
        sql = f"SELECT * FROM app_metrics WHERE {' AND '.join(clauses)} ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["attributes"] = json.loads(d.pop("attributes_json", "{}"))
            out.append(d)
        return out

    def summarize_window(
        self,
        org_id: str,
        project_id: str,
        environment: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> dict[str, Any]:
        events = self.query_events(org_id, project_id, environment, since, until, limit=25000)
        total = len(events)
        if total == 0:
            return {
                "request_count": 0,
                "error_count": 0,
                "error_rate": 0.0,
                "timeout_count": 0,
                "timeout_rate": 0.0,
                "provider_error_count": 0,
                "provider_error_rate": 0.0,
                "retry_count": 0,
                "retry_rate": 0.0,
                "latency_p50_ms": 0.0,
                "latency_p95_ms": 0.0,
                "input_tokens": 0,
                "output_tokens": 0,
                "cached_tokens": 0,
                "estimated_cost_usd": 0.0,
                "retry_cost_usd": 0.0,
                "cost_per_successful_op_usd": 0.0,
                "success_count": 0,
            }

        latencies = [float(e["latency_ms"]) for e in events]
        errors = sum(1 for e in events if e["status"] in ("error", "timeout"))
        timeouts = sum(1 for e in events if e["status"] == "timeout")
        provider_errors = sum(
            1
            for e in events
            if e["status"] in ("error", "timeout")
            and (e["error_type"].lower().startswith("provider") or e["http_status"] in (429, 500, 502, 503, 504))
        )
        retries = sum(int(e["retry_count"]) for e in events)
        retry_events = sum(1 for e in events if int(e["retry_count"]) > 0)
        in_tok = sum(int(e["input_tokens"]) for e in events)
        out_tok = sum(int(e["output_tokens"]) for e in events)
        cached_tok = sum(int(e["cached_tokens"]) for e in events)
        total_cost = sum(float(e["estimated_cost_usd"]) for e in events)
        retry_cost = sum(
            float(e["estimated_cost_usd"]) * (int(e["retry_count"]) / (1 + int(e["retry_count"])))
            for e in events
            if int(e["retry_count"]) > 0
        )
        success_count = total - errors
        return {
            "request_count": total,
            "error_count": errors,
            "error_rate": round(errors / total, 4),
            "timeout_count": timeouts,
            "timeout_rate": round(timeouts / total, 4),
            "provider_error_count": provider_errors,
            "provider_error_rate": round(provider_errors / total, 4),
            "retry_count": retries,
            "retry_rate": round(retry_events / total, 4),
            "latency_p50_ms": _percentile(latencies, 50),
            "latency_p95_ms": _percentile(latencies, 95),
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "cached_tokens": cached_tok,
            "estimated_cost_usd": round(total_cost, 6),
            "retry_cost_usd": round(retry_cost, 6),
            "cost_per_successful_op_usd": round(total_cost / success_count, 6) if success_count > 0 else 0.0,
            "success_count": success_count,
        }

    def timeseries_buckets(
        self,
        org_id: str,
        project_id: str,
        environment: str | None = None,
        since: datetime | None = None,
        bucket_minutes: int = 5,
    ) -> list[dict[str, Any]]:
        since = since or (datetime.now(UTC) - timedelta(hours=24))
        events = self.query_events(org_id, project_id, environment, since=since, limit=25000)
        buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
        step = max(1, bucket_minutes)
        for ev in events:
            dt = _parse_dt(ev["timestamp"])
            floored = dt.replace(minute=(dt.minute // step) * step, second=0, microsecond=0)
            buckets[floored.isoformat()].append(ev)

        series = []
        for ts in sorted(buckets.keys()):
            items = buckets[ts]
            lats = [float(i["latency_ms"]) for i in items]
            errs = sum(1 for i in items if i["status"] in ("error", "timeout"))
            cost = sum(float(i["estimated_cost_usd"]) for i in items)
            toks = sum(int(i["input_tokens"]) + int(i["output_tokens"]) for i in items)
            series.append(
                {
                    "timestamp": ts,
                    "requests": len(items),
                    "errors": errs,
                    "error_rate": round(errs / len(items), 4),
                    "latency_p50_ms": _percentile(lats, 50),
                    "latency_p95_ms": _percentile(lats, 95),
                    "tokens": toks,
                    "estimated_cost_usd": round(cost, 6),
                }
            )
        return series

    def cost_breakdown(
        self,
        org_id: str,
        project_id: str,
        environment: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        group_by: str = "model",
    ) -> list[dict[str, Any]]:
        allowed = {"model", "provider", "feature", "operation", "environment"}
        key_field = group_by if group_by in allowed else "model"
        events = self.query_events(org_id, project_id, environment, since, until, limit=25000)
        groups: dict[str, dict[str, Any]] = {}
        for ev in events:
            k = str(ev.get(key_field) or "unknown")
            g = groups.setdefault(
                k,
                {
                    "key": k,
                    "requests": 0,
                    "errors": 0,
                    "retries": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cached_tokens": 0,
                    "estimated_cost_usd": 0.0,
                    "retry_cost_usd": 0.0,
                },
            )
            g["requests"] += 1
            if ev["status"] in ("error", "timeout"):
                g["errors"] += 1
            r = int(ev["retry_count"])
            g["retries"] += r
            g["input_tokens"] += int(ev["input_tokens"])
            g["output_tokens"] += int(ev["output_tokens"])
            g["cached_tokens"] += int(ev["cached_tokens"])
            c = float(ev["estimated_cost_usd"])
            g["estimated_cost_usd"] += c
            if r > 0:
                g["retry_cost_usd"] += c * (r / (1 + r))

        result = []
        for g in groups.values():
            g["estimated_cost_usd"] = round(g["estimated_cost_usd"], 6)
            g["retry_cost_usd"] = round(g["retry_cost_usd"], 6)
            success = g["requests"] - g["errors"]
            g["cost_per_success_usd"] = round(g["estimated_cost_usd"] / success, 6) if success > 0 else 0.0
            result.append(g)
        return sorted(result, key=lambda x: x["estimated_cost_usd"], reverse=True)

    def delete_older_than(
        self,
        project_id: str,
        cutoff: datetime,
        *,
        org_id: str | None = None,
        force: bool = False,
    ) -> int:
        cutoff_iso = _to_iso(cutoff)
        deleted = 0
        with self._lock, self._conn:
            for table, ts_col in (
                ("telemetry_events", "timestamp"),
                ("otel_spans", "start_time"),
                ("app_metrics", "timestamp"),
                ("app_logs", "timestamp"),
            ):
                if org_id:
                    cur = self._conn.execute(
                        f"DELETE FROM {table} WHERE org_id = ? AND project_id = ? AND {ts_col} < ?",
                        (org_id, project_id, cutoff_iso),
                    )
                else:
                    cur = self._conn.execute(
                        f"DELETE FROM {table} WHERE project_id = ? AND {ts_col} < ?",
                        (project_id, cutoff_iso),
                    )
                deleted += cur.rowcount
        return deleted

    def healthcheck(self) -> bool:
        try:
            with self._lock:
                self._conn.execute("SELECT 1").fetchone()
            return True
        except Exception:
            return False


class ClickHouseAnalyticsStore(AnalyticsStore):
    """Production ClickHouse analytical store using clickhouse-connect."""

    backend_name = "clickhouse"

    def __init__(self) -> None:
        import clickhouse_connect  # type: ignore[import-not-found]

        settings = get_settings()
        if settings.clickhouse_url:
            parsed = urlparse(settings.clickhouse_url)
            secure = parsed.scheme == "https"
            host = parsed.hostname or settings.clickhouse_host
            port = parsed.port or (8443 if secure else settings.clickhouse_port)
            username = unquote(parsed.username) if parsed.username is not None else settings.clickhouse_user
            password = unquote(parsed.password) if parsed.password is not None else settings.clickhouse_password
            database = parsed.path.lstrip("/") or settings.clickhouse_database
        else:
            secure = False
            host = settings.clickhouse_host
            port = settings.clickhouse_port
            username = settings.clickhouse_user
            password = settings.clickhouse_password
            database = settings.clickhouse_database

        self._client = clickhouse_connect.get_client(
            host=host,
            port=port,
            username=username,
            password=password,
            database=database,
            secure=secure,
        )

    def insert_events(self, events: list[dict[str, Any]]) -> int:
        if not events:
            return 0
        cols = [
            "event_id", "org_id", "project_id", "environment", "service_name", "deployment_id",
            "trace_id", "span_id", "parent_span_id", "timestamp", "source", "feature", "operation",
            "provider", "model", "input_tokens", "output_tokens", "cached_tokens", "retry_count",
            "latency_ms", "status", "error_type", "error_message_redacted", "http_status",
            "estimated_cost_usd", "price_snapshot_id", "cost_type", "user_hash", "attributes",
        ]
        data = [
            [
                ev.get("event_id") or str(uuid.uuid4()),
                ev["org_id"],
                ev["project_id"],
                ev.get("environment", "production"),
                ev.get("service_name", "default"),
                ev.get("deployment_id", ""),
                ev.get("trace_id") or uuid.uuid4().hex,
                ev.get("span_id") or uuid.uuid4().hex[:16],
                ev.get("parent_span_id", ""),
                _parse_dt(_to_iso(ev.get("timestamp"))),
                ev.get("source", "sdk_python"),
                ev.get("feature", "default"),
                ev.get("operation", "chat"),
                ev.get("provider", "unknown"),
                ev.get("model", "unknown"),
                int(ev.get("input_tokens", 0)),
                int(ev.get("output_tokens", 0)),
                int(ev.get("cached_tokens", 0)),
                int(ev.get("retry_count", 0)),
                float(ev.get("latency_ms", 0.0)),
                ev.get("status", "ok"),
                ev.get("error_type", ""),
                ev.get("error_message_redacted", ""),
                int(ev.get("http_status", 200)),
                float(ev.get("estimated_cost_usd", 0.0)),
                ev.get("price_snapshot_id", ""),
                ev.get("cost_type", "estimated"),
                ev.get("user_hash", ""),
                {str(k): str(v) for k, v in (ev.get("attributes") or {}).items()},
            ]
            for ev in events
        ]
        self._client.insert("telemetry_events", data, column_names=cols)
        return len(data)

    def insert_spans(self, spans: list[dict[str, Any]]) -> int:
        if not spans:
            return 0
        cols = [
            "span_id", "org_id", "project_id", "trace_id", "parent_span_id",
            "service_name", "name", "kind", "start_time", "end_time",
            "duration_ms", "status", "attributes",
        ]
        data = [
            [
                sp.get("span_id") or uuid.uuid4().hex[:16],
                sp["org_id"],
                sp["project_id"],
                sp.get("trace_id") or uuid.uuid4().hex,
                sp.get("parent_span_id", ""),
                sp.get("service_name", "default"),
                sp.get("name", "span"),
                sp.get("kind", "CLIENT"),
                _parse_dt(_to_iso(sp.get("start_time"))),
                _parse_dt(_to_iso(sp.get("end_time"))),
                float(sp.get("duration_ms", 0.0)),
                sp.get("status", "ok"),
                {str(k): str(v) for k, v in (sp.get("attributes") or {}).items()},
            ]
            for sp in spans
        ]
        self._client.insert("otel_spans", data, column_names=cols)
        return len(data)

    def insert_metrics(self, metrics: list[dict[str, Any]]) -> int:
        if not metrics:
            return 0
        cols = ["metric_id", "org_id", "project_id", "environment", "metric_name", "value", "unit", "timestamp", "attributes"]
        data = [
            [
                m.get("metric_id") or str(uuid.uuid4()),
                m["org_id"], m["project_id"], m.get("environment", "production"),
                m["metric_name"], float(m.get("value", 0.0)), m.get("unit", ""),
                _parse_dt(_to_iso(m.get("timestamp"))),
                {str(k): str(v) for k, v in (m.get("attributes") or {}).items()},
            ]
            for m in metrics
        ]
        self._client.insert("app_metrics", data, column_names=cols)
        return len(data)

    def insert_logs(self, logs: list[dict[str, Any]]) -> int:
        if not logs:
            return 0
        cols = ["log_id", "org_id", "project_id", "environment", "severity", "service_name", "trace_id", "message", "timestamp", "attributes"]
        data = [
            [
                entry.get("log_id") or str(uuid.uuid4()),
                entry["org_id"], entry["project_id"], entry.get("environment", "production"),
                entry.get("severity", "INFO"), entry.get("service_name", "default"),
                entry.get("trace_id", ""), entry.get("message", ""),
                _parse_dt(_to_iso(entry.get("timestamp"))),
                {str(k): str(v) for k, v in (entry.get("attributes") or {}).items()},
            ]
            for entry in logs
        ]
        self._client.insert("app_logs", data, column_names=cols)
        return len(data)

    def _query_dicts(self, sql: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        res = self._client.query(sql, parameters=params)
        return [dict(zip(res.column_names, row, strict=False)) for row in res.result_rows]

    def query_events(self, org_id, project_id, environment=None, since=None, until=None, limit=500):
        clauses = ["org_id = {org_id:String}", "project_id = {project_id:String}"]
        params: dict[str, Any] = {"org_id": org_id, "project_id": project_id, "limit": limit}
        if environment:
            clauses.append("environment = {env:String}")
            params["env"] = environment
        if since:
            clauses.append("timestamp >= {since:DateTime64(3)}")
            params["since"] = since
        if until:
            clauses.append("timestamp <= {until:DateTime64(3)}")
            params["until"] = until
        sql = f"SELECT * FROM telemetry_events WHERE {' AND '.join(clauses)} ORDER BY timestamp DESC LIMIT {{limit:UInt32}}"
        return self._query_dicts(sql, params)

    def query_logs(self, org_id, project_id, environment=None, severity=None, since=None, limit=200):
        clauses = ["org_id = {org_id:String}", "project_id = {project_id:String}"]
        params: dict[str, Any] = {"org_id": org_id, "project_id": project_id, "limit": limit}
        if environment:
            clauses.append("environment = {env:String}")
            params["env"] = environment
        if severity:
            clauses.append("severity = {sev:String}")
            params["sev"] = severity.upper()
        if since:
            clauses.append("timestamp >= {since:DateTime64(3)}")
            params["since"] = since
        sql = f"SELECT * FROM app_logs WHERE {' AND '.join(clauses)} ORDER BY timestamp DESC LIMIT {{limit:UInt32}}"
        return self._query_dicts(sql, params)

    def query_spans(self, org_id, project_id, trace_id=None, since=None, limit=200):
        clauses = ["org_id = {org_id:String}", "project_id = {project_id:String}"]
        params: dict[str, Any] = {"org_id": org_id, "project_id": project_id, "limit": limit}
        if trace_id:
            clauses.append("trace_id = {tid:String}")
            params["tid"] = trace_id
        if since:
            clauses.append("start_time >= {since:DateTime64(3)}")
            params["since"] = since
        sql = f"SELECT * FROM otel_spans WHERE {' AND '.join(clauses)} ORDER BY start_time DESC LIMIT {{limit:UInt32}}"
        return self._query_dicts(sql, params)

    def query_metrics(self, org_id, project_id, environment=None, metric_name=None, since=None, limit=500):
        clauses = ["org_id = {org_id:String}", "project_id = {project_id:String}"]
        params: dict[str, Any] = {"org_id": org_id, "project_id": project_id, "limit": limit}
        if environment:
            clauses.append("environment = {env:String}")
            params["env"] = environment
        if metric_name:
            clauses.append("metric_name = {mn:String}")
            params["mn"] = metric_name
        if since:
            clauses.append("timestamp >= {since:DateTime64(3)}")
            params["since"] = since
        sql = f"SELECT * FROM app_metrics WHERE {' AND '.join(clauses)} ORDER BY timestamp DESC LIMIT {{limit:UInt32}}"
        return self._query_dicts(sql, params)

    def summarize_window(self, org_id, project_id, environment=None, since=None, until=None):
        clauses = ["org_id = {org_id:String}", "project_id = {project_id:String}"]
        params: dict[str, Any] = {"org_id": org_id, "project_id": project_id}
        if environment:
            clauses.append("environment = {env:String}")
            params["env"] = environment
        if since:
            clauses.append("timestamp >= {since:DateTime64(3)}")
            params["since"] = since
        if until:
            clauses.append("timestamp <= {until:DateTime64(3)}")
            params["until"] = until
        sql = f"""
        SELECT
            count() AS request_count,
            countIf(status IN ('error','timeout')) AS error_count,
            countIf(status = 'timeout') AS timeout_count,
            countIf(status IN ('error','timeout') AND (startsWith(lower(error_type), 'provider') OR http_status IN (429,500,502,503,504))) AS provider_error_count,
            sum(retry_count) AS retry_count,
            countIf(retry_count > 0) AS retry_events,
            quantile(0.5)(latency_ms) AS latency_p50_ms,
            quantile(0.95)(latency_ms) AS latency_p95_ms,
            sum(input_tokens) AS input_tokens,
            sum(output_tokens) AS output_tokens,
            sum(cached_tokens) AS cached_tokens,
            sum(estimated_cost_usd) AS estimated_cost_usd,
            sumIf(estimated_cost_usd * (retry_count / (1 + retry_count)), retry_count > 0) AS retry_cost_usd
        FROM telemetry_events
        WHERE {' AND '.join(clauses)}
        """
        rows = self._query_dicts(sql, params)
        r = rows[0] if rows else {}
        total = int(r.get("request_count") or 0)
        errors = int(r.get("error_count") or 0)
        success = total - errors
        cost = float(r.get("estimated_cost_usd") or 0.0)
        return {
            "request_count": total,
            "error_count": errors,
            "error_rate": round(errors / total, 4) if total else 0.0,
            "timeout_count": int(r.get("timeout_count") or 0),
            "timeout_rate": round(int(r.get("timeout_count") or 0) / total, 4) if total else 0.0,
            "provider_error_count": int(r.get("provider_error_count") or 0),
            "provider_error_rate": round(int(r.get("provider_error_count") or 0) / total, 4) if total else 0.0,
            "retry_count": int(r.get("retry_count") or 0),
            "retry_rate": round(int(r.get("retry_events") or 0) / total, 4) if total else 0.0,
            "latency_p50_ms": round(float(r.get("latency_p50_ms") or 0.0), 2),
            "latency_p95_ms": round(float(r.get("latency_p95_ms") or 0.0), 2),
            "input_tokens": int(r.get("input_tokens") or 0),
            "output_tokens": int(r.get("output_tokens") or 0),
            "cached_tokens": int(r.get("cached_tokens") or 0),
            "estimated_cost_usd": round(cost, 6),
            "retry_cost_usd": round(float(r.get("retry_cost_usd") or 0.0), 6),
            "cost_per_successful_op_usd": round(cost / success, 6) if success > 0 else 0.0,
            "success_count": success,
        }

    def timeseries_buckets(self, org_id, project_id, environment=None, since=None, bucket_minutes=5):
        since = since or (datetime.now(UTC) - timedelta(hours=24))
        clauses = ["org_id = {org_id:String}", "project_id = {project_id:String}", "timestamp >= {since:DateTime64(3)}"]
        params: dict[str, Any] = {"org_id": org_id, "project_id": project_id, "since": since, "mins": max(1, bucket_minutes)}
        if environment:
            clauses.append("environment = {env:String}")
            params["env"] = environment
        sql = f"""
        SELECT
            toStartOfInterval(timestamp, INTERVAL {{mins:UInt32}} MINUTE) AS bucket,
            count() AS requests,
            countIf(status IN ('error','timeout')) AS errors,
            quantile(0.5)(latency_ms) AS latency_p50_ms,
            quantile(0.95)(latency_ms) AS latency_p95_ms,
            sum(input_tokens + output_tokens) AS tokens,
            sum(estimated_cost_usd) AS estimated_cost_usd
        FROM telemetry_events
        WHERE {' AND '.join(clauses)}
        GROUP BY bucket ORDER BY bucket ASC
        """
        return [
            {
                "timestamp": _to_iso(r["bucket"]),
                "requests": int(r["requests"]),
                "errors": int(r["errors"]),
                "error_rate": round(int(r["errors"]) / int(r["requests"]), 4) if r["requests"] else 0.0,
                "latency_p50_ms": round(float(r["latency_p50_ms"] or 0.0), 2),
                "latency_p95_ms": round(float(r["latency_p95_ms"] or 0.0), 2),
                "tokens": int(r["tokens"] or 0),
                "estimated_cost_usd": round(float(r["estimated_cost_usd"] or 0.0), 6),
            }
            for r in self._query_dicts(sql, params)
        ]

    def cost_breakdown(self, org_id, project_id, environment=None, since=None, until=None, group_by="model"):
        allowed = {"model", "provider", "feature", "operation", "environment"}
        col = group_by if group_by in allowed else "model"
        clauses = ["org_id = {org_id:String}", "project_id = {project_id:String}"]
        params: dict[str, Any] = {"org_id": org_id, "project_id": project_id}
        if environment:
            clauses.append("environment = {env:String}")
            params["env"] = environment
        if since:
            clauses.append("timestamp >= {since:DateTime64(3)}")
            params["since"] = since
        if until:
            clauses.append("timestamp <= {until:DateTime64(3)}")
            params["until"] = until
        sql = f"""
        SELECT
            {col} AS key,
            count() AS requests,
            countIf(status IN ('error','timeout')) AS errors,
            sum(retry_count) AS retries,
            sum(input_tokens) AS input_tokens,
            sum(output_tokens) AS output_tokens,
            sum(cached_tokens) AS cached_tokens,
            sum(estimated_cost_usd) AS estimated_cost_usd,
            sumIf(estimated_cost_usd * (retry_count / (1 + retry_count)), retry_count > 0) AS retry_cost_usd
        FROM telemetry_events
        WHERE {' AND '.join(clauses)}
        GROUP BY key ORDER BY estimated_cost_usd DESC
        """
        out = []
        for r in self._query_dicts(sql, params):
            req = int(r["requests"])
            err = int(r["errors"])
            cost = round(float(r["estimated_cost_usd"] or 0.0), 6)
            success = req - err
            out.append({
                "key": str(r["key"]),
                "requests": req,
                "errors": err,
                "retries": int(r["retries"] or 0),
                "input_tokens": int(r["input_tokens"] or 0),
                "output_tokens": int(r["output_tokens"] or 0),
                "cached_tokens": int(r["cached_tokens"] or 0),
                "estimated_cost_usd": cost,
                "retry_cost_usd": round(float(r["retry_cost_usd"] or 0.0), 6),
                "cost_per_success_usd": round(cost / success, 6) if success > 0 else 0.0,
            })
        return out

    def delete_older_than(
        self,
        project_id: str,
        cutoff: datetime,
        *,
        org_id: str | None = None,
        force: bool = False,
    ) -> int:
        # ClickHouse tables enforce retention via TTL rules (migrations/clickhouse/001_init.sql).
        # Avoid firing heavy ALTER TABLE ... DELETE mutations from the 15s worker loop unless forced.
        if not force:
            return 0
        params: dict[str, Any] = {"project_id": project_id, "cutoff": cutoff}
        org_clause = ""
        if org_id:
            org_clause = "org_id = {org_id:String} AND "
            params["org_id"] = org_id
        for table, ts_col in (
            ("telemetry_events", "timestamp"),
            ("otel_spans", "start_time"),
            ("app_metrics", "timestamp"),
            ("app_logs", "timestamp"),
        ):
            self._client.command(
                f"ALTER TABLE {table} DELETE WHERE {org_clause}project_id = {{project_id:String}} AND {ts_col} < {{cutoff:DateTime64(3)}}",
                parameters=params,
            )
        return 0

    def healthcheck(self) -> bool:
        try:
            self._client.command("SELECT 1")
            return True
        except Exception:
            return False


_store: AnalyticsStore | None = None


def get_analytics_store() -> AnalyticsStore:
    global _store
    if _store is not None:
        return _store
    settings = get_settings()
    if settings.storage_mode == "production" or (
        settings.storage_mode == "auto" and bool(settings.clickhouse_url)
    ):
        try:
            _store = ClickHouseAnalyticsStore()
            logger.info("analytics_store_initialized", backend="clickhouse")
            return _store
        except Exception as exc:
            if settings.storage_mode == "production":
                raise
            logger.warning("clickhouse_unavailable_falling_back_local", error=str(exc))
    _store = LocalAnalyticsStore()
    return _store


def reset_analytics_store(store: AnalyticsStore | None = None) -> AnalyticsStore:
    global _store
    _store = store or LocalAnalyticsStore()
    return _store
