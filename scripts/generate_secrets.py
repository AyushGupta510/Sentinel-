#!/usr/bin/env python3
"""Generate strong production secrets for .env.production (never commit output)."""

from __future__ import annotations

import secrets

from cryptography.fernet import Fernet


def main() -> None:
    print("# Generated secrets — store in your secret manager or .env.production (chmod 600)")
    print(f"SENTINEL_JWT_SECRET={secrets.token_urlsafe(48)}")
    print(f"SENTINEL_ENCRYPTION_KEY={Fernet.generate_key().decode('utf-8')}")
    print(f"SENTINEL_METRICS_TOKEN={secrets.token_urlsafe(32)}")
    print(f"POSTGRES_PASSWORD={secrets.token_urlsafe(32)}")
    print(f"SENTINEL_CLICKHOUSE_PASSWORD={secrets.token_urlsafe(32)}")
    print(f"REDIS_PASSWORD={secrets.token_urlsafe(32)}")
    print(f"GITHUB_WEBHOOK_SECRET={secrets.token_urlsafe(32)}")
    print(f"VERCEL_WEBHOOK_SECRET={secrets.token_urlsafe(32)}")
    print(f"SENTRY_WEBHOOK_SECRET={secrets.token_urlsafe(32)}")


if __name__ == "__main__":
    main()
