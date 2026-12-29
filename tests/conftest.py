from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.main import create_app
from packages.core.analytics import LocalAnalyticsStore, reset_analytics_store
from packages.core.config import get_settings
from packages.core.db import db_session, init_db, reset_engine
from packages.core.queue import reset_runtime_bus
from services.cost_intelligence.catalog import seed_model_catalog


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_sentinel.db"
    analytics_file = tmp_path / "test_analytics.db"

    os.environ["SENTINEL_STORAGE_MODE"] = "local"
    os.environ["SENTINEL_DATABASE_URL"] = f"sqlite:///{db_file}"
    os.environ["SENTINEL_ANALYTICS_SQLITE_PATH"] = str(analytics_file)
    os.environ["SENTINEL_JWT_SECRET"] = "test-secret-key-for-sentinel-unit-integration-tests-32chars+"
    get_settings.cache_clear()

    reset_engine(f"sqlite:///{db_file}")
    init_db()
    reset_analytics_store(LocalAnalyticsStore(str(analytics_file)))
    reset_runtime_bus()

    with db_session() as db:
        seed_model_catalog(db)

    app = create_app()
    with TestClient(app) as tc:
        yield tc
