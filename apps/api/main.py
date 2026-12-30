from __future__ import annotations

import json
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from apps.api.routers import auth, ingest, observability, projects, webhooks_desktop
from packages.core.analytics import get_analytics_store
from packages.core.config import get_settings
from packages.core.db import db_session, init_db
from packages.core.logging import (
    bind_log_context,
    clear_log_context,
    configure_logging,
    get_logger,
)
from packages.core.queue import get_runtime_bus
from services.cost_intelligence.catalog import seed_model_catalog

REQUEST_COUNT = Counter(
    "sentinel_http_requests_total",
    "Total HTTP requests handled by Sentinel API",
    ["method", "path", "status"],
)
REQUEST_LATENCY = Histogram(
    "sentinel_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    init_db()
    with db_session() as db:
        seeded = seed_model_catalog(db)
        if seeded:
            logger.info("model_catalog_seeded", count=seeded)
    store = get_analytics_store()
    bus = get_runtime_bus()
    logger.info(
        "sentinel_api_started",
        env=settings.env,
        analytics_backend=store.backend_name,
        bus_backend=bus.backend_name,
    )
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Sentinel API",
        description="AI Reliability, Cost Intelligence & Model Optimization Platform",
        version="0.1.0",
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
    async def observability_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        path = request.url.path
        bind_log_context(request_id=req_id, method=request.method, path=path)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            clear_log_context()
        duration = time.perf_counter() - start
        REQUEST_COUNT.labels(request.method, path, str(response.status_code)).inc()
        REQUEST_LATENCY.labels(request.method, path).observe(duration)
        response.headers["X-Request-ID"] = req_id
        return response

    @app.get("/healthz", tags=["health"])
    def healthz():
        return {"status": "ok", "service": "sentinel-api", "version": "0.1.0"}

    @app.get("/readyz", tags=["health"])
    def readyz():
        store = get_analytics_store()
        bus = get_runtime_bus()
        checks = {
            "analytics": store.healthcheck(),
            "runtime_bus": bus.healthcheck(),
        }
        ready = all(checks.values())
        return Response(
            content=json.dumps({
                "ready": ready,
                "checks": checks,
                "analytics_backend": store.backend_name,
                "bus_backend": bus.backend_name,
            }),
            status_code=200 if ready else 503,
            media_type="application/json",
        )

    @app.get("/metrics", tags=["health"])
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    app.include_router(auth.router)
    app.include_router(projects.router)
    app.include_router(ingest.router)
    app.include_router(observability.router)
    app.include_router(webhooks_desktop.router)
    return app


app = create_app()
