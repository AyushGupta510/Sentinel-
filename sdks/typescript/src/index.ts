export interface SentinelConfig {
  apiKey: string;
  endpoint?: string;
  environment?: string;
  serviceName?: string;
  deploymentId?: string;
  capturePrompts?: boolean;
  maxBufferSize?: number;
  autoFlushIntervalMs?: number;
}

export interface TrackOptions {
  feature: string;
  operation?: string;
  provider?: string;
  model?: string;
  userId?: string;
  attributes?: Record<string, unknown>;
}

export interface OperationContext {
  recordTokens(usage: { inputTokens?: number; outputTokens?: number; cachedTokens?: number }): void;
  recordRetry(count?: number): void;
  setAttribute(key: string, value: unknown): void;
}

const REDACTION_PATTERNS: Array<[RegExp, string]> = [
  [/\bsk-[A-Za-z0-9_\-]{16,}\b/g, "[REDACTED_API_KEY]"],
  [/\bgh[pousr]_[A-Za-z0-9]{20,}\b/g, "[REDACTED_GITHUB_TOKEN]"],
  [/\bAKIA[0-9A-Z]{16}\b/g, "[REDACTED_AWS_KEY]"],
  [/\bsnt_[A-Za-z0-9_\-]{16,}\b/g, "[REDACTED_SENTINEL_KEY]"],
  [/\bcat_[A-Za-z0-9_\-]{16,}\b/g, "[REDACTED_DEVICE_TOKEN]"],
  [/\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b/g, "[REDACTED_EMAIL]"],
  [/bearer\s+[A-Za-z0-9\-._~+/]+=*/gi, "Bearer [REDACTED_TOKEN]"],
];

const PROMPT_KEYS = new Set([
  "prompt",
  "prompts",
  "completion",
  "completions",
  "messages",
  "raw_prompt",
  "response_text",
  "gen_ai.prompt",
  "gen_ai.completion",
]);

export function redactText(input: string): string {
  let out = input || "";
  for (const [pattern, replacement] of REDACTION_PATTERNS) {
    out = out.replace(pattern, replacement);
  }
  return out;
}

export class Sentinel {
  private readonly apiKey: string;
  private readonly endpoint: string;
  private readonly environment: string;
  private readonly serviceName: string;
  private readonly deploymentId: string;
  private readonly capturePrompts: boolean;
  private readonly maxBufferSize: number;
  private buffer: Array<Record<string, unknown>> = [];
  private dropped = 0;
  private flushTimer: ReturnType<typeof setInterval> | null = null;

  constructor(config: SentinelConfig) {
    this.apiKey = config.apiKey;
    this.endpoint = (config.endpoint || "http://localhost:8000").replace(/\/$/, "");
    this.environment = config.environment || "production";
    this.serviceName = config.serviceName || "default";
    this.deploymentId = config.deploymentId || "";
    this.capturePrompts = Boolean(config.capturePrompts);
    this.maxBufferSize = config.maxBufferSize || 1000;
    if (config.autoFlushIntervalMs && config.autoFlushIntervalMs > 0) {
      this.flushTimer = setInterval(() => {
        void this.flush();
      }, config.autoFlushIntervalMs);
      if (typeof (this.flushTimer as { unref?: () => void }).unref === "function") {
        (this.flushTimer as { unref: () => void }).unref();
      }
    }
  }

