from __future__ import annotations

from typing import Any

import httpx


async def list_vercel_deployments(api_token: str, vercel_project_id: str | None = None, limit: int = 10) -> list[dict[str, Any]]:
    if not api_token:
        return []
    params: dict[str, Any] = {"limit": limit}
    if vercel_project_id:
        params["projectId"] = vercel_project_id
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            "https://api.vercel.com/v6/deployments",
            headers={"Authorization": f"Bearer {api_token}"},
            params=params,
        )
        resp.raise_for_status()
        deps = resp.json().get("deployments", [])
        return [
            {
                "version": d.get("uid", "")[:12],
                "commit_sha": (d.get("meta") or {}).get("githubCommitSha", ""),
                "git_ref": (d.get("meta") or {}).get("githubCommitRef", ""),
                "environment": d.get("target") or "staging",
                "status": d.get("state", "READY").lower(),
                "url": f"https://{d['url']}" if d.get("url") else "",
                "source": "vercel",
            }
            for d in deps
        ]


def parse_vercel_webhook(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("payload") or payload
    dep = data.get("deployment") or data
    return {
        "environment": dep.get("target") or data.get("target") or "production",
        "version": str(dep.get("id") or dep.get("uid") or "")[:12],
        "commit_sha": str((dep.get("meta") or {}).get("githubCommitSha", "")),
        "git_ref": str((dep.get("meta") or {}).get("githubCommitRef", "")),
        "source": "vercel",
        "status": str(payload.get("type", "deployment.succeeded")).split(".")[-1],
        "url": f"https://{dep['url']}" if dep.get("url") else "",
        "extra_metadata": {"event_type": payload.get("type", "")},
    }
