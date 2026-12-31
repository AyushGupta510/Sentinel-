#!/usr/bin/env python3
"""Idempotently apply migrations/clickhouse/001_init.sql to a ClickHouse instance."""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.core.config import get_settings  # noqa: E402

SCHEMA_FILE = ROOT / "migrations" / "clickhouse" / "001_init.sql"


def split_sql_statements(sql_text: str) -> list[str]:
    cleaned_lines = [
        line for line in sql_text.splitlines() if not line.strip().startswith("--")
    ]
    joined = "\n".join(cleaned_lines)
    return [stmt.strip() for stmt in joined.split(";") if stmt.strip()]


def main() -> int:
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

    client = clickhouse_connect.get_client(
        host=host,
        port=port,
        username=username,
        password=password,
        database=database,
        secure=secure,
    )
    statements = split_sql_statements(SCHEMA_FILE.read_text(encoding="utf-8"))
    for idx, stmt in enumerate(statements, start=1):
        client.command(stmt)
        print(f"[clickhouse-init] applied statement {idx}/{len(statements)}")
    print("[clickhouse-init] schema bootstrap complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
