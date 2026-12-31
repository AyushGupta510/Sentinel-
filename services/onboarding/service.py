from __future__ import annotations

from typing import Any

from packages.core.config import get_settings


def build_onboarding_snippets(
    project_id: str,
    api_key_placeholder: str = "YOUR_SENTINEL_PROJECT_KEY",
) -> dict[str, Any]:
    """Build SDK-only onboarding snippets for connecting any project to Sentinel."""
    api_url = get_settings().public_api_url.rstrip("/")

    install = {
        "python": 'pip install "git+https://github.com/AyushGupta510/Sentinel-.git#subdirectory=sdks/python"',
        "typescript": "npm install @sentinel/sdk  # (or build local tarball from ./sdks/typescript)",
    }

    python_snippet = f'''# Official Sentinel Python SDK (FastAPI, Streamlit, Flask, LangChain, scripts)
# Install: {install["python"]}
import os
from sentinel_sdk import Sentinel

sentinel = Sentinel(
    api_key=os.environ["SENTINEL_API_KEY"],  # {api_key_placeholder}
    endpoint="{api_url}",
    environment=os.getenv("APP_ENV", "production"),
    service_name="my-python-app",
    auto_flush=True,        # Batches events in the background
    capture_prompts=False,  # Privacy default: prompts/completions are NOT captured
)

try:
    with sentinel.track(
        feature="chat-endpoint",
        operation="chat",
        provider="openai",  # openai | groq | anthropic | google | deepseek | mistral
        model="gpt-4o-mini",
    ) as span:
        # response = your_llm_call(...)
        span.record_tokens(input_tokens=420, output_tokens=180, cached_tokens=0)
        # Optional helpers:
        # span.record_retry(1)
        # span.set_model("groq", "openai/gpt-oss-20b")
        # span.set_attribute("route", "/chat")
finally:
    # Guarantees buffered events & errors flush in serverless or short-lived runs:
    sentinel.flush()
'''

    ts_snippet = f'''// Official Sentinel TypeScript / Node.js SDK (Next.js, Express, Edge, workers)
// Install: {install["typescript"]}
import {{ Sentinel }} from "@sentinel/sdk";

const sentinel = new Sentinel({{
  apiKey: process.env.SENTINEL_API_KEY!, // {api_key_placeholder}
  endpoint: "{api_url}",
  environment: process.env.NODE_ENV || "production",
  serviceName: "my-ts-service",
  autoFlushIntervalMs: 5000, // Optional background flush for long-running servers
  capturePrompts: false,     // Privacy default: prompts/completions are NOT captured
}});

try {{
  await sentinel.track(
    {{
      feature: "chat-endpoint",
      operation: "chat",
      provider: "openai", // openai | groq | anthropic | google | deepseek | mistral
      model: "gpt-4o-mini",
    }},
    async (ctx) => {{
      // const response = await llm.invoke(prompt);
      ctx.recordTokens({{ inputTokens: 420, outputTokens: 180, cachedTokens: 0 }});
      // Optional helpers:
      // ctx.recordRetry(1);
      // ctx.setAttribute("route", "/api/chat");
    }}
  );
}} finally {{
  await sentinel.flush();
}}
'''

    webhooks = {
        "github": f"{api_url}/api/v1/webhooks/github?project_id={project_id}",
        "vercel": f"{api_url}/api/v1/webhooks/vercel?project_id={project_id}",
        "sentry": f"{api_url}/api/v1/webhooks/sentry?project_id={project_id}",
    }

    return {
        "project_id": project_id,
        "recommended_option": "sdk",
        "integration_mode": "sdk_only",
        "install": install,
        "python_sdk": python_snippet,
        "typescript_sdk": ts_snippet,
        "webhooks": webhooks,
    }
