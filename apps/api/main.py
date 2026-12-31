from __future__ import annotations

import asyncio
import hmac
import json
import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy import text

from apps.api.routers import auth, ingest, observability, projects, webhooks_desktop
from packages.core.analytics import get_analytics_store
from packages.core.config import get_settings
from packages.core.db import db_session, get_engine, init_db
from packages.core.logging import (
    bind_log_context,
    clear_log_context,
    configure_logging,
    get_logger,
)
from packages.core.queue import get_runtime_bus
from services.cost_intelligence.catalog import seed_model_catalog
from services.notifications.hub import NOTIFICATIONS_PUBSUB_CHANNEL, hub

REQUEST_COUNT = Counter(
    "sentinel_http_requests_total",
    "Total HTTP requests handled by Sentinel API",
    ["method", "route", "status"],
)
REQUEST_LATENCY = Histogram(
    "sentinel_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "route"],
)

logger = get_logger(__name__)

_ALEMBIC_INI_PATH = Path(__file__).resolve().parents[2] / "migrations" / "postgres" / "alembic.ini"


def _expected_alembic_head() -> str | None:
    try:
        if not _ALEMBIC_INI_PATH.is_file():
            return None
        cfg = AlembicConfig(str(_ALEMBIC_INI_PATH))
        script = ScriptDirectory.from_config(cfg)
        heads = script.get_heads()
        return heads[0] if len(heads) == 1 else ",".join(sorted(heads))
    except Exception:
        return None


def _check_database_and_migrations() -> tuple[bool, bool, dict[str, Any]]:
    """Return (db_ok, migrations_ok, details)."""
    engine = get_engine()
    dialect = engine.dialect.name
    details: dict[str, Any] = {"dialect": dialect}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            expected = _expected_alembic_head()
            current: str | None = None
            has_alembic_table = False
            try:
                row = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).first()
                has_alembic_table = True
                current = str(row[0]) if row else None
            except Exception:
                has_alembic_table = False
    except Exception as exc:
        logger.warning("readiness_db_check_failed", error=str(exc))
        details["error"] = type(exc).__name__
        return False, False, details

    details["current_revision"] = current
    details["expected_revision"] = expected
    details["alembic_version_table"] = has_alembic_table

    settings = get_settings()
    if settings.env == "production":
        migrations_ok = bool(expected and current == expected)
    else:
        # In dev/test using auto_create_tables, alembic_version may be absent.
        migrations_ok = (current == expected) if (has_alembic_table and expected) else True
    return True, migrations_ok, details


def _check_worker_liveness(bus: Any) -> dict[str, Any]:
    settings = get_settings()
    max_age = max(15, settings.worker_heartbeat_max_age_seconds)
    hb = bus.cache.get("worker:heartbeat")
    if isinstance(hb, dict) and hb.get("ts"):
        try:
            age = max(0.0, time.time() - float(hb["ts"]))
            return {
                "status": "ok" if age <= max_age else "stale",
                "age_seconds": round(age, 1),
                "last_cycle": hb.get("last_cycle"),
            }
        except (TypeError, ValueError):
            pass

    hb_file = settings.worker_heartbeat_file
    if hb_file:
        try:
            path = Path(hb_file)
            if path.is_file():
                ts = float(path.read_text(encoding="utf-8").strip())
                age = max(0.0, time.time() - ts)
                return {
                    "status": "ok" if age <= max_age else "stale",
                    "age_seconds": round(age, 1),
                    "source": "heartbeat_file",
                }
        except (OSError, TypeError, ValueError):
            pass

    return {"status": "unknown", "age_seconds": None}


def _route_label(request: Request) -> str:
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    return str(route_path) if route_path else "unmatched"


