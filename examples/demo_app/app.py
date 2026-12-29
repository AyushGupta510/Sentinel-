"""Runnable demo simulator mirroring the documented customer-support AI application scenario.

Usage:
  SENTINEL_API_URL=http://localhost:8000 python examples/demo_app/app.py
"""

from __future__ import annotations

import os
import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "sdks" / "python") not in sys.path:
    sys.path.insert(0, str(ROOT / "sdks" / "python"))

API = os.getenv("SENTINEL_API_URL", "http://localhost:8000").rstrip("/")
DEMO_EMAIL = os.getenv("SENTINEL_DEMO_EMAIL", "demo@sentinel.dev")
DEMO_PASSWORD = os.getenv("SENTINEL_DEMO_PASSWORD", "SentinelDemo!2026")


def seed_demo_scenario(api_url: str = API) -> dict:
    with httpx.Client(base_url=api_url, timeout=15.0) as client:
        # 1. Register or login
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD, "full_name": "Demo Developer", "org_name": "Acme AI"},
        )
        if reg.status_code == 409:
            reg = client.post("/api/v1/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
        reg.raise_for_status()
        tokens = reg.json()
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}

        # 2. Create project
        projects = client.get("/api/v1/projects", headers=headers).json()
        if projects:
            project = projects[0]
        else:
            project = client.post(
                "/api/v1/projects",
                headers=headers,
                json={
                    "name": "AI Customer Support App",
                    "description": "Streamlit + FastAPI customer-support chatbot monitored by Sentinel.",
                    "repo_url": "https://github.com/acme/support-chatbot",
                },
            ).json()
        pid = project["id"]

        # 3. Create API key
        key_resp = client.post(f"/api/v1/projects/{pid}/api-keys", headers=headers, json={"name": "demo-sdk-key"}).json()
        ingest_headers = {"X-Sentinel-API-Key": key_resp["api_key"]}

        # 4. Run repo analysis on our own demo app folder
        client.post(f"/api/v1/projects/{pid}/github/analyze", headers=headers, json={"repo_url": str(ROOT / "examples" / "demo_app")})

        # 5. Record a runbook for RAG
        client.post(
            f"/api/v1/projects/{pid}/runbooks",
            headers=headers,
            json={
                "title": "LLM Timeout & Rate-Limit Runbook",
                "content": (
                    "When OpenAI gpt-4o experiences elevated p95 latency (>2500ms) or HTTP 429 provider errors:\n"
                    "1. Check recent deployments for prompt length regressions.\n"
                    "2. Cap retry amplification with exponential backoff and max 2 retries.\n"
                    "3. Evaluate gemini-2.0-flash or gpt-4o-mini on the customer-support dataset in staging.\n"
                    "4. Never switch production models without staging comparison and human approval."
                ),
                "tags": ["latency", "429", "openai", "fallback"],
            },
        )

        # 6. Record a deployment
        client.post(
            f"/api/v1/projects/{pid}/deployments",
            headers=headers,
            json={
                "environment": "production",
                "version": "v1.4.2",
                "commit_sha": "a1b2c3d4e5f6",
                "git_ref": "main",
                "source": "vercel",
                "status": "succeeded",
            },
        )

        # 7. Emit healthy baseline events (1-2 hours ago) + current spike events (last 4 minutes)
        now = datetime.now(UTC)
        events = []
        rng = random.Random(42)
        # Baseline window (healthy)
        for i in range(40):
            ts = now - timedelta(minutes=90 - i)
            events.append(
                {
                    "timestamp": ts.isoformat(),
                    "environment": "production",
                    "service_name": "support-chatbot",
                    "feature": rng.choice(["customer-support", "ticket-summary", "doc-qa"]),
                    "operation": "chat",
                    "provider": "openai",
                    "model": "gpt-4o-mini" if i % 3 else "gpt-4o",
                    "input_tokens": rng.randint(350, 750),
                    "output_tokens": rng.randint(120, 280),
                    "cached_tokens": rng.randint(0, 120),
                    "retry_count": 0,
                    "latency_ms": rng.uniform(420, 920),
                    "status": "ok",
                    "http_status": 200,
                }
            )
        # Recent spike window (triggers latency + error + retry alerts!)
        for i in range(25):
            ts = now - timedelta(seconds=240 - i * 8)
            is_err = i % 4 == 0
            events.append(
                {
                    "timestamp": ts.isoformat(),
                    "environment": "production",
                    "service_name": "support-chatbot",
                    "feature": "customer-support",
                    "operation": "chat",
                    "provider": "openai",
                    "model": "gpt-4o",
                    "input_tokens": rng.randint(1100, 2200),
                    "output_tokens": rng.randint(250, 500),
                    "cached_tokens": 0,
                    "retry_count": 2 if is_err else 1,
                    "latency_ms": rng.uniform(2600, 4800),
                    "status": "timeout" if i % 8 == 0 else ("error" if is_err else "ok"),
                    "error_type": "ProviderTimeout" if i % 8 == 0 else ("ProviderRateLimit" if is_err else ""),
                    "error_message": "Upstream rate limit exceeded for user john@example.com" if is_err else "",
                    "http_status": 504 if i % 8 == 0 else (429 if is_err else 200),
                }
            )
        ingest = client.post("/api/v1/ingest/events", headers=ingest_headers, json={"events": events}).json()
        client.post(
            "/api/v1/ingest/logs",
            headers=ingest_headers,
            json={
                "logs": [
                    {
                        "severity": "ERROR",
                        "service_name": "support-chatbot",
                        "message": "OpenAI 429 rate limit hit; retrying request with key sk-1234567890abcdefghijklmnop",
                    }
                ]
            },
        )

        # 8. Create workload profile + eval dataset + run Model Advisor
        wp = client.post(
            f"/api/v1/projects/{pid}/workloads",
            headers=headers,
            json={
                "name": "Support Chatbot Workload",
                "task_type": "customer_support",
                "required_capabilities": ["structured_output", "tool_calling"],
                "max_latency_ms": 2000,
                "quality_threshold": 0.80,
                "budget_priority": "balanced",
                "avg_input_tokens": 900,
                "avg_output_tokens": 260,
                "current_model": "gpt-4o",
            },
        ).json()
        eval_res = client.post(
            f"/api/v1/projects/{pid}/eval-runs",
            headers=headers,
            json={"workload_profile_id": wp["id"]},
        ).json()

        # 9. Detect cost anomalies & investigate first incident
        client.post(f"/api/v1/projects/{pid}/costs/detect-anomalies", headers=headers)
        incidents = client.get(f"/api/v1/projects/{pid}/incidents", headers=headers).json()
        inv = None
        if incidents:
            inv = client.post(f"/api/v1/projects/{pid}/incidents/{incidents[0]['id']}/investigate", headers=headers).json()

        return {
            "project_id": pid,
            "ingested": ingest,
            "eval_run_id": eval_res.get("id"),
            "incidents": len(incidents),
            "investigation_id": inv.get("investigation", {}).get("id") if inv else None,
            "login": {"email": DEMO_EMAIL, "password": DEMO_PASSWORD},
        }


if __name__ == "__main__":
    result = seed_demo_scenario()
    print("Demo scenario seeded successfully:")
    for k, v in result.items():
        print(f"  {k}: {v}")
