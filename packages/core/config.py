from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from cryptography.fernet import Fernet
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_JWT_DEFAULT = "dev-only-insecure-secret-change-via-SENTINEL_JWT_SECRET-in-production"
_SECRET_FILE_FIELDS = (
    "jwt_secret",
    "encryption_key",
    "database_url",
    "clickhouse_url",
    "clickhouse_password",
    "redis_url",
    "metrics_token",
    "llm_api_key",
    "embedding_api_key",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SENTINEL_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    public_web_url: str = "http://localhost:3000"
    public_api_url: str = "http://localhost:8000"

    # Security & Auth
    jwt_secret: str = Field(default=_INSECURE_JWT_DEFAULT)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14
    # Single Fernet key or comma-separated Fernet keys (newest first) for zero-downtime rotation.
    encryption_key: str = ""
    # Optional bearer token required to scrape /metrics (recommended if /metrics is reachable internally).
    metrics_token: str = ""
    # Worker liveness heartbeat file (checked by container HEALTHCHECK).
    worker_heartbeat_file: str = "/tmp/sentinel_worker_heartbeat"
    worker_heartbeat_max_age_seconds: int = 90

    # Storage backends
    storage_mode: Literal["auto", "local", "production"] = "local"
    database_url: str = "sqlite:///./sentinel_local.db"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_recycle_seconds: int = 1800
    # None -> True in dev/staging/test, False in production (use Alembic migrations in prod).
    auto_create_tables: bool | None = None
    enable_pgvector: bool = True
    clickhouse_url: str = ""
    clickhouse_host: str = "localhost"
    clickhouse_port: int = 8123
    clickhouse_user: str = "sentinel"
    clickhouse_password: str = "sentinel"
    clickhouse_database: str = "sentinel"
    redis_url: str = ""
    analytics_sqlite_path: str = "./sentinel_analytics.db"

    # Quotas & Retention
    default_retention_days: int = 30
    rate_limit_ingest_per_min: int = 600
    rate_limit_api_per_min: int = 240
    max_ingest_batch_size: int = 500
    max_investigation_iterations: int = 3

    # Sentinel's own AI layer (provider-agnostic)
    llm_provider: Literal[
        "none", "openai", "anthropic", "gemini", "groq", "litellm", "openai_compatible"
    ] = "none"
    llm_model: str = "openai/gpt-oss-120b"
    llm_api_key: str = ""
    llm_base_url: str = ""
    embedding_provider: Literal["none", "openai", "openai_compatible"] = "none"
    embedding_model: str = "text-embedding-3-small"
    embedding_api_key: str = ""
    embedding_dim: int = 128

    # Optional external integrations (unprefixed env names read via property)
    @property
    def should_auto_create_tables(self) -> bool:
        if self.auto_create_tables is not None:
            return self.auto_create_tables
        return self.env != "production"

    @property
    def encryption_keys(self) -> list[str]:
        return [k.strip() for k in self.encryption_key.split(",") if k.strip()]

    @model_validator(mode="before")
    @classmethod
    def _load_secret_files(cls, data: Any) -> Any:
        """Support Docker/Kubernetes `SENTINEL_<FIELD>_FILE` secret mounts when env value is unset."""
        if not isinstance(data, dict):
            return data
        updated = dict(data)
        for field in _SECRET_FILE_FIELDS:
            if updated.get(field):
                continue
            env_name = f"SENTINEL_{field.upper()}"
            if os.getenv(env_name):
                continue
            file_path = os.getenv(f"{env_name}_FILE", "").strip()
            if file_path:
                path = Path(file_path)
                if not path.is_file():
                    raise ValueError(f"Secret file configured by {env_name}_FILE does not exist: {file_path}")
                updated[field] = path.read_text(encoding="utf-8").strip()
        return updated

    def validate_production_config(self) -> None:
        """Fail fast when running in production with unsafe or development-only settings."""
        if self.env != "production":
            return
        errors: list[str] = []
        if (
            not self.jwt_secret
            or self.jwt_secret == _INSECURE_JWT_DEFAULT
            or self.jwt_secret.startswith("change-me")
            or len(self.jwt_secret) < 32
        ):
            errors.append(
                "SENTINEL_JWT_SECRET must be set to a unique random secret of at least 32 characters."
            )
        if not self.encryption_keys:
            errors.append(
                "SENTINEL_ENCRYPTION_KEY must be set to a dedicated Fernet key (decoupled from JWT secret)."
            )
        else:
            for idx, key in enumerate(self.encryption_keys):
                try:
                    Fernet(key.encode("utf-8"))
                except Exception:
                    errors.append(
                        f"SENTINEL_ENCRYPTION_KEY entry #{idx + 1} is not a valid 32-byte urlsafe base64 Fernet key."
                    )
        if self.storage_mode == "local":
            errors.append("SENTINEL_STORAGE_MODE cannot be 'local' in production (use 'production' or 'auto').")
        if self.database_url.startswith("sqlite"):
            errors.append("SENTINEL_DATABASE_URL cannot use SQLite in production (configure PostgreSQL).")
        if self.storage_mode == "production":
            if not self.redis_url:
                errors.append("SENTINEL_REDIS_URL must be configured when SENTINEL_STORAGE_MODE='production'.")
            if not self.clickhouse_url and self.clickhouse_password in ("", "sentinel", "changeme"):
                errors.append(
                    "SENTINEL_CLICKHOUSE_PASSWORD must be changed from the default when ClickHouse is configured without SENTINEL_CLICKHOUSE_URL."
                )
        origins = self.cors_origin_list
        if not origins or any(o == "*" for o in origins):
            errors.append("SENTINEL_CORS_ORIGINS must list explicit trusted origins (no wildcard '*').")
        elif all(("localhost" in o or "127.0.0.1" in o) for o in origins):
            errors.append("SENTINEL_CORS_ORIGINS contains only localhost origins in production.")
        if errors:
            raise ValueError("Unsafe production configuration:\n- " + "\n- ".join(errors))

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> Settings:
        self.validate_production_config()
        return self

    @property
    def effective_llm_base_url(self) -> str:
        if self.llm_base_url:
            return self.llm_base_url.rstrip("/")
        if self.llm_provider == "groq":
            return "https://api.groq.com/openai/v1"
        return "https://api.openai.com/v1"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def github_app_id(self) -> str:
        return os.getenv("GITHUB_APP_ID", "")

    @property
    def github_app_private_key(self) -> str:
        return os.getenv("GITHUB_APP_PRIVATE_KEY", "")

    @property
    def github_webhook_secret(self) -> str:
        return os.getenv("GITHUB_WEBHOOK_SECRET", "")

    @property
    def github_api_token(self) -> str:
        return os.getenv("GITHUB_API_TOKEN", "")

    @property
    def github_oauth_client_id(self) -> str:
        return os.getenv("GITHUB_OAUTH_CLIENT_ID", "")

    @property
    def github_oauth_client_secret(self) -> str:
        return os.getenv("GITHUB_OAUTH_CLIENT_SECRET", "")

    @property
    def vercel_api_token(self) -> str:
        return os.getenv("VERCEL_API_TOKEN", "")

    @property
    def vercel_webhook_secret(self) -> str:
        return os.getenv("VERCEL_WEBHOOK_SECRET", "")

    @property
    def sentry_auth_token(self) -> str:
        return os.getenv("SENTRY_AUTH_TOKEN", "")

    @property
    def sentry_webhook_secret(self) -> str:
        return os.getenv("SENTRY_WEBHOOK_SECRET", "")

    @property
    def langfuse_host(self) -> str:
        return os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

    @property
    def langfuse_public_key(self) -> str:
        return os.getenv("LANGFUSE_PUBLIC_KEY", "")

    @property
    def langfuse_secret_key(self) -> str:
        return os.getenv("LANGFUSE_SECRET_KEY", "")

    @property
    def litellm_cost_map_url(self) -> str:
        return os.getenv(
            "LITELLM_COST_MAP_URL",
            "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json",
        )

    @property
    def langsmith_tracing(self) -> bool:
        return os.getenv("LANGSMITH_TRACING", "false").lower() in ("1", "true", "yes")

    @property
    def langsmith_api_key(self) -> str:
        return os.getenv("LANGSMITH_API_KEY", "")

    @property
    def langsmith_project(self) -> str:
        return os.getenv("LANGSMITH_PROJECT", "sentinel-investigator")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
