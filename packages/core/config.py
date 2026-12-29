from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    jwt_secret: str = Field(
        default="dev-only-insecure-secret-change-via-SENTINEL_JWT_SECRET-in-production"
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 14
    encryption_key: str = ""

    # Storage backends
    storage_mode: Literal["auto", "local", "production"] = "local"
    database_url: str = "sqlite:///./sentinel_local.db"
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
        "none", "openai", "anthropic", "gemini", "litellm", "openai_compatible"
    ] = "none"
    llm_model: str = "gpt-4o-mini"
    llm_api_key: str = ""
    llm_base_url: str = ""
    embedding_provider: Literal["none", "openai", "openai_compatible"] = "none"
    embedding_model: str = "text-embedding-3-small"
    embedding_api_key: str = ""
    embedding_dim: int = 128

    # Optional external integrations (unprefixed env names read via property)
    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def github_app_id(self) -> str:
        return os.getenv("GITHUB_APP_ID", "")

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
    def litellm_proxy_url(self) -> str:
        return os.getenv("LITELLM_PROXY_URL", "")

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
