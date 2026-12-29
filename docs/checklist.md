# Sentinel Implementation Checklist

- [x] Phase 0 — Foundation (directory structure, pyproject.toml, .env.example, Docker Compose, OTel Collector, GitHub Actions CI, docs)
- [x] Phase 1 — Core, DB schemas, migrations (PostgreSQL+pgvector, ClickHouse DDL, Redis adapter + local dev backends)
- [x] Phase 2 — FastAPI backend, Auth/RBAC, encrypted API keys, ingestion, redaction, normalization, OTLP endpoints, audit logs
- [x] Phase 3 — Engines A & B (Reliability & deterministic alerts, Cost intelligence, versioned pricing, reconciliation, anomalies)
- [x] Phase 4 — Engine C (Model catalog, LiteLLM cost map sync, workload profiles, eval runner, Cost per successful task, 3-tier recs, staging compare)
- [x] Phase 5 — LangGraph Investigation Engine (parallel evidence, RAG/pgvector, bounded loop, prompt-injection guards, policy engine, HITL interrupt/resume, verification)
- [x] Phase 6 — Integrations & SDKs (GitHub analyzer, Vercel, Sentry, Langfuse, LiteLLM, Python SDK, TypeScript SDK, demo app)
- [x] Phase 7 — Next.js Web Dashboard (all 7 routes, charts, WebSocket live updates, pairing UI) — `next build` passed
- [x] Phase 8 — PySide6 Desktop Cat Companion (7 states, drag, tray, pairing, WebSocket, filtered notifications) — state machine tested; GUI requires `pip install -e ".[desktop]"` + display server
- [x] Phase 9 — Tests (unit, integration, security/tenant-isolation/prompt-injection), Ruff lint, live server + demo scenario verification, docs updated
