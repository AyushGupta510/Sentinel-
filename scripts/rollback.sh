#!/usr/bin/env bash
set -euo pipefail

# Application rollback script for Project Sentinel.
# Rolls api, worker, and web back to a previously deployed immutable IMAGE_TAG.
# NOTE: Database schema downgrades are NOT executed automatically — review Alembic revisions first.
#
# Usage:
#   ./scripts/rollback.sh [--env-file .env.production] [--tag <previous-tag>]

ENV_FILE=".env.production"
TARGET_TAG=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-file) ENV_FILE="$2"; shift 2 ;;
    --tag) TARGET_TAG="$2"; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "[ERROR] Missing env file: $ENV_FILE" >&2
  exit 1
fi

if [[ -z "$TARGET_TAG" ]]; then
  if [[ ! -f .sentinel-deploy-history ]] || [[ "$(wc -l < .sentinel-deploy-history)" -lt 2 ]]; then
    echo "[ERROR] No previous release found in .sentinel-deploy-history. Pass --tag <image-tag>." >&2
    exit 1
  fi
  TARGET_TAG="$(tail -n 2 .sentinel-deploy-history | head -n 1 | awk '{print $2}')"
fi

export IMAGE_TAG="$TARGET_TAG"
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

COMPOSE_CMD=(
  docker compose
  -f infra/docker/docker-compose.yml
  -f infra/docker/docker-compose.prod.yml
  --env-file "$ENV_FILE"
)

echo "[1/3] Rolling api, worker, and web back to IMAGE_TAG=${TARGET_TAG}..."
echo "[WARN] DB schema migrations are NOT downgraded automatically. Check alembic current before proceeding if this rollback crosses a destructive migration."
"${COMPOSE_CMD[@]}" up -d --no-build --wait api worker web

echo "[2/3] Reloading Caddy..."
"${COMPOSE_CMD[@]}" up -d --no-build caddy

PYTHON_BIN="python3"
if [[ -x .venv/bin/python ]]; then
  PYTHON_BIN=".venv/bin/python"
fi

echo "[3/3] Re-running deep verification against rolled-back release..."
"$PYTHON_BIN" scripts/verify_deployment.py \
  --api-url "$SENTINEL_PUBLIC_API_URL" \
  --web-url "$SENTINEL_PUBLIC_WEB_URL" \
  --metrics-token "${SENTINEL_METRICS_TOKEN:-}" \
  --require-production \
  --check-worker

echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) ${TARGET_TAG}" >> .sentinel-deploy-history
echo "[OK] Rollback to ${TARGET_TAG} completed and verified."
