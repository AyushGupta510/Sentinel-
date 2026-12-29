from __future__ import annotations

from typing import Any

import httpx


async def fetch_langfuse_traces(host: str, public_key: str, secret_key: str, limit: int = 20) -> list[dict[str, Any]]:
    """Optional evidence adapter to import Langfuse traces when credentials are configured."""
    if not public_key or not secret_key:
        return []
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            f"{host.rstrip('/')}/api/public/traces",
            auth=(public_key, secret_key),
            params={"limit": limit},
        )
        resp.raise_for_status()
        return resp.json().get("data", [])
