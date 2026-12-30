# Project Sentinel

**AI Reliability, Cost Intelligence & Model Optimization Platform**

> Connect your AI application to Sentinel. Understand its health, discover what is making it expensive or unreliable, and find a model or provider that performs better for your actual workload.

Sentinel is a production intelligence platform built as a **modular monolith** (single FastAPI API + separate Python background worker + Next.js 15 web dashboard + optional PySide6 desktop cat companion + Python/TypeScript SDKs). It runs zero-config locally on SQLite and scales in production to **PostgreSQL + pgvector**, **ClickHouse**, **Redis**, and **OpenTelemetry Collector**.

---

## Table of Contents

- [The Five Questions Sentinel Answers](#the-five-questions-sentinel-answers)
- [System Architecture](#system-architecture)
- [Everything Covered in This Project](#everything-covered-in-this-project)
  - [1. Reliability Monitoring (Engine A)](#1-reliability-monitoring-engine-a)
  - [2. Cost Intelligence (Engine B)](#2-cost-intelligence-engine-b)
  - [3. Model Intelligence & Recommendations (Engine C)](#3-model-intelligence--recommendations-engine-c)
  - [4. Incident Investigation (LangGraph + RAG)](#4-incident-investigation-langgraph--rag)
  - [5. Security, Policy Engine, Approvals & Verification](#5-security-policy-engine-approvals--verification)
  - [6. Telemetry Ingestion, Redaction & Normalization](#6-telemetry-ingestion-redaction--normalization)
  - [7. Onboarding, Integrations & Official SDKs](#7-onboarding-integrations--official-sdks)
  - [8. Next.js Web Dashboard](#8-nextjs-web-dashboard)
  - [9. PySide6 Desktop Cat Companion](#9-pyside6-desktop-cat-companion)
  - [10. Sentinel Universe Design System](#10-sentinel-universe-design-system)
- [Storage Split & Runtime Modes](#storage-split--runtime-modes)
- [Data Model Summary](#data-model-summary)
- [API & WebSocket Reference](#api--websocket-reference)
- [Repository Structure](#repository-structure)
- [Quick Start (Local Development)](#quick-start-local-development)
- [Production Stack (Docker Compose)](#production-stack-docker-compose)
- [Testing, Linting & CI](#testing-linting--ci)
- [Configuration Overview](#configuration-overview)
- [Documentation & Source of Truth](#documentation--source-of-truth)

---

## The Five Questions Sentinel Answers

1. **Is the application healthy?**
2. **What is going wrong?**
3. **Why might it be happening?**
4. **What should the developer do?**
5. **Did the approved fix actually resolve the problem?**

---

## System Architecture

```mermaid
flowchart LR
    subgraph Clients["Connected Apps & Users"]
        SDK["Python / TS SDKs"]
        OTel["OpenTelemetry / OTLP"]
        Webhooks["GitHub / Vercel / Sentry"]
        Web["Next.js 15 Dashboard"]
        Cat["PySide6 Desktop Companion"]
    end

    subgraph Backend["Sentinel Backend"]
        API["apps/api (FastAPI :8000)"]
        Worker["apps/worker (15s poll loop)"]
        Services["services/ (Ingestion, Engines A/B/C, Investigator, Policy, Onboarding)"]
        Integrations["integrations/ (GitHub, Vercel, Sentry, Langfuse, LiteLLM)"]
    end

    subgraph Storage["Data Layer (Prod / Local Fallback)"]
        PG["PostgreSQL + pgvector / SQLite"]
        CH["ClickHouse / Local Analytics SQLite"]
        Redis["Redis / Local Runtime Bus"]
    end

    SDK --> API
    OTel --> API
    Webhooks --> API
    Web <-->|REST + WebSocket| API
    Cat <-->|HTTPS + WebSocket| API

    API --> Services
    Worker --> Services
    Integrations --> Services
    Services --> PG
    Services --> CH
    Services --> Redis
```

**Ten Logical Components**

| # | Component | Primary Location |
|---|---|---|
| 1 | Project Onboarding | `services/onboarding/`, `integrations/github/` |
| 2 | Integration Layer & SDKs | `sdks/python/`, `sdks/typescript/`, `integrations/{github,vercel,sentry,langfuse,litellm}/` |
| 3 | Telemetry Ingestion & Normalization | `services/ingestion/`, `services/normalization/` |
| 4 | Data & Analytics Layer | `packages/core/{db,analytics,queue,models}.py`, `migrations/` |
| 5 | Reliability Engine (Engine A) | `services/reliability/engine.py` |
| 6 | Cost Intelligence (Engine B) | `services/cost_intelligence/{catalog,engine}.py` |
| 7 | Model Intelligence (Engine C) | `services/model_advisor/engine.py` |
| 8 | Investigation Engine | `services/investigator/{graph,rag,llm}.py` |
| 9 | Security, Approvals & Verification | `services/approvals/policy.py`, `packages/core/security.py` |
| 10 | User Experience | `apps/web/`, `services/notifications/hub.py`, `desktop/companion/`, `design/` |

---

## Everything Covered in This Project

### 1. Reliability Monitoring (Engine A)
- Default alert rules seeded per project (`ensure_default_alert_rules`).
- Deterministic rule evaluation (`evaluate_alert_rules`) running both on demand via API and continuously in `apps/worker/main.py`.
- Tracks error rates, p50/p95 latency, timeouts, provider errors, retries, dependency health, and deployment correlations.
- Computes project health status (`compute_health_status`) and manages the full incident lifecycle.

### 2. Cost Intelligence (Engine B)
- Separates spend into three explicit cost types:
  - **`estimated`** — Observed token usage multiplied by the versioned `model_price_snapshots` active at the request timestamp.
  - **`provider_billed`** — Usage/amounts reported directly by the provider API or billing export.
  - **`invoice_reconciled`** — Final amounts reconciled against a billing statement/invoice.
- Spend breakdowns (`get_cost_summary`) and automated anomaly detection (`detect_cost_anomalies`) comparing baseline vs. current windows.
- **Built-in seeded model catalog** (8 baseline models across 5 providers, with versioned USD-per-1M-token pricing snapshots):
  - **OpenAI:** `gpt-4o`, `gpt-4o-mini`
  - **Anthropic:** `claude-3-5-sonnet-20241022`, `claude-3-5-haiku-20241022`
  - **Google:** `gemini-2.0-flash`, `gemini-2.5-pro`
  - **Groq:** `llama-3.3-70b-versatile`
  - **Mistral:** `mistral-small-latest`
- Live pricing sync from LiteLLM's public `model_prices_and_context_window.json` (`sync_litellm_cost_map`, up to 150 models).

### 3. Model Intelligence & Recommendations (Engine C)
- Workload profiling (`workload_profiles`), evaluation datasets & test cases (`eval_datasets`, `eval_cases`), and evaluation runs/results (`eval_runs`, `eval_results`).
- Evaluates candidate models on 4 dimensions: **Quality**, **Cost**, **Latency**, and **Reliability**.
- Core efficiency metric:
  ```text
  Cost per successful task = Total model and retry cost / Number of tasks passing the quality threshold
  ```
- Produces **3-tier recommendations**: *Lowest cost*, *Best balance*, and *Best quality*.
- Supports controlled staging comparison against baseline (`compare_staging_against_baseline`) and explicit accept/reject decisions. **Never auto-switches production models.**

### 4. Incident Investigation (LangGraph + RAG)
Stateful 14-node investigation graph (`services/investigator/graph.py`) with parallel evidence collection, project-scoped runbook RAG (`services/investigator/rag.py`), and a bounded evidence-sufficiency loop:

```mermaid
flowchart TD
    START([START]) --> validate
    validate --> load_state
    load_state --> collect_logs
    load_state --> collect_metrics
    load_state --> collect_traces
    load_state --> check_deployments
    load_state --> check_model_usage
    collect_logs --> correlate
    collect_metrics --> correlate
    collect_traces --> correlate
    check_deployments --> correlate
    check_model_usage --> correlate
    correlate --> rag["rag (runbook retrieval)"]
    rag --> hypotheses
    hypotheses -->|needs more evidence| request_more_evidence
    request_more_evidence --> correlate
    hypotheses -->|sufficient / bounded| create_report
    create_report --> recommend
    recommend --> policy_check
    policy_check --> END([END])
```

- **RAG pipeline:** Chunks runbook documents (`chunk_size=600`, `overlap=100`), computes embeddings (provider API or deterministic local hashing/token-overlap embedder when `SENTINEL_EMBEDDING_PROVIDER=none`), and filters retrieval strictly by `project_id`.
- **LLM flexibility & offline mode:** Supports `none | openai | anthropic | gemini | litellm | openai_compatible`. When set to `none` (or no API key is present), Sentinel uses a deterministic local synthesizer so investigations remain runnable and testable offline.
- **Prompt-injection defense:** Detects suspicious instructions (`detect_prompt_injection`) and wraps logs, traces, repo snippets, and runbooks in delimited untrusted evidence blocks (`wrap_untrusted_evidence`).
- **Self-observability:** Optional LangSmith tracing (`LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`) strictly for Sentinel's own AI workflows.

### 5. Security, Policy Engine, Approvals & Verification
Enforced controls across the backend:
- **Auth & RBAC:** Argon2 password hashing (`argon2-cffi`), JWT access/refresh tokens (`pyjwt`) with rotation/logout, and 4 hierarchical roles: `viewer` < `developer` < `admin` < `owner`.
- **Strict Tenant Isolation:** Every API route, DB query, and RAG lookup is scoped to verified `org_id` and `project_id` membership.
- **API Keys & Secrets:** Project ingestion keys are SHA-256 hashed with lookup prefix and stored with a Fernet-encrypted envelope for rotation and revocation.
- **HMAC Webhook Verification:** Verifies GitHub (`X-Hub-Signature-256`) and Vercel (`X-Vercel-Signature`) webhook signatures when secrets are configured.
- **LLM Context Isolation:** Customer secrets and integration tokens are never passed to the investigator LLM.
- **Deterministic Action Policy (`services/approvals/policy.py`):** The LLM can only *propose* actions; deterministic code enforces authorization, risk level, and required role.
  - **Allowlisted actions:**
    | Action | Risk | Approval Required | Min Role | Purpose |
    |---|---|---|---|---|
    | `read_only_report` | low | No | `viewer` | Structured report + manual checklist |
    | `update_alert_threshold` | low | Yes | `developer` | Modify an alert rule threshold |
    | `trigger_staging_eval` | low | Yes | `developer` | Run model eval dataset on candidates |
    | `dispatch_webhook` | low | Yes | `developer` | Send signed outbound incident webhook |
    | `record_staging_model_config` | medium | Yes | `developer` | Stage a recommended model config (never auto-switches prod) |
    | `create_github_pr` | medium | Yes | `developer` | Open instrumentation/model-config PR (requires optional write permission) |
  - **Explicitly denied action keywords:** `delete_database`, `drop_table`, `expose_secret`, `read_env`, `auto_deploy_prod`, `rotate_prod_without_approval`, `exec_shell`, `ssh_`.
- **Post-Action Verification & Audit Trail:** Approved actions execute via `execute_permitted_action`, verify measurable outcomes via `verify_outcome`, and append immutable records to `audit_logs`.

### 6. Telemetry Ingestion, Redaction & Normalization
- Accepts Sentinel event batches (`max 500/batch`), logs, metrics, LiteLLM callbacks, and OpenTelemetry OTLP traces/metrics (`/v1/traces`, `/v1/metrics`).
- Dual-layer redaction runs **client-side (SDKs)** and **server-side (`services/ingestion/redaction.py`)** before storage.
- **Privacy by default:** Raw prompts and completions are stripped/dropped unless a project explicitly opts in.
- Canonical event normalization (`services/normalization/normalizer.py`) unifies SDK events, OTLP GenAI spans/metrics, and LiteLLM payloads into a single schema.
- Configurable rate limits (`600/min` ingest, `240/min` API by default) and per-project retention pruning in the worker loop.

### 7. Onboarding, Integrations & Official SDKs
- **Onboarding Service (`services/onboarding/service.py`):** Generates project-specific integration snippets.
- **GitHub (`integrations/github/analyzer.py`):** Read-only repository inspection by default (detects frameworks like Streamlit/FastAPI/Next.js, AI libraries, models, and observability setup); strictly ignores `.env` and forbidden secret files; parses deployment webhooks.
- **Vercel (`integrations/vercel/client.py`):** Lists deployments via API and parses deployment webhooks.
- **Sentry (`integrations/sentry/adapter.py`):** Converts Sentry webhooks into normalized Sentinel log records.
- **Langfuse (`integrations/langfuse/adapter.py`):** Fetches traces from Langfuse hosts.
- **LiteLLM (`integrations/litellm/adapter.py`):** Normalizes LiteLLM proxy callbacks and supports optional gateway profile in Docker Compose.
- **Python SDK (`sdks/python/`, package `sentinel-sdk-python`):** Lightweight `httpx` client (`requires-python >= 3.10`) with client-side redaction that never swallows application errors.
- **TypeScript SDK (`sdks/typescript/`, package `@sentinel/sdk`):** Zero-runtime-dependency TypeScript/Node.js SDK with build & test scripts.

### 8. Next.js Web Dashboard
Built with **Next.js 15.1.3**, **React 19**, **Tailwind CSS 3.4**, **Recharts**, **Framer Motion (`motion`)**, **Lucide Icons**, and **Three.js** (`UniverseScene.tsx` with clickable Lighthouse, Terminal, Spire, and Model Observatory + Canvas2D fallback).

**Routes (`apps/web/src/app/`):**
- `/` — Landing / project showcase & selection
- `/projects/[id]` — Project overview & live health status
- `/projects/[id]/incidents` — Incidents, LangGraph investigation traces, runbooks & approvals
- `/projects/[id]/costs` — Cost intelligence, breakdowns, anomalies & billed records
- `/projects/[id]/advisor` — Model catalog, workload evals, 3-tier recommendations & staging compare
- `/projects/[id]/deployments` — Deployments & incident correlations
- `/projects/[id]/settings` — API keys, onboarding snippets, integrations & desktop companion pairing

**Notable UI Components (`apps/web/src/components/`):** `AppShell`, `LandingShowcase`, `UniverseScene`, `PixelWorld`, `PixelCompanion`, `AstronautCat`, `SentinelGuardian`, `PixelIcons`, `PixelUI`, `ui/SentinelUI`, `ClickSpark`, `MotionProvider`.

### 9. PySide6 Desktop Cat Companion
An optional floating, animated desktop client (`desktop/companion/`) connected over HTTPS and WebSocket:
- **7 `CatState` values:** `idle`, `working`, `healthy`, `warning`, `critical`, `success`, `offline` (each with label & accent color).
- Headless `CatStateMachine` (`state_machine.py`) handles transitions, pause mode, and event category filtering (`incident`, `cost`, `approval`, `verification`).
- Modules: `main.py` (tray & event bridge), `client.py` (API/WS client), `companion_window.py` (`SentinelCompanionWindow`), `world_widget.py` (`SentinelWorldWidget`), `cat_widget.py` (`FloatingCatWidget`), `universe.py`.
- Supports device pairing, per-device preferences, live status updates, and decorative previews that never overwrite real Sentinel health state.

### 10. Sentinel Universe Design System
Defined in `docs/sentinel_universe_design_system.md` and `design/sentinel_universe.json`, deterministically rendered via `design/generate_assets.py` into shared transparent portraits and sprite sheets in both `apps/web/public/sprites/` and `desktop/companion/assets/sprites/`.
- **Palette:** Midnight navy (`#10182B`), deep indigo (`#171B38`), electric cyan (`#69D7D2`), neon turquoise (`#54E6D0`), electric blue (`#779CFF`), sunset orange (`#FF9C61`), golden yellow (`#FFC66B`), coral pink (`#E77B99`), violet (`#A779EF`), soft mint (`#85E3C3`).
- **Typography:** `Inter` (UI/headings/body), `JetBrains Mono` with `tabular-nums` (KPIs/IDs/code), `Press Start 2P` & `Silkscreen` (decorative wordmark/eyebrow accents only).
- **5 Astronaut Cat Characters:**
  | ID | Name | Title | Area |
  |---|---|---|---|
  | `sentinel` | Sentinel | The Guardian | Overall protection & Overview |
  | `nova` | Nova | The Explorer | Investigations & Incidents |
  | `pixel` | Pixel | The Engineer | Telemetry & Costs |
  | `luna` | Luna | The Observer | Deployments & Traces |
  | `byte` | Byte | The Researcher | Model Advisor & Evals |
- **Sprite sheets:** 13 `128×128` nearest-neighbor frames (scaled from `32×32`): `idle`, `blink`, `walking`, `happy`, `thinking`, `sleeping`, `running`, `excited`, `sad`, `alert`, `working`, `investigating`, `celebrating`.

---

## Storage Split & Runtime Modes

Controlled by `SENTINEL_STORAGE_MODE`:
- **`local`** (default in `.env.example`) — Zero external services required; stores operational data in `sentinel_local.db` (SQLite with WAL) and telemetry in `sentinel_analytics.db` with an in-process queue/bus.
- **`auto`** — Uses configured Postgres/ClickHouse/Redis DSNs and falls back to local stores when absent.
- **`production`** — Strictly requires **PostgreSQL + pgvector**, **ClickHouse**, and **Redis**.

| Layer | Production | Local Dev Fallback | Purpose |
|---|---|---|---|
| Operational DB | PostgreSQL 16 + `pgvector` | `sentinel_local.db` (SQLite) | Relational state, audit logs, approvals, runbook vectors, model catalog |
| Analytical DB | ClickHouse 24.8 | `sentinel_analytics.db` (SQLite) | High-volume telemetry events, OTel spans, metrics, logs, minute rollups |
| Runtime Bus | Redis 7.4 | In-process queue/bus | Cache, rate limiting, job queues, WebSocket Pub/Sub |

---

## Data Model Summary

### Operational Tables (`packages/core/models.py` — 31 tables, Alembic in `migrations/postgres/`)
- **Identity & Tenancy:** `users`, `organizations`, `memberships`, `refresh_tokens`, `projects`, `environments`, `api_keys`
- **Onboarding & Deployments:** `integration_connections`, `repo_analyses`, `deployments`
- **Reliability & Incidents:** `alert_rules`, `incidents`, `investigation_runs`, `approval_requests`, `verification_records`
- **RAG Knowledge Base:** `runbook_documents`, `runbook_chunks`
- **Cost & Model Catalog:** `model_catalog_entries`, `model_price_snapshots`, `billed_cost_records`, `cost_anomalies`
- **Model Evaluations & Recommendations:** `workload_profiles`, `eval_datasets`, `eval_cases`, `eval_runs`, `eval_results`, `model_recommendations`
- **Governance, UX & Product Analytics:** `audit_logs`, `notifications`, `desktop_devices`, `product_metric_events`

### Analytical Tables (`migrations/clickhouse/001_init.sql`)
- `telemetry_events` (`MergeTree`, 90-day TTL, partitioned by month)
- `otel_spans` (`MergeTree`, 30-day TTL)
- `app_metrics` (`MergeTree`, 90-day TTL)
- `app_logs` (`MergeTree`, 30-day TTL)
- `telemetry_minute_agg` (`AggregatingMergeTree`) + `mv_telemetry_minute_agg` materialized view for fast p50/p95 latency, error, token, and cost rollups.

---

## API & WebSocket Reference

Interactive OpenAPI docs are served at **`http://localhost:8000/docs`**.

### Health & Self-Observability (`apps/api/main.py`)
| Method | Path | Description |
|---|---|---|
| `GET` | `/healthz` | Liveness probe |
| `GET` | `/readyz` | Readiness check (analytics store & runtime bus) |
| `GET` | `/metrics` | Prometheus metrics (`sentinel_http_requests_total`, duration histogram) |

### Auth & Organizations (`apps/api/routers/auth.py`)
| Method | Path |
|---|---|
| `POST` | `/api/v1/auth/register` |
| `POST` | `/api/v1/auth/login` |
| `POST` | `/api/v1/auth/refresh` |
| `POST` | `/api/v1/auth/logout` |
| `GET` | `/api/v1/auth/me` |
| `GET` / `POST` | `/api/v1/orgs` |
| `POST` | `/api/v1/orgs/{org_id}/members` |

### Projects, Keys, Onboarding & Deployments (`apps/api/routers/projects.py`)
| Method | Path |
|---|---|
| `GET` / `POST` | `/api/v1/projects` |
| `GET` / `PATCH` / `DELETE` | `/api/v1/projects/{project_id}` |
| `GET` / `POST` | `/api/v1/projects/{project_id}/api-keys` |
| `POST` | `/api/v1/projects/{project_id}/api-keys/{key_id}/rotate` |
| `DELETE` | `/api/v1/projects/{project_id}/api-keys/{key_id}` |
| `GET` | `/api/v1/projects/{project_id}/onboarding` |
| `POST` | `/api/v1/projects/{project_id}/github/analyze` |
| `GET` | `/api/v1/projects/{project_id}/integrations` |
| `POST` | `/api/v1/projects/{project_id}/integrations/{provider}` |
| `GET` / `POST` | `/api/v1/projects/{project_id}/deployments` |
| `GET` | `/api/v1/projects/{project_id}/audit-logs` |
| `GET` | `/api/v1/projects/{project_id}/product-metrics` |

### Telemetry & OTLP Ingestion (`apps/api/routers/ingest.py`)
| Method | Path |
|---|---|
| `POST` | `/api/v1/ingest/events` |
| `POST` | `/api/v1/ingest/logs` |
| `POST` | `/api/v1/ingest/metrics` |
| `POST` | `/api/v1/ingest/litellm` |
| `POST` | `/v1/traces` (OTLP/HTTP) |
| `POST` | `/v1/metrics` (OTLP/HTTP) |

### Observability, Incidents, Costs & Model Advisor (`apps/api/routers/observability.py`)
| Method | Path |
|---|---|
| `GET` | `/api/v1/projects/{project_id}/overview` |
| `GET` | `/api/v1/projects/{project_id}/traces` |
| `GET` | `/api/v1/projects/{project_id}/logs` |
| `GET` | `/api/v1/projects/{project_id}/metrics` |
| `GET` / `POST` | `/api/v1/projects/{project_id}/alert-rules` |
| `DELETE` | `/api/v1/projects/{project_id}/alert-rules/{rule_id}` |
| `POST` | `/api/v1/projects/{project_id}/alert-rules/evaluate` |
| `GET` / `POST` | `/api/v1/projects/{project_id}/incidents` |
| `GET` | `/api/v1/projects/{project_id}/incidents/{incident_id}` |
| `POST` | `/api/v1/projects/{project_id}/incidents/{incident_id}/investigate` |
| `GET` / `POST` | `/api/v1/projects/{project_id}/runbooks` |
| `DELETE` | `/api/v1/projects/{project_id}/runbooks/{doc_id}` |
| `GET` | `/api/v1/projects/{project_id}/approvals` |
| `POST` | `/api/v1/projects/{project_id}/approvals/{approval_id}/decide` |
| `GET` | `/api/v1/projects/{project_id}/verifications` |
| `GET` | `/api/v1/projects/{project_id}/costs/summary` |
| `POST` | `/api/v1/projects/{project_id}/costs/detect-anomalies` |
| `GET` / `POST` | `/api/v1/projects/{project_id}/costs/billed-records` |
| `GET` | `/api/v1/models/catalog` |
| `POST` | `/api/v1/admin/models/sync-litellm` |
| `GET` / `POST` | `/api/v1/projects/{project_id}/workloads` |
| `GET` / `POST` | `/api/v1/projects/{project_id}/eval-datasets` |
| `POST` | `/api/v1/projects/{project_id}/eval-datasets/{dataset_id}/cases` |
| `GET` / `POST` | `/api/v1/projects/{project_id}/eval-runs` |
| `GET` | `/api/v1/projects/{project_id}/recommendations` |
| `POST` | `/api/v1/projects/{project_id}/recommendations/{rec_id}/decision` |
| `POST` | `/api/v1/projects/{project_id}/recommendations/{rec_id}/compare-staging` |

### Webhooks, Notifications & Desktop Companion (`apps/api/routers/webhooks_desktop.py`)
| Method | Path |
|---|---|
| `POST` | `/api/v1/webhooks/github` |
| `POST` | `/api/v1/webhooks/vercel` |
| `POST` | `/api/v1/webhooks/sentry` |
| `GET` | `/api/v1/notifications` |
| `POST` | `/api/v1/desktop/pair` |
| `GET` | `/api/v1/desktop/devices` |
| `PATCH` / `DELETE` | `/api/v1/desktop/devices/{device_id}` |
| `GET` | `/api/v1/desktop/state` |
| `WS` | `/ws/notifications` |

---

## Repository Structure

```text
Project_Sentinel/
├── apps/
│   ├── api/                 # FastAPI app, deps, and 5 routers (auth, projects, ingest, observability, webhooks_desktop)
│   ├── web/                 # Next.js 15 dashboard, universe UI, API client, sprites
│   └── worker/              # Background loop (alert eval, cost anomalies, retention pruning, queue drain)
├── packages/core/           # Shared config, DB, analytics store, queue/bus, ORM models, security, logging
├── services/
│   ├── approvals/           # Deterministic policy allowlist/denylist, audit, execution, verification
│   ├── cost_intelligence/   # Model catalog, versioned pricing snapshots, LiteLLM sync, anomalies
│   ├── ingestion/           # Ingestion pipelines + PII/secret redaction
│   ├── investigator/        # 14-node LangGraph workflow, RAG retriever, LLM & injection guards
│   ├── model_advisor/       # Workload evals, Cost per successful task, 3-tier recs, staging compare
│   ├── normalization/       # Canonical event & OTLP traces/metrics normalizers
│   ├── notifications/       # WebSocket hub, cat-state mapping, signed outbound webhooks
│   ├── onboarding/          # SDK & integration onboarding snippet builder
│   └── reliability/         # Default alert rules, health calculation, incident creation
├── integrations/            # Adapters for GitHub, Langfuse, LiteLLM, Sentry, Vercel
├── sdks/
│   ├── python/              # sentinel-sdk-python
│   └── typescript/          # @sentinel/sdk
├── desktop/companion/       # PySide6 floating astronaut cat companion & state machine
├── design/                  # sentinel_universe.json, generate_assets.py, portraits & 13-frame sprite sheets
├── migrations/
│   ├── clickhouse/          # 001_init.sql (MergeTree + AggregatingMergeTree DDL)
│   └── postgres/            # Alembic config, env.py, 0001_initial.py
├── infra/
│   ├── docker/              # docker-compose.yml + Dockerfiles (api, web, worker)
│   └── opentelemetry/       # otel-collector-config.yaml (gRPC/HTTP, redacts auth/prompt/completion)
├── examples/demo_app/       # Customer-support AI demo simulator (app.py, streamlit_app.py)
├── tests/                   # conftest.py, unit/test_core_engines.py, integration/test_end_to_end.py
├── docs/                    # Product spec, architecture, data model, security, checklist, design system
├── Obsidian Vault/          # Original planning notes & images (kept untouched as source of truth)
├── .github/workflows/ci.yml # GitHub Actions CI (backend lint+test, frontend lint+build)
├── .env.example             # Full environment configuration template
├── Makefile                 # Shortcut commands for local dev, test, lint, demo, desktop
└── pyproject.toml           # Python monorepo manifest & optional extras
```

---

## Quick Start (Local Development)

```bash
cp .env.example .env
uv venv --python 3.14 .venv
uv pip install -e ".[dev]"

# Run in separate terminals:
make dev-api     # FastAPI API on http://localhost:8000 (Swagger docs at /docs)
make dev-worker  # Background alert, cost anomaly & retention worker (15s poll)
make dev-web     # Next.js dashboard on http://localhost:3000

# Optional:
make demo        # Emit realistic customer-support AI telemetry & anomalies
make desktop     # Launch PySide6 desktop cat companion (requires: pip install -e ".[desktop]")
```

Optional Python dependency groups in `pyproject.toml`:
`postgres` (`psycopg`, `pgvector`) · `clickhouse` (`clickhouse-connect`) · `redis` (`redis`) · `ai` (`langchain-core`, `langgraph`, `langsmith`) · `otel` (`opentelemetry-*`) · `desktop` (`PySide6`) · `dev` (`pytest`, `pytest-asyncio`, `ruff`).

---

## Production Stack (Docker Compose)

```bash
docker compose -f infra/docker/docker-compose.yml up --build
```

Services started:
- **`postgres`** (`pgvector/pgvector:pg16`) — Port `5432`
- **`clickhouse`** (`clickhouse/clickhouse-server:24.8`) — Ports `8123`, `9000` (auto-loads `001_init.sql`)
- **`redis`** (`redis:7.4-alpine`, AOF enabled) — Port `6379`
- **`otel-collector`** (`otel-collector-contrib:0.114.0`) — Ports `4317` (gRPC), `4318` (HTTP); strips `authorization`, `gen_ai.prompt`, and `gen_ai.completion` before forwarding to `api`
- **`api`** — Port `8000`
- **`worker`** — Background worker connected to Postgres, ClickHouse & Redis
- **`web`** — Next.js dashboard on Port `3000`
- **`litellm`** *(optional, `--profile gateway`)* — LiteLLM Proxy on Port `4000`

---

## Testing, Linting & CI

```bash
make test   # pytest -v
make lint   # ruff check apps packages services integrations sdks/python desktop tests
```

**Automated test coverage:**
- **Integration (`tests/integration/test_end_to_end.py`):**
  - `test_full_end_to_end_sentinel_journey`
  - `test_strict_tenant_isolation_and_rbac`
- **Unit (`tests/unit/test_core_engines.py`):**
  - `test_redaction_strips_secrets_and_pii`
  - `test_raw_prompts_dropped_by_default`
  - `test_otlp_genai_trace_normalization`
  - `test_cost_per_successful_task_formula`
  - `test_repo_analyzer_ignores_env_and_detects_streamlit`
  - `test_litellm_callback_mapping`
  - `test_policy_engine_blocks_forbidden_and_direct_prod_switch`
  - `test_prompt_injection_detection_and_wrapping`
  - `test_python_sdk_redacts_and_never_swallows_errors`
  - `test_desktop_cat_state_machine_and_filters`

**CI (`.github/workflows/ci.yml`):** Runs on push/PR to `main` — Python 3.12 (`pip install -e ".[dev,ai,otel]"`, `ruff check`, `pytest -v`) and Node 22 (`npm ci`, `npm run lint`, `npm run build` in `apps/web`).

---

## Configuration Overview

See [`.env.example`](.env.example) for the complete template (never commit `.env`). Key groups:
- **Runtime:** `SENTINEL_ENV`, `SENTINEL_API_HOST`, `SENTINEL_API_PORT`, `SENTINEL_CORS_ORIGINS`, `SENTINEL_LOG_LEVEL`
- **Security:** `SENTINEL_JWT_SECRET`, `SENTINEL_ACCESS_TOKEN_EXPIRE_MINUTES`, `SENTINEL_REFRESH_TOKEN_EXPIRE_DAYS`, `SENTINEL_ENCRYPTION_KEY` (Fernet)
- **Storage:** `SENTINEL_STORAGE_MODE` (`local | auto | production`), `SENTINEL_DATABASE_URL`, `SENTINEL_CLICKHOUSE_*`, `SENTINEL_REDIS_URL`
- **Quotas:** `SENTINEL_DEFAULT_RETENTION_DAYS`, `SENTINEL_RATE_LIMIT_INGEST_PER_MIN`, `SENTINEL_RATE_LIMIT_API_PER_MIN`, `SENTINEL_MAX_INGEST_BATCH_SIZE`
- **Sentinel AI & RAG:** `SENTINEL_LLM_PROVIDER`, `SENTINEL_LLM_MODEL`, `SENTINEL_LLM_API_KEY`, `SENTINEL_EMBEDDING_PROVIDER`, `SENTINEL_EMBEDDING_MODEL`, `SENTINEL_EMBEDDING_DIM`
- **LangSmith:** `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`
- **Integrations:** `GITHUB_*`, `VERCEL_*`, `SENTRY_*`, `LANGFUSE_*`, `LITELLM_*`
- **Self-Observability & Web:** `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_SERVICE_NAME`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WS_URL`

---

## Documentation & Source of Truth

- [docs/product_spec.md](docs/product_spec.md) — Product specification, core capabilities, and customer journey
- [docs/architecture.md](docs/architecture.md) — Modular monolith architecture & storage split
- [docs/data_model.md](docs/data_model.md) — Canonical telemetry event fields, cost types & recommendation formula
- [docs/security.md](docs/security.md) — Enforced security & tenant-isolation rules
- [docs/checklist.md](docs/checklist.md) — Phase 0–9 implementation checklist
- [docs/sentinel_universe_design_system.md](docs/sentinel_universe_design_system.md) — Unified palette, typography, astronaut cats & sprite states
- `Obsidian Vault/` — Original product planning notes and diagrams (kept untouched as the source of truth)
