# Sentinel Data Model

See executable schemas in:
- `packages/core/models.py` (SQLAlchemy ORM — PostgreSQL + pgvector compatible, SQLite local dev compatible)
- `migrations/postgres/` (Alembic migration configuration and initial revision)
- `migrations/clickhouse/001_init.sql` (ClickHouse MergeTree + AggregatingMergeTree DDL)

## Canonical Telemetry Event Fields
`event_id`, `org_id`, `project_id`, `environment`, `service_name`, `deployment_id`, `trace_id`, `span_id`, `parent_span_id`, `timestamp`, `source`, `feature`, `operation`, `provider`, `model`, `input_tokens`, `output_tokens`, `cached_tokens`, `retry_count`, `latency_ms`, `status`, `error_type`, `error_message_redacted`, `http_status`, `estimated_cost_usd`, `price_snapshot_id`, `cost_type`, `user_hash`, `attributes`.

## Cost Types
- `estimated`: Observed usage multiplied by versioned `model_price_snapshots` active at request timestamp.
- `provider_billed`: Usage/amounts reported by the AI provider API or billing export.
- `invoice_reconciled`: Final amounts reconciled against a billing statement/invoice.

## Model Recommendation Metric
`Cost per successful task = Total model and retry cost / Number of tasks passing the quality threshold`