  private sanitizeAttributes(attrs?: Record<string, unknown>): Record<string, unknown> {
    if (!attrs) return {};
    const out: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(attrs)) {
      const lower = key.toLowerCase();
      if (["authorization", "api_key", "apikey", "password", "secret", "token"].includes(lower)) {
        out[key] = "[REDACTED]";
        continue;
      }
      if (!this.capturePrompts && PROMPT_KEYS.has(lower)) {
        continue;
      }
      out[key] = typeof value === "string" ? redactText(value) : value;
    }
    return out;
  }

  async track<T>(opts: TrackOptions, fn: (ctx: OperationContext) => Promise<T>): Promise<T> {
    const start = Date.now();
    let inputTokens = 0;
    let outputTokens = 0;
    let cachedTokens = 0;
    let retryCount = 0;
    const attributes: Record<string, unknown> = { ...(opts.attributes || {}) };

    const ctx: OperationContext = {
      recordTokens: ({ inputTokens: inp = 0, outputTokens: out = 0, cachedTokens: cached = 0 }) => {
        inputTokens = Math.max(0, inp);
        outputTokens = Math.max(0, out);
        cachedTokens = Math.max(0, cached);
      },
      recordRetry: (count = 1) => {
        retryCount += Math.max(0, count);
      },
      setAttribute: (key, value) => {
        attributes[key] = value;
      },
    };

    try {
      const result = await fn(ctx);
      this.enqueue({
        timestamp: new Date().toISOString(),
        feature: opts.feature,
        operation: opts.operation || "chat",
        provider: opts.provider || "unknown",
        model: opts.model || "unknown",
        input_tokens: inputTokens,
        output_tokens: outputTokens,
        cached_tokens: cachedTokens,
        retry_count: retryCount,
        latency_ms: Math.max(0, Date.now() - start),
        status: "ok",
        user_id: opts.userId || "",
        attributes: this.sanitizeAttributes(attributes),
      });
      return result;
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      const name = err instanceof Error ? err.name : "Error";
      this.enqueue({
        timestamp: new Date().toISOString(),
        feature: opts.feature,
        operation: opts.operation || "chat",
        provider: opts.provider || "unknown",
        model: opts.model || "unknown",
        input_tokens: inputTokens,
        output_tokens: outputTokens,
        cached_tokens: cachedTokens,
        retry_count: retryCount,
        latency_ms: Math.max(0, Date.now() - start),
        status: name.toLowerCase().includes("timeout") ? "timeout" : "error",
        error_type: name,
        error_message: redactText(msg).slice(0, 500),
        user_id: opts.userId || "",
        attributes: this.sanitizeAttributes(attributes),
      });
      throw err;
    }
  }

  private enqueue(event: Record<string, unknown>): void {
    if (this.buffer.length >= this.maxBufferSize) {
      this.buffer.shift();
      this.dropped += 1;
    }
    this.buffer.push({
      ...event,
      environment: this.environment,
      service_name: this.serviceName,
      deployment_id: this.deploymentId,
      source: "sdk_ts",
    });
  }

  async flush(): Promise<{ sent: number; dropped: number; error?: string }> {
    if (this.buffer.length === 0) return { sent: 0, dropped: this.dropped };
    const batch = this.buffer.splice(0, 100);
    try {
      const resp = await fetch(`${this.endpoint}/api/v1/ingest/events`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Sentinel-API-Key": this.apiKey,
        },
        body: JSON.stringify({ events: batch }),
      });
      if (resp.status === 429 || resp.status >= 500) {
        this.buffer.unshift(...batch);
        return { sent: 0, dropped: this.dropped, error: `HTTP ${resp.status}` };
      }
      if (!resp.ok) {
        // Permanent 4xx (e.g., 401 bad key, 400/413): drop batch instead of retrying forever.
        this.dropped += batch.length;
        return { sent: 0, dropped: this.dropped, error: `HTTP ${resp.status}` };
      }
      return { sent: batch.length, dropped: this.dropped };
    } catch (err) {
      // Never crash host application on transient network outages.
      this.buffer.unshift(...batch);
      const msg = err instanceof Error ? err.message : String(err);
      return { sent: 0, dropped: this.dropped, error: msg };
    }
  }

  async close(): Promise<void> {
    if (this.flushTimer) {
      clearInterval(this.flushTimer);
      this.flushTimer = null;
    }
    await this.flush();
  }
}
