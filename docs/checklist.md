# Sentinel Implementation Checklist

- [x] Phase 0 — Foundation (directory structure, pyproject.toml, .env.example, Docker Compose, GitHub Actions CI, docs)
- [x] Phase 1 — Core, DB schemas, migrations (PostgreSQL+pgvector, ClickHouse DDL, Redis adapter + local dev backends)
- [x] Phase 2 — FastAPI backend, Auth/RBAC, encrypted API keys, SDK-only ingestion, redaction, normalization, audit logs
- [x] Phase 3 — Engines A & B (Reliability & deterministic alerts, Cost intelligence, versioned pricing, reconciliation, anomalies)
- [x] Phase 4 — Engine C (Model catalog, LiteLLM cost map sync, workload profiles, eval runner, Cost per successful task, 3-tier recs, staging compare)
- [x] Phase 5 — LangGraph Investigation Engine (parallel evidence, RAG/pgvector, bounded loop, prompt-injection guards, policy engine, HITL interrupt/resume, verification)
- [x] Phase 6 — Integrations & SDKs (GitHub analyzer, Vercel, Sentry, Langfuse, Python SDK, TypeScript SDK, demo app)
- [x] Phase 7 — Next.js Web Dashboard (all 7 routes, charts, live WebSocket in-app notifications) — `next build` passed
- [x] Phase 8 — Desktop Companion (removed from `main`; archived on branch `origin/feature/tauri-desktop-companion`)
- [x] Phase 9 — Tests (unit, integration, security/tenant-isolation/prompt-injection), Ruff lint, live server + demo scenario verification, docs updated
