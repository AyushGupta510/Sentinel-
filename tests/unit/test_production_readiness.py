from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from apps.api.main import create_app
from apps.worker.main import _cleanup_expired_auth_artifacts, run_worker_cycle
from packages.core.config import Settings, get_settings
from packages.core.db import db_session, normalize_database_url
from packages.core.logging import redact_sensitive_fields
from packages.core.models import DesktopPairingSession, RefreshToken, User
from packages.core.security import decrypt_secret, encrypt_secret, hash_api_key


def _valid_prod_kwargs(**overrides) -> dict:
    base = {
        "_env_file": None,
        "env": "production",
        "storage_mode": "production",
        "database_url": "postgresql+psycopg://sentinel:strongpass@db:5432/sentinel",
        "redis_url": "redis://:strongredispass@redis:6379/0",
        "clickhouse_password": "strongchpassword",
        "jwt_secret": secrets.token_urlsafe(48),
        "encryption_key": Fernet.generate_key().decode("utf-8"),
        "cors_origins": "https://app.sentinel.example.com",
        "public_api_url": "https://api.sentinel.example.com",
        "public_web_url": "https://app.sentinel.example.com",
    }
    base.update(overrides)
    return base


def test_production_config_rejects_unsafe_settings():
    # Valid config passes
    s = Settings(**_valid_prod_kwargs())
    assert s.should_auto_create_tables is False

    bad_cases = [
        {"jwt_secret": "short"},
        {"jwt_secret": "change-me-" + "x" * 40},
        {"encryption_key": ""},
        {"encryption_key": "not-a-valid-fernet-key"},
        {"storage_mode": "local"},
        {"database_url": "sqlite:///./local.db"},
        {"redis_url": ""},
        {"clickhouse_password": "sentinel"},
        {"cors_origins": "*"},
        {"cors_origins": "http://localhost:3000"},
    ]
    for override in bad_cases:
        with pytest.raises(ValueError, match="Unsafe production configuration"):
            Settings(**_valid_prod_kwargs(**override))


def test_config_loads_secrets_from_file_env(tmp_path, monkeypatch):
    jwt_val = secrets.token_urlsafe(48)
    fernet_val = Fernet.generate_key().decode("utf-8")
    jwt_file = tmp_path / "jwt.txt"
    key_file = tmp_path / "fernet.txt"
    jwt_file.write_text(jwt_val + "\n", encoding="utf-8")
    key_file.write_text(fernet_val + "\n", encoding="utf-8")

    monkeypatch.delenv("SENTINEL_JWT_SECRET", raising=False)
    monkeypatch.delenv("SENTINEL_ENCRYPTION_KEY", raising=False)
    monkeypatch.setenv("SENTINEL_JWT_SECRET_FILE", str(jwt_file))
    monkeypatch.setenv("SENTINEL_ENCRYPTION_KEY_FILE", str(key_file))

    kwargs = _valid_prod_kwargs()
    kwargs.pop("jwt_secret")
    kwargs.pop("encryption_key")
    s = Settings(**kwargs)
    assert s.jwt_secret == jwt_val
    assert s.encryption_key == fernet_val


def test_multifernet_zero_downtime_key_rotation(monkeypatch):
    old_key = Fernet.generate_key().decode("utf-8")
    new_key = Fernet.generate_key().decode("utf-8")

    monkeypatch.setenv("SENTINEL_ENCRYPTION_KEY", old_key)
    get_settings.cache_clear()
    cipher_old = encrypt_secret("top-secret-integration-token")

    monkeypatch.setenv("SENTINEL_ENCRYPTION_KEY", f"{new_key},{old_key}")
    get_settings.cache_clear()
    assert decrypt_secret(cipher_old) == "top-secret-integration-token"

    cipher_new = encrypt_secret("rotated-secret")
    monkeypatch.setenv("SENTINEL_ENCRYPTION_KEY", new_key)
    get_settings.cache_clear()
    assert decrypt_secret(cipher_new) == "rotated-secret"
    get_settings.cache_clear()


def test_structured_logging_redacts_secrets_and_pii():
    event = {
        "event": "api_error",
        "database_url": "postgresql://u:p@host/db",
        "redis_url": "redis://:secret@redis:6379/0",
        "authorization": "Bearer eyJabc.def.ghi",
        "msg": "failed for alice@example.com with sk-1234567890abcdefghijklmnop and AKIAIOSFODNN7EXAMPLE",
        "nested": {"api_key": "snt_1234567890abcdefghijklmnop", "ok": "visible"},
    }
    scrubbed = redact_sensitive_fields(None, "info", event)
    assert scrubbed["database_url"] == "[REDACTED]"
    assert scrubbed["redis_url"] == "[REDACTED]"
    assert scrubbed["authorization"] == "[REDACTED]"
    assert scrubbed["nested"]["api_key"] == "[REDACTED]"
    assert scrubbed["nested"]["ok"] == "visible"
    assert "alice@example.com" not in scrubbed["msg"]
    assert "sk-123456" not in scrubbed["msg"]
    assert "AKIAIOSFODNN7EXAMPLE" not in scrubbed["msg"]


