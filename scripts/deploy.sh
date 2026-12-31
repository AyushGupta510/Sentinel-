#!/usr/bin/env bash
set -euo pipefail

# Production deploy script for Project Sentinel (Docker Compose).
# Never declares success unless deep post-deploy verification passes.
#
# Usage:
#   ./scripts/deploy.sh [--env-file .env.production] [--tag <git-sha>] [--auto-rollback] [--skip-backup]

ENV_FILE=".env.production"
IMAGE_TAG=""
AUTO_ROLLBACK=0
SKIP_BACKUP=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-file) ENV_FILE="$2"; shift 2 ;;
    --tag) IMAGE_TAG="$2"; shift 2 ;;
    --auto-rollback) AUTO_ROLLBACK=1; shift ;;
    --skip-backup) SKIP_BACKUP=1; shift ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "[ERROR] Missing env file: $ENV_FILE (copy .env.production.example and populate secrets)." >&2
  exit 1
fi

if [[ -z "$IMAGE_TAG" ]]; then
  IMAGE_TAG="$(git rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)"
fi
export IMAGE_TAG

COMPOSE_CMD=(
  docker compose
  -f infra/docker/docker-compose.yml
  -f infra/docker/docker-compose.prod.yml
  --env-file "$ENV_FILE"
)

PYTHON_BIN="python3"
if [[ -x .venv/bin/python ]]; then
  PYTHON_BIN=".venv/bin/python"
fi

echo "[1/6] Validating production configuration (env=${ENV_FILE}, tag=${IMAGE_TAG})..."
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a
"$PYTHON_BIN" - <<'PY'
from packages.core.config import Settings
s = Settings(_env_file=None)
s.validate_production_config()
print("[OK] Settings.validate_production_config() passed")
PY

if [[ "$SKIP_BACKUP" -eq 0 ]]; then
  echo "[2/6] Taking pre-deploy PostgreSQL backup (if running)..."
  mkdir -p backups
  if "${COMPOSE_CMD[@]}" ps --status running postgres 2>/dev/null | grep -q postgres; then
    BACKUP_FILE="backups/postgres-pre-${IMAGE_TAG}-$(date +%Y%m%d%H%M%S).sql.gz"
    "${COMPOSE_CMD[@]}" exec -T postgres pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" | gzip > "$BACKUP_FILE"
    echo "[OK] Backup saved to $BACKUP_FILE"
  else
    echo "[INFO] Postgres container not yet running; skipping backup."
  fi
else
  echo "[2/6] Skipping backup (--skip-backup)."
fi

PREV_TAG=""
if [[ -f .sentinel-deploy-history ]]; then
  PREV_TAG="$(tail -n 1 .sentinel-deploy-history | awk '{print $2}')"
fi

echo "[3/6] Building release images for tag ${IMAGE_TAG}..."
"${COMPOSE_CMD[@]}" build api worker web

echo "[4/6] Starting databases and running Alembic migrations..."
"${COMPOSE_CMD[@]}" up -d --wait postgres clickhouse redis
"${COMPOSE_CMD[@]}" run --rm migrate

echo "[5/6] Rolling out api, worker, web, and caddy..."
"${COMPOSE_CMD[@]}" up -d --no-build --wait api worker web caddy

echo "[6/6] Running deep production verification gate..."
if "$PYTHON_BIN" scripts/verify_deployment.py \
  --api-url "$SENTINEL_PUBLIC_API_URL" \
  --web-url "$SENTINEL_PUBLIC_WEB_URL" \
  --metrics-token "${SENTINEL_METRICS_TOKEN:-}" \
  --require-production \
  --check-worker; then
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) ${IMAGE_TAG}" >> .sentinel-deploy-history
  echo "[SUCCESS] Release ${IMAGE_TAG} passed all deep production verification checks."
else
  echo "[ERROR] Release ${IMAGE_TAG} FAILED deep verification." >&2
  if [[ "$AUTO_ROLLBACK" -eq 1 && -n "$PREV_TAG" ]]; then
    echo "[ROLLBACK] Triggering automatic rollback to ${PREV_TAG}..." >&2
    exec ./scripts/rollback.sh --env-file "$ENV_FILE" --tag "$PREV_TAG"
  fi
  if [[ -n "$PREV_TAG" ]]; then
    echo "[HINT] Roll back manually with: ./scripts/rollback.sh --env-file ${ENV_FILE} --tag ${PREV_TAG}" >&2
  fi
  exit 1
fi
