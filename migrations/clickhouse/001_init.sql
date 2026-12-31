-- Project Sentinel — ClickHouse Analytical Telemetry Schema
-- High-volume LLM events, OpenTelemetry spans, metrics, logs, and minute rollups.

CREATE TABLE IF NOT EXISTS telemetry_events
(
    event_id               String,
    org_id                 String,
    project_id             String,
    environment            LowCardinality(String),
    service_name           LowCardinality(String),
    deployment_id          String,
    trace_id               String,
    span_id                String,
    parent_span_id         String,
    timestamp              DateTime64(3, 'UTC'),
    source                 LowCardinality(String),
    feature                LowCardinality(String),
    operation              LowCardinality(String),
    provider               LowCardinality(String),
    model                  LowCardinality(String),
    input_tokens           UInt32,
    output_tokens          UInt32,
    cached_tokens          UInt32,
    retry_count            UInt16,
    latency_ms             Float64,
    status                 LowCardinality(String),
    error_type             LowCardinality(String),
    error_message_redacted String,
    http_status            UInt16,
    estimated_cost_usd     Float64,
    price_snapshot_id      String,
    cost_type              LowCardinality(String),
    user_hash              String,
    attributes             Map(String, String)
)
ENGINE = ReplacingMergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (org_id, project_id, environment, timestamp, trace_id, event_id)
TTL toDateTime(timestamp) + INTERVAL 90 DAY;

CREATE TABLE IF NOT EXISTS otel_spans
(
    span_id        String,
    org_id         String,
    project_id     String,
    trace_id       String,
    parent_span_id String,
    service_name   LowCardinality(String),
    name           String,
    kind           LowCardinality(String),
    start_time     DateTime64(3, 'UTC'),
    end_time       DateTime64(3, 'UTC'),
    duration_ms    Float64,
    status         LowCardinality(String),
    attributes     Map(String, String)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(start_time)
ORDER BY (org_id, project_id, service_name, start_time, trace_id)
TTL toDateTime(start_time) + INTERVAL 30 DAY;

CREATE TABLE IF NOT EXISTS app_metrics
(
    metric_id   String,
    org_id      String,
    project_id  String,
    environment LowCardinality(String),
    metric_name LowCardinality(String),
    value       Float64,
    unit        LowCardinality(String),
    timestamp   DateTime64(3, 'UTC'),
    attributes  Map(String, String)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (org_id, project_id, environment, metric_name, timestamp)
TTL toDateTime(timestamp) + INTERVAL 90 DAY;

CREATE TABLE IF NOT EXISTS app_logs
(
    log_id       String,
    org_id       String,
    project_id   String,
    environment  LowCardinality(String),
    severity     LowCardinality(String),
    service_name LowCardinality(String),
    trace_id     String,
    message      String,
    timestamp    DateTime64(3, 'UTC'),
    attributes   Map(String, String)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (org_id, project_id, environment, severity, timestamp)
TTL toDateTime(timestamp) + INTERVAL 30 DAY;

CREATE TABLE IF NOT EXISTS telemetry_minute_agg
(
    org_id         String,
    project_id     String,
    environment    LowCardinality(String),
    feature        LowCardinality(String),
    provider       LowCardinality(String),
    model          LowCardinality(String),
    minute         DateTime('UTC'),
    request_count  AggregateFunction(count),
    error_count    AggregateFunction(sum, UInt64),
    timeout_count  AggregateFunction(sum, UInt64),
    retry_count    AggregateFunction(sum, UInt64),
    latency_p50    AggregateFunction(quantile(0.5), Float64),
    latency_p95    AggregateFunction(quantile(0.95), Float64),
    input_tokens   AggregateFunction(sum, UInt64),
    output_tokens  AggregateFunction(sum, UInt64),
    cached_tokens  AggregateFunction(sum, UInt64),
    total_cost_usd AggregateFunction(sum, Float64)
)
ENGINE = AggregatingMergeTree()
PARTITION BY toYYYYMM(minute)
ORDER BY (org_id, project_id, environment, feature, provider, model, minute);

CREATE MATERIALIZED VIEW IF NOT EXISTS mv_telemetry_minute_agg
TO telemetry_minute_agg AS
SELECT
    org_id,
    project_id,
    environment,
    feature,
    provider,
    model,
    toStartOfMinute(timestamp) AS minute,
    countState() AS request_count,
    sumState(toUInt64(status IN ('error', 'timeout'))) AS error_count,
    sumState(toUInt64(status = 'timeout')) AS timeout_count,
    sumState(toUInt64(retry_count)) AS retry_count,
    quantileState(0.5)(latency_ms) AS latency_p50,
    quantileState(0.95)(latency_ms) AS latency_p95,
    sumState(toUInt64(input_tokens)) AS input_tokens,
    sumState(toUInt64(output_tokens)) AS output_tokens,
    sumState(toUInt64(cached_tokens)) AS cached_tokens,
    sumState(estimated_cost_usd) AS total_cost_usd
FROM telemetry_events
GROUP BY org_id, project_id, environment, feature, provider, model, minute;
