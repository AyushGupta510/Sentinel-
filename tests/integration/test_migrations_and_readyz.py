from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from scripts.verify_deployment import verify_target

ROOT = Path(__file__).resolve().parents[2]


def test_alembic_upgrade_downgrade_upgrade_cycle(tmp_path):
    db_path = tmp_path / "mig_test.db"
    env = os.environ.copy()
    env["SENTINEL_DATABASE_URL"] = f"sqlite:///{db_path}"
    env["SENTINEL_ENV"] = "test"
    env["SENTINEL_STORAGE_MODE"] = "local"

    alembic_cmd = [str(Path(sys.executable).parent / "alembic"), "-c", "migrations/postgres/alembic.ini"]

    subprocess.run([*alembic_cmd, "upgrade", "head"], cwd=ROOT, env=env, check=True)
    eng = create_engine(f"sqlite:///{db_path}")
    insp = inspect(eng)
    tables = set(insp.get_table_names())
    assert "desktop_pairing_sessions" in tables
    assert "acknowledged_at" in {c["name"] for c in insp.get_columns("notifications")}
    assert "ix_refresh_tokens_expires_at" in {i["name"] for i in insp.get_indexes("refresh_tokens")}
    eng.dispose()

    subprocess.run([*alembic_cmd, "downgrade", "0001_initial"], cwd=ROOT, env=env, check=True)
    eng = create_engine(f"sqlite:///{db_path}")
    insp = inspect(eng)
    assert "desktop_pairing_sessions" not in set(insp.get_table_names())
    eng.dispose()

    subprocess.run([*alembic_cmd, "upgrade", "head"], cwd=ROOT, env=env, check=True)
    eng = create_engine(f"sqlite:///{db_path}")
    insp = inspect(eng)
    assert "desktop_pairing_sessions" in set(insp.get_table_names())
    eng.dispose()


def test_verify_deployment_refuses_to_claim_prod_ready_on_local_backends(client: TestClient):
    # Wrap FastAPI TestClient as an httpx.Client stand-in so verify_target runs against the live app.
    class _ClientAdapter:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return client

        def __exit__(self, *args):
            return False

    with patch("scripts.verify_deployment.httpx.Client", _ClientAdapter):
        # Local verification + full SDK smoke test passes:
        ok_local, errs_local, _notes = verify_target(
            api_url="http://testserver",
            require_production=False,
            smoke_test=True,
        )
        assert ok_local is True, errs_local

        # Strict production verification MUST FAIL on local SQLite / in-memory backends:
        ok_prod, errs_prod, _ = verify_target(
            api_url="http://testserver",
            require_production=True,
        )
        assert ok_prod is False
        joined = "\n".join(errs_prod)
        assert "env='production'" in joined
        assert "NOT production-grade" in joined
        assert "Strict-Transport-Security" in joined
        assert isinstance(httpx.Client, type)