async def _redis_notification_bridge(pubsub) -> None:
    """Forward notifications published by separate worker processes into local WebSocket clients."""
    try:
        while True:
            msg = await asyncio.to_thread(pubsub.get_message, timeout=1.0)
            if msg and msg.get("type") == "message" and msg.get("data"):
                try:
                    envelope = json.loads(msg["data"])
                    org_id = envelope.get("org_id")
                    payload = envelope.get("message")
                    if org_id and isinstance(payload, dict):
                        await hub.broadcast(org_id, payload)
                except Exception as exc:
                    logger.warning("redis_pubsub_forward_failed", error=str(exc))
            await asyncio.sleep(0.05)
    except asyncio.CancelledError:
        pass
    finally:
        try:
            pubsub.close()
        except Exception:
            pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    settings.validate_production_config()
    init_db()
    with db_session() as db:
        seeded = seed_model_catalog(db)
        if seeded:
            logger.info("model_catalog_seeded", count=seeded)
    store = get_analytics_store()
    bus = get_runtime_bus()
    bridge_task: asyncio.Task | None = None
    pubsub = bus.pubsub.create_redis_pubsub(NOTIFICATIONS_PUBSUB_CHANNEL)
    if pubsub is not None:
        bridge_task = asyncio.create_task(_redis_notification_bridge(pubsub))
        logger.info("redis_notification_bridge_started", channel=NOTIFICATIONS_PUBSUB_CHANNEL)
    logger.info(
        "sentinel_api_started",
        env=settings.env,
        storage_mode=settings.storage_mode,
        analytics_backend=store.backend_name,
        bus_backend=bus.backend_name,
    )
    try:
        yield
    finally:
        if bridge_task is not None:
            bridge_task.cancel()
            try:
                await bridge_task
            except asyncio.CancelledError:
                pass


def create_app() -> FastAPI:
    settings = get_settings()
    hide_docs = settings.env == "production" and not settings.debug
    app = FastAPI(
        title="Sentinel API",
        description="AI Reliability, Cost Intelligence & Model Optimization Platform",
        version=os.getenv("SENTINEL_VERSION", "0.1.0"),
        docs_url=None if hide_docs else "/docs",
        redoc_url=None if hide_docs else "/redoc",
        openapi_url=None if hide_docs else "/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def observability_and_security_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        bind_log_context(request_id=req_id, method=request.method, path=request.url.path)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            clear_log_context()
        duration = time.perf_counter() - start
        route_tpl = _route_label(request)
        REQUEST_COUNT.labels(request.method, route_tpl, str(response.status_code)).inc()
        REQUEST_LATENCY.labels(request.method, route_tpl).observe(duration)
        response.headers["X-Request-ID"] = req_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if settings.env == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=63072000; includeSubDomains; preload"
            )
        return response

    @app.get("/healthz", tags=["health"])
    def healthz():
        return {
            "status": "ok",
            "service": "sentinel-api",
            "version": os.getenv("SENTINEL_VERSION", "0.1.0"),
            "env": settings.env,
        }

    @app.get("/readyz", tags=["health"])
    def readyz():
        current_settings = get_settings()
        store = get_analytics_store()
        bus = get_runtime_bus()
        db_ok, migrations_ok, db_details = _check_database_and_migrations()
        analytics_ok = store.healthcheck()
        bus_ok = bus.healthcheck()
        worker_info = _check_worker_liveness(bus)

        checks = {
            "database": db_ok,
            "migrations": migrations_ok,
            "analytics": analytics_ok,
            "runtime_bus": bus_ok,
        }
        production_ready_backends = (
            db_details["dialect"] == "postgresql"
            and store.backend_name == "clickhouse"
            and bus.backend_name == "redis"
        )
        ready = all(checks.values()) and (
            production_ready_backends if current_settings.env == "production" else True
        )
        return Response(
            content=json.dumps(
                {
                    "ready": ready,
                    "env": current_settings.env,
                    "version": os.getenv("SENTINEL_VERSION", "0.1.0"),
                    "checks": checks,
                    "database": db_details,
                    "analytics_backend": store.backend_name,
                    "bus_backend": bus.backend_name,
                    "production_ready_backends": production_ready_backends,
                    "worker": worker_info,
                }
            ),
            status_code=200 if ready else 503,
            media_type="application/json",
        )

    @app.get("/metrics", tags=["health"])
    def metrics(request: Request):
        current_settings = get_settings()
        if current_settings.metrics_token:
            auth_header = request.headers.get("Authorization", "")
            provided = auth_header.split(" ", 1)[1].strip() if auth_header.lower().startswith("bearer ") else ""
            if not provided or not hmac.compare_digest(provided, current_settings.metrics_token):
                return Response(
                    content=json.dumps({"detail": "Unauthorized metrics scrape"}),
                    status_code=401,
                    media_type="application/json",
                )
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    app.include_router(auth.router)
    app.include_router(projects.router)
    app.include_router(ingest.router)
    app.include_router(observability.router)
    app.include_router(webhooks_desktop.router)
    return app


app = create_app()
