# Project Sentinel

**AI Reliability, Cost Intelligence & Model Optimization Platform**

> Connect your AI application to Sentinel. Understand its health, discover what is making it expensive or unreliable, and find a model or provider that performs better for your actual workload.

## What Sentinel Provides

1. **AI & Application Reliability Monitoring (Engine A)** — Deterministic threshold detection for error rates, p50/p95 latency, timeouts, provider errors, retries, dependency health, and deployment correlations.
2. **Cost Intelligence (Engine B)** — Accurate token accounting with versioned pricing snapshots, separating *Estimated API Cost*, *Provider-Reported Billed Usage*, and *Invoice-Reconciled Cost*, plus cost anomaly explanations.
3. **Model Intelligence & Recommendations (Engine C)** — Workload profiling, representative evaluation datasets, 4-dimension scoring (Quality, Cost, Latency, Reliability), `Cost per successful task`, and 3-tier recommendations (*Lowest cost*, *Best balance*, *Best quality*) with staging comparison & rollout approval.
4. **Incident Investigation (LangGraph + RAG + LangSmith)** — Stateful multi-step investigation with parallel evidence collection, pgvector runbook RAG, bounded evidence-sufficiency loop, prompt-injection isolation, deterministic policy checks, human-in-the-loop interrupts, permitted action execution, and post-action outcome verification.
5. **Project Onboarding & Integrations** — Read-only GitHub repository analyzer, Python SDK (`sentinel-sdk-python`), TypeScript SDK (`@sentinel/sdk`), OpenTelemetry/OTLP (`/v1/traces`, `/v1/metrics`), optional LiteLLM gateway & cost map sync, Vercel, Sentry, and Langfuse adapters.
6. **Next.js Dashboard & PySide6 Desktop Cat Companion** — Full web dashboard plus an optional floating animated cat client connected via WebSocket/HTTPS.

## Quick Start (Local Development)

```bash
cp .env.example .env
uv venv --python 3.14 .venv
uv pip install -e ".[dev]"
make dev-api     # http://localhost:8000 (API docs at /docs)
make dev-worker  # background reliability, cost, eval & investigation worker
make dev-web     # http://localhost:3000
make demo        # emit realistic AI support-app telemetry & anomalies
make test        # run full pytest suite
```

## Production Stack (Docker Compose)

```bash
docker compose -f infra/docker/docker-compose.yml up --build
```

Includes **PostgreSQL + pgvector**, **ClickHouse**, **Redis**, **OpenTelemetry Collector**, **FastAPI API**, **Python Worker**, **Next.js Web**, and optional **LiteLLM Proxy** (`--profile gateway`).

## Documentation

- [docs/product_spec.md](docs/product_spec.md)
- [docs/architecture.md](docs/architecture.md)
- [docs/data_model.md](docs/data_model.md)
- [docs/security.md](docs/security.md)
- [docs/checklist.md](docs/checklist.md)

The original planning notes in `Obsidian Vault/` are kept untouched as the source of truth.
