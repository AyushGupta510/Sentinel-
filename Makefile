.PHONY: help setup dev-api dev-worker dev-web test lint check-all demo

help:
	@echo "Project Sentinel Commands:"
	@echo "  make dev-api     - Start FastAPI backend on :8000"
	@echo "  make dev-worker  - Start background worker"
	@echo "  make dev-web     - Start Next.js dashboard on :3000"
	@echo "  make test        - Run pytest test suite"
	@echo "  make lint        - Run ruff linter"
	@echo "  make demo        - Run sample AI customer-support demo emitting telemetry"

dev-api:
	.venv/bin/uvicorn apps.api.main:app --reload --host 0.0.0.0 --port 8000

dev-worker:
	.venv/bin/python -m apps.worker.main

dev-web:
	cd apps/web && npm run dev

test:
	.venv/bin/pytest -v

lint:
	.venv/bin/ruff check apps packages services integrations sdks/python scripts tests

demo:
	.venv/bin/python examples/demo_app/app.py
