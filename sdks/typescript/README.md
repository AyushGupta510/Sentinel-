# @sentinel/sdk

Official zero-runtime-dependency TypeScript / Node.js SDK for **Project Sentinel**.

- Privacy by default (`capturePrompts: false`)
- Client-side PII and API-key redaction before telemetry leaves your app
- Bounded in-memory buffer that requeues on transient `429`/`5xx`/network failures and drops permanent `4xx` batches

## Install

Build from this repository:

```bash
cd sdks/typescript
npm install
npm run build
```

## Quick Start

```ts
import { Sentinel } from "@sentinel/sdk";

const sentinel = new Sentinel({
  apiKey: process.env.SENTINEL_API_KEY!,
  endpoint: process.env.SENTINEL_ENDPOINT!,
  environment: process.env.NODE_ENV || "production",
  serviceName: "my-ts-service",
  autoFlushIntervalMs: 5000,
  capturePrompts: false,
});

try {
  await sentinel.track(
    {
      feature: "chat-endpoint",
      operation: "chat",
      provider: "openai",
      model: "gpt-4o-mini",
    },
    async (ctx) => {
      ctx.recordTokens({ inputTokens: 420, outputTokens: 180, cachedTokens: 0 });
    }
  );
} finally {
  await sentinel.flush();
}
```
