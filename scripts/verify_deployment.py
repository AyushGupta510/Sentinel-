#!/usr/bin/env python3
"""Deep deployment verification gate for Project Sentinel.

Exits non-zero if any required check fails. Refuses to declare production readiness
when --require-production is set unless PostgreSQL, ClickHouse, Redis, Alembic head
migration, security headers, and (optionally) worker heartbeat & SDK smoke ingestion pass.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from typing import Any

import httpx

REQUIRED_SECURITY_HEADERS = (
    "x-content-type-options",
    "x-frame-options",
    "referrer-policy",
    "permissions-policy",
    "x-request-id",
)


def verify_target(
    *,
    api_url: str,
    web_url: str = "",
    require_production: bool = False,
    check_worker: bool = False,
    metrics_token: str = "",
    smoke_test: bool = False,
    timeout_seconds: float = 10.0,
) -> tuple[bool, list[str], list[str]]:
    errors: list[str] = []
    notes: list[str] = []
    base = api_url.rstrip("/")

    with httpx.Client(timeout=timeout_seconds, follow_redirects=False) as client:
        # 1. Liveness + security headers
        try:
            r = client.get(f"{base}/healthz")
            if r.status_code != 200:
                errors.append(f"/healthz returned HTTP {r.status_code}")
            else:
                body = r.json()
                notes.append(f"healthz ok (version={body.get('version')}, env={body.get('env')})")
                hdrs = {k.lower(): v for k, v in r.headers.items()}
                missing = [h for h in REQUIRED_SECURITY_HEADERS if h not in hdrs]
                if missing:
                    errors.append(f"Missing required security headers on /healthz: {', '.join(missing)}")
                if require_production and "strict-transport-security" not in hdrs:
                    errors.append("Missing Strict-Transport-Security header on /healthz in production mode")
        except Exception as exc:
            errors.append(f"/healthz unreachable: {exc}")
            return False, errors, notes

        # 2. Deep readiness check
        try:
            r = client.get(f"{base}/readyz")
            data: dict[str, Any] = r.json() if r.content else {}
            if r.status_code != 200 or not data.get("ready"):
                errors.append(f"/readyz failed (HTTP {r.status_code}): {json.dumps(data)}")
            else:
                notes.append(
                    f"readyz ok (db={data.get('database', {}).get('dialect')}, "
                    f"analytics={data.get('analytics_backend')}, bus={data.get('bus_backend')}, "
                    f"rev={data.get('database', {}).get('current_revision')})"
                )

            if require_production:
                if data.get("env") != "production":
                    errors.append(f"Expected env='production', got '{data.get('env')}'")
                if not data.get("production_ready_backends"):
                    errors.append(
                        "Backends are NOT production-grade (require postgresql + clickhouse + redis; "
                        f"got db={data.get('database', {}).get('dialect')}, "
                        f"analytics={data.get('analytics_backend')}, bus={data.get('bus_backend')})"
                    )
                if not data.get("checks", {}).get("migrations"):
                    errors.append("Database migrations are not at Alembic head")

            if check_worker:
                worker_status = (data.get("worker") or {}).get("status")
                if worker_status != "ok":
                    errors.append(
                        f"Background worker heartbeat is '{worker_status}' "
                        f"(age={data.get('worker', {}).get('age_seconds')}s)"
                    )
                else:
                    notes.append(f"worker heartbeat ok (age={data.get('worker', {}).get('age_seconds')}s)")
        except Exception as exc:
            errors.append(f"/readyz check error: {exc}")

        # 3. Verify removed non-SDK gateways stay disabled (404)
        for dead_path in ("/gateway/openai/v1/chat/completions", "/api/v1/ingest/litellm", "/v1/traces", "/v1/metrics"):
            try:
                resp = client.post(f"{base}{dead_path}", json={})
                if resp.status_code != 404:
                    errors.append(f"Deprecated non-SDK route {dead_path} returned HTTP {resp.status_code} (expected 404)")
            except Exception as exc:
                errors.append(f"Failed checking deprecated route {dead_path}: {exc}")

        # 4. Metrics endpoint check (either scrapeable with token or blocked publicly with 401/403)
        if metrics_token:
            try:
                unauth = client.get(f"{base}/metrics")
                if unauth.status_code not in (401, 403):
                    errors.append(f"/metrics allowed unauthenticated request (HTTP {unauth.status_code})")
                auth = client.get(f"{base}/metrics", headers={"Authorization": f"Bearer {metrics_token}"})
                if auth.status_code != 200 or "sentinel_http_requests_total" not in auth.text:
                    errors.append(f"Authenticated /metrics scrape failed (HTTP {auth.status_code})")
                else:
                    notes.append("metrics endpoint protected and scrapeable with token")
            except Exception as exc:
                errors.append(f"/metrics check error: {exc}")

        # 5. Web dashboard check
        if web_url:
            try:
                wr = client.get(web_url.rstrip("/") + "/")
                if wr.status_code != 200:
                    errors.append(f"Web dashboard returned HTTP {wr.status_code}")
                else:
                    notes.append("web dashboard ok (HTTP 200)")
            except Exception as exc:
                errors.append(f"Web dashboard unreachable: {exc}")

        # 6. Optional end-to-end SDK ingestion smoke test (creates a smoke-test user/org/project)
        if smoke_test:
            suffix = uuid.uuid4().hex[:10]
            email = f"smoke-{suffix}@verify.sentinel.invalid"
            password = f"SmokeTest!{suffix}"
            try:
                reg = client.post(
                    f"{base}/api/v1/auth/register",
                    json={
                        "email": email,
                        "password": password,
                        "full_name": "Deployment Smoke Test",
                        "org_name": f"Smoke-{suffix}",
                    },
                )
                if reg.status_code != 201:
                    errors.append(f"Smoke test register failed: HTTP {reg.status_code}")
                else:
                    tok = reg.json()["access_token"]
                    hdrs = {"Authorization": f"Bearer {tok}"}
                    proj = client.post(f"{base}/api/v1/projects", headers=hdrs, json={"name": f"Smoke-{suffix}"})
                    if proj.status_code != 201:
                        errors.append(f"Smoke test project create failed: HTTP {proj.status_code}")
                    else:
                        pid = proj.json()["id"]
                        onboard = client.get(f"{base}/api/v1/projects/{pid}/onboarding", headers=hdrs)
                        if onboard.status_code != 200 or onboard.json().get("snippets", {}).get("integration_mode") != "sdk_only":
                            errors.append("Smoke test onboarding is not reporting sdk_only mode")
                        key = client.post(f"{base}/api/v1/projects/{pid}/api-keys", headers=hdrs, json={"name": "smoke"})
                        raw_key = key.json()["api_key"]
                        ing = client.post(
                            f"{base}/api/v1/ingest/events",
                            headers={"X-Sentinel-API-Key": raw_key},
                            json={
                                "events": [
                                    {
                                        "source": "sdk_python",
                                        "feature": "deploy-smoke",
                                        "provider": "openai",
                                        "model": "gpt-4o-mini",
                                        "input_tokens": 100,
                                        "output_tokens": 40,
                                        "latency_ms": 210,
                                        "status": "ok",
                                    }
                                ]
                            },
                        )
                        if ing.status_code != 202 or ing.json().get("accepted") != 1:
                            errors.append(f"Smoke test SDK ingestion failed: HTTP {ing.status_code} {ing.text}")
                        else:
                            traces = client.get(f"{base}/api/v1/projects/{pid}/traces", headers=hdrs)
                            if traces.status_code != 200 or not traces.json().get("events"):
                                errors.append("Smoke test ingested event was not readable from traces endpoint")
                            else:
                                notes.append("SDK ingestion smoke test passed end-to-end")
            except Exception as exc:
                errors.append(f"Smoke test error: {exc}")

    return len(errors) == 0, errors, notes


def main() -> int:
    parser = argparse.ArgumentParser(description="Deep production verification gate for Project Sentinel")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--web-url", default="")
    parser.add_argument("--require-production", action="store_true")
    parser.add_argument("--check-worker", action="store_true")
    parser.add_argument("--metrics-token", default="")
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args()

    ok, errors, notes = verify_target(
        api_url=args.api_url,
        web_url=args.web_url,
        require_production=args.require_production,
        check_worker=args.check_worker,
        metrics_token=args.metrics_token,
        smoke_test=args.smoke_test,
        timeout_seconds=args.timeout,
    )
    for note in notes:
        print(f"[PASS] {note}")
    for err in errors:
        print(f"[FAIL] {err}", file=sys.stderr)

    if ok:
        if args.require_production:
            print("[OK] Deep production verification checks passed.")
        else:
            print("[OK] Local verification checks passed (NOT a production-readiness attestation without --require-production).")
        return 0
    print("[ABORT] Verification FAILED — do NOT declare this deployment production ready.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