def test_security_headers_and_metrics_protection_and_route_templates(client: TestClient, monkeypatch):
    # 1. Security headers always set
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "Permissions-Policy" in r.headers
    assert "X-Request-ID" in r.headers

    # 2. High-cardinality UUID path must be normalized to route template in Prometheus labels
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "metrics@sentinel.dev",
            "password": "StrongPassword!123",
            "full_name": "Metrics User",
            "org_name": "Metrics Org",
        },
    )
    tok = reg.json()["access_token"]
    proj = client.post("/api/v1/projects", headers={"Authorization": f"Bearer {tok}"}, json={"name": "Metrics App"})
    assert proj.status_code == 201, proj.text
    pid = proj.json()["id"]
    client.get(f"/api/v1/projects/{pid}/overview", headers={"Authorization": f"Bearer {tok}"})

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert pid not in metrics_resp.text
    assert 'route="/api/v1/projects/{project_id}/overview"' in metrics_resp.text

    # 3. Optional SENTINEL_METRICS_TOKEN enforces bearer auth on /metrics
    monkeypatch.setenv("SENTINEL_METRICS_TOKEN", "scrape-secret-token")
    get_settings.cache_clear()
    try:
        assert client.get("/metrics").status_code == 401
        assert client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert client.get("/metrics", headers={"Authorization": "Bearer scrape-secret-token"}).status_code == 200
    finally:
        get_settings.cache_clear()


def test_readyz_reports_non_production_backends_and_worker_heartbeat(client: TestClient, tmp_path, monkeypatch):
    hb_file = tmp_path / "worker.hb"
    monkeypatch.setenv("SENTINEL_WORKER_HEARTBEAT_FILE", str(hb_file))
    get_settings.cache_clear()
    try:
        r = client.get("/readyz")
        assert r.status_code == 200
        body = r.json()
        assert body["checks"]["database"] is True
        assert body["checks"]["migrations"] is True
        assert body["checks"]["analytics"] is True
        assert body["checks"]["runtime_bus"] is True
        assert body["production_ready_backends"] is False

        # Worker cycle writes heartbeat file & cache so /readyz reports worker ok
        run_worker_cycle()
        assert hb_file.is_file()
        r2 = client.get("/readyz")
        assert r2.json()["worker"]["status"] == "ok"
    finally:
        get_settings.cache_clear()


def test_worker_prunes_expired_refresh_tokens_and_pairing_sessions(client: TestClient):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "prune@sentinel.dev",
            "password": "StrongPassword!123",
            "full_name": "Pruner",
            "org_name": "Prune Org",
        },
    ).json()
    user_id = reg["user"]["id"]
    org_id = reg["organization"]["id"]
    past = datetime.now(UTC) - timedelta(days=2)

    with db_session() as db:
        assert db.get(User, user_id) is not None
        db.add(RefreshToken(user_id=user_id, token_hash=hash_api_key("expired-rt"), expires_at=past))
        db.add(
            DesktopPairingSession(
                org_id=org_id,
                user_id=user_id,
                device_name="Old",
                code_hash=hash_api_key("SNT-OLD1-OLD2"),
                event_filters=["incident"],
                expires_at=past,
            )
        )
        db.flush()
        rt_pruned, ps_pruned = _cleanup_expired_auth_artifacts(db, datetime.now(UTC))
        assert rt_pruned >= 1
        assert ps_pruned >= 1


def test_normalize_database_url_maps_paas_postgres_to_psycopg():
    assert (
        normalize_database_url("postgres://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql+psycopg://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert normalize_database_url("sqlite:///./local.db") == "sqlite:///./local.db"


def test_production_app_hides_docs_and_sets_hsts(monkeypatch):
    for k, v in _valid_prod_kwargs().items():
        if k == "_env_file":
            continue
        monkeypatch.setenv(f"SENTINEL_{k.upper()}", str(v))
    get_settings.cache_clear()
    try:
        prod_app = create_app()
        assert prod_app.docs_url is None
        assert prod_app.openapi_url is None
        c = TestClient(prod_app)
        resp = c.get("/healthz")
        assert resp.status_code == 200
        assert "Strict-Transport-Security" in resp.headers
    finally:
        get_settings.cache_clear()
