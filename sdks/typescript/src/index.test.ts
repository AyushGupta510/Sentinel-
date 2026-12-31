import assert from "node:assert/strict";
import test from "node:test";
import { Sentinel, redactText } from "./index";

test("redactText strips secrets and PII", () => {
  const raw =
    "err sk-1234567890abcdefghijklmnop ghp_abcdefghijklmnopqrstuvwxyz1234 " +
    "AKIAIOSFODNN7EXAMPLE snt_1234567890abcdefghijklmnop alice@example.com Bearer abc.def.ghi";
  const out = redactText(raw);
  assert.ok(!out.includes("sk-123456"));
  assert.ok(!out.includes("ghp_"));
  assert.ok(!out.includes("AKIAIOSFODNN7EXAMPLE"));
  assert.ok(!out.includes("snt_123456"));
  assert.ok(!out.includes("alice@example.com"));
  assert.ok(!out.includes("abc.def.ghi"));
});

test("track drops prompts by default, redacts errors, and never swallows exceptions", async () => {
  const captured: Array<{ url: string; headers: Record<string, string>; body: any }> = [];
  const origFetch = globalThis.fetch;
  globalThis.fetch = (async (url: string | URL | Request, init?: RequestInit) => {
    captured.push({
      url: String(url),
      headers: (init?.headers || {}) as Record<string, string>,
      body: JSON.parse(String(init?.body || "{}")),
    });
    return new Response(JSON.stringify({ accepted: 2 }), { status: 202 });
  }) as typeof fetch;

  try {
    const sdk = new Sentinel({ apiKey: "snt_test_key", endpoint: "https://api.example.com/" });
    const value = await sdk.track(
      {
        feature: "support",
        provider: "openai",
        model: "gpt-4o-mini",
        attributes: { prompt: "hidden", email: "bob@example.com", authorization: "Bearer secret" },
      },
      async (ctx) => {
        ctx.recordTokens({ inputTokens: 120, outputTokens: 45, cachedTokens: 10 });
        ctx.recordRetry(1);
        return "ok";
      }
    );
    assert.equal(value, "ok");

    await assert.rejects(
      () =>
        sdk.track({ feature: "support", provider: "openai", model: "gpt-4o" }, async () => {
          const e = new Error("Timeout calling sk-1234567890abcdefghijklmnop");
          e.name = "TimeoutError";
          throw e;
        }),
      /TimeoutError|Timeout calling/
    );

    const res = await sdk.flush();
    assert.equal(res.sent, 2);
    assert.equal(res.dropped, 0);
    assert.equal(captured.length, 1);
    assert.equal(captured[0].url, "https://api.example.com/api/v1/ingest/events");
    assert.equal(captured[0].headers["X-Sentinel-API-Key"], "snt_test_key");

    const [ev1, ev2] = captured[0].body.events;
    assert.equal(ev1.source, "sdk_ts");
    assert.equal(ev1.input_tokens, 120);
    assert.equal(ev1.cached_tokens, 10);
    assert.equal(ev1.retry_count, 1);
    assert.equal(ev1.attributes.prompt, undefined);
    assert.equal(ev1.attributes.email, "[REDACTED_EMAIL]");
    assert.equal(ev1.attributes.authorization, "[REDACTED]");
    assert.equal(ev2.status, "timeout");
    assert.ok(!String(ev2.error_message).includes("sk-123456"));
    await sdk.close();
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("flush requeues transient 5xx and drops permanent 4xx", async () => {
  const origFetch = globalThis.fetch;
  let status = 503;
  globalThis.fetch = (async () => new Response("err", { status })) as typeof fetch;
  try {
    const sdk = new Sentinel({ apiKey: "snt_bad", endpoint: "http://127.0.0.1:9" });
    await sdk.track({ feature: "f" }, async () => {});

    const r1 = await sdk.flush();
    assert.equal(r1.sent, 0);
    assert.equal(r1.dropped, 0);

    status = 401;
    const r2 = await sdk.flush();
    assert.equal(r2.sent, 0);
    assert.equal(r2.dropped, 1);

    const r3 = await sdk.flush();
    assert.equal(r3.sent, 0);
    assert.equal(r3.dropped, 1);
    await sdk.close();
  } finally {
    globalThis.fetch = origFetch;
  }
});
