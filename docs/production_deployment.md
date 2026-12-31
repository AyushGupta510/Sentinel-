# Production Deployment & Operations Runbook

> **Readiness rule:** A successful container start, `docker compose up`, or green PaaS deploy **does NOT prove production readiness**. Do not mark a release production ready until `scripts/verify_deployment.py --require-production --check-worker --smoke-test` exits `0` against the real target environment (PostgreSQL + pgvector, ClickHouse, Redis, TLS, real secrets).

## 1. Environment Variables & Secrets Management

1. Copy `.env.production.example` to `.env.production` (never commit `.env.production`).
2. Generate strong unique secrets:
   ```bash
   python3 scripts/generate_secrets.py
   ```
3. **Production safety validator (`packages/core/config.py`)** fails fast on startup if:
   - `SENTINEL_JWT_SECRET` is default, starts with `change-me`, or is shorter than 32 chars.
   - `SENTINEL_ENCRYPTION_KEY` is missing or contains an invalid Fernet key.
   - `SENTINEL_STORAGE_MODE=local` or `SENTINEL_DATABASE_URL` uses SQLite.
   - `SENTINEL_STORAGE_MODE=production` without `SENTINEL_REDIS_URL` or with default ClickHouse password (unless `SENTINEL_CLICKHOUSE_URL` is supplied).
   - `SENTINEL_CORS_ORIGINS` contains `*` or only `localhost`/`127.0.0.1`.
4. **Docker/Kubernetes secret files:** Any field in `SENTINEL_JWT_SECRET`, `SENTINEL_ENCRYPTION_KEY`, `SENTINEL_DATABASE_URL`, `SENTINEL_CLICKHOUSE_URL`, `SENTINEL_CLICKHOUSE_PASSWORD`, `SENTINEL_REDIS_URL`, `SENTINEL_METRICS_TOKEN`, `SENTINEL_LLM_API_KEY`, or `SENTINEL_EMBEDDING_API_KEY` can be loaded from `<ENV_NAME>_FILE`.
5. **Zero-downtime Fernet key rotation:** Set `SENTINEL_ENCRYPTION_KEY="<new_key>,<old_key>"` (`MultiFernet` encrypts with the newest key and decrypts with either). Once secrets are re-encrypted, drop `<old_key>`.

## 2. Database Migrations

- **PostgreSQL:** `alembic -c migrations/postgres/alembic.ini upgrade head` runs via the dedicated `migrate` container (Compose) or `preDeployCommand` (`render.yaml`) before API/worker traffic shifts. `SENTINEL_AUTO_CREATE_TABLES=false` in production prevents schema races.
- **ClickHouse:** Docker Compose mounts `migrations/clickhouse/001_init.sql` into `/docker-entrypoint-initdb.d/`. For managed ClickHouse Cloud, run:
  ```bash
  python3 scripts/init_clickhouse.py
  ```
- **Readiness coupling:** `/readyz` checks live `SELECT 1` on PostgreSQL and confirms `alembic_version` equals the repo's Alembic head in production.

## 3. Health Checks & Monitoring

- **Liveness:** `GET /healthz` (process up; returns `version` and `env`).
- **Deep Readiness:** `GET /readyz` returns `200` only when:
  - PostgreSQL responds to `SELECT 1`
  - Alembic DB revision equals head
  - ClickHouse passes `SELECT 1`
  - Redis passes `PING`
  - `production_ready_backends` is `true` (no SQLite/in-memory fallback in `env=production`)
  - Also reports background `worker` heartbeat age (`ok` / `stale` / `unknown`).
- **Prometheus Metrics:** `GET /metrics` uses route templates (no raw UUID cardinality blowup), includes `sentinel_ingest_events_total{outcome="accepted|rejected"}`, is blocked publicly by `infra/docker/Caddyfile` (`403`), and supports optional `SENTINEL_METRICS_TOKEN` bearer auth.
- **Optional Prometheus stack:** Start with `--profile monitoring` using `infra/monitoring/prometheus.yml` and `infra/monitoring/alerts.yml`.
- **Structured Logging:** JSON logs via `structlog` with `request_id` correlation and automatic secret/PII scrubbing (`authorization`, `password`, `secret`, `token`, `database_url`, `redis_url`, `clickhouse_url`, `sk-*`, `snt_*`, `cat_*`, `AKIA*`, emails).

## 4. Deployment & Verification Gate

### Option A: Self-hosted Docker Compose + Caddy TLS
```bash
./scripts/deploy.sh --env-file .env.production --tag "$(git rev-parse --short HEAD)" --auto-rollback
```
Note: `infra/docker/Dockerfile.web` bakes `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_WS_URL` at **build time** via Docker `ARG`s.

### Option B: Managed PaaS
- Deploy API, Worker, Postgres, and Redis via `render.yaml` (`preDeployCommand` runs Alembic; `healthCheckPath: /readyz`).
- Provision ClickHouse Cloud and set `SENTINEL_CLICKHOUSE_URL` + run `python3 scripts/init_clickhouse.py`.
- Deploy `apps/web` to Vercel (Root Directory: `apps/web`) with `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_WS_URL`.

### Mandatory Post-Deploy Gate
```bash
python3 scripts/verify_deployment.py \
  --api-url https://api.sentinel.example.com \
  --web-url https://app.sentinel.example.com \
  --metrics-token "$SENTINEL_METRICS_TOKEN" \
  --require-production \
  --check-worker \
  --smoke-test
```

## 5. Rollback Support

- **Application rollback (safe when schema is backwards-compatible):**
  ```bash
  ./scripts/rollback.sh --env-file .env.production --tag <previous-good-tag>
  ```
  `scripts/deploy.sh` appends each verified tag to `.sentinel-deploy-history` and takes a pre-deploy `pg_dump` gzip snapshot under `backups/`.
- **Database rollback (manual only):** Never run blind schema downgrades during an outage. If a migration is destructive, restore from `backups/postgres-pre-*.sql.gz` or run the specific `alembic downgrade <revision>` after reviewing data impact.

## 6. SDK Deployment

- **Python SDK (`sdks/python`):** `sentinel-sdk-python` (`pip install "git+https://github.com/AyushGupta510/Sentinel-.git#subdirectory=sdks/python"` or publish wheel/sdist to PyPI with `python -m build && twine upload dist/*`).
- **TypeScript SDK (`sdks/typescript`):** `@sentinel/sdk` (`npm test` builds + runs Node tests; publish to npm with `npm publish --access public`).

## 7. Known Pre-Live Checklist (Must Verify in Real Environment)

These **cannot** be attested from a local dev machine without live infrastructure:
- [ ] Real PostgreSQL 16 + `pgvector` extension enabled and `alembic upgrade head` verified
- [ ] Real ClickHouse 24.8 / ClickHouse Cloud initialized with `001_init.sql` and TTL active
- [ ] Real Redis 7 with password auth and cross-process WebSocket Pub/Sub verified
- [ ] Real domain DNS + Caddy / TLS certificates + `Strict-Transport-Security` active
- [ ] Backup restore drill performed from `backups/postgres-pre-*.sql.gz`
- [ ] Alertmanager / paging destination connected to `infra/monitoring/alerts.yml`
- [ ] `verify_deployment.py --require-production --check-worker --smoke-test` exited `0`
- [ ] Real SDK packages published (if external teams install from PyPI/npm) and verified end-to-end
- [ ] External webhook secrets (`GITHUB_WEBHOOK_SECRET`, `VERCEL_WEBHOOK_SECRET`, `SENTRY_WEBHOOK_SECRET`) configured and tested if webhooks are enabled
