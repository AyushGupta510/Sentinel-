# Sentinel Architecture

Sentinel uses a **modular monolith** (single FastAPI application with clear internal modules + separate Python worker process) rather than premature microservices: **Python & TypeScript SDKs → FastAPI API + worker → Next.js web dashboard + live WebSocket in-app notifications** (no desktop app).

## Ten Logical Components
1. **Project Onboarding** (`services/onboarding/`, `integrations/github/`)
2. **Integration Layer** (`sdks/python/`, `sdks/typescript/`, `integrations/{github,vercel,sentry,langfuse}/`)
3. **Telemetry Ingestion** (`services/ingestion/`, `services/normalization/`)
4. **Data & Analytics Layer** (PostgreSQL+pgvector, ClickHouse, Redis; local repository-compatible mode when external servers are absent)
5. **Reliability Engine** (`services/reliability/`) — deterministic rules & incident lifecycle
6. **Cost Intelligence** (`services/cost_intelligence/`) — versioned price snapshots, reconciliation & anomalies
7. **Model Intelligence** (`services/model_advisor/`) — catalog, workload profiling, evals, 4D scoring
8. **Investigation Engine** (`services/investigator/`) — LangGraph-compatible stateful workflow, checkpointer, RAG, LangSmith tracing
9. **Security, Approval & Verification** (`services/approvals/`, `packages/core/security.py`)
10. **User Experience** (`apps/web/`, `services/notifications/`)

## Storage Split
- **PostgreSQL + pgvector**: users, organizations, memberships, projects, environments, encrypted API keys, integrations, repo analyses, deployments, alert rules, incidents, investigations, LangGraph checkpoints, approvals, verifications, runbook vectors, workload profiles, eval datasets/runs, model catalog & price snapshots, billed cost records, audit logs, notifications. (Legacy `desktop_devices` and `desktop_pairing_sessions` tables are retained in Alembic migration history.)
- **ClickHouse**: high-volume `telemetry_events`, `otel_spans`, `app_metrics`, `app_logs`, and `telemetry_minute_agg` rollups.
- **Redis**: API-key cache, sliding-window rate limits, job queues, real-time WebSocket Pub/Sub.
