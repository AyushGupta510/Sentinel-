from __future__ import annotations

from typing import Any

from packages.core.config import get_settings


def build_onboarding_snippets(project_id: str, api_key_placeholder: str = "YOUR_PROJECT_API_KEY") -> dict[str, Any]:
    api_url = get_settings().public_api_url.rstrip("/")
    python_snippet = f'''from sentinel_sdk import Sentinel

sentinel = Sentinel(
    api_key="{api_key_placeholder}",
    endpoint="{api_url}",
    environment="production",
    service_name="my-ai-app",
    auto_flush=True,  # Sends buffered batches automatically in background
)

with sentinel.track(feature="customer-support", operation="chat", provider="groq", model="llama-3.3-70b-versatile") as span:
    # response = client.chat.completions.create(...)
    span.record_tokens(input_tokens=420, output_tokens=180)
'''
    ts_snippet = f'''import {{ Sentinel }} from "@sentinel/sdk";

const sentinel = new Sentinel({{
  apiKey: "{api_key_placeholder}",
  endpoint: "{api_url}",
  environment: "production",
  serviceName: "my-nextjs-app",
}});

await sentinel.track(
  {{ feature: "customer-support", operation: "chat", provider: "groq", model: "llama-3.3-70b-versatile" }},
  async (ctx) => {{
    // const response = await llm.invoke(prompt);
    ctx.recordTokens({{ inputTokens: 420, outputTokens: 180 }});
  }}
);
await sentinel.flush();
'''
    otel_snippet = f'''OTEL_EXPORTER_OTLP_ENDPOINT={api_url}
OTEL_EXPORTER_OTLP_HEADERS="x-sentinel-api-key={api_key_placeholder}"
OTEL_SERVICE_NAME=my-ai-app
OTEL_RESOURCE_ATTRIBUTES=deployment.environment=production
'''
    curl_snippet = f'''curl -X POST "{api_url}/api/v1/ingest/events" \\
  -H "Content-Type: application/json" \\
  -H "X-Sentinel-API-Key: {api_key_placeholder}" \\
  -d '{{"events":[{{"feature":"smoke-test","provider":"groq","model":"llama-3.3-70b-versatile","input_tokens":120,"output_tokens":60,"latency_ms":210,"status":"ok"}}]}}'
'''
    litellm_snippet = f'''# LiteLLM proxy config callback URL:
# POST {api_url}/api/v1/ingest/litellm
# Header: X-Sentinel-API-Key: {api_key_placeholder}
'''
    return {
        "project_id": project_id,
        "python_sdk": python_snippet,
        "typescript_sdk": ts_snippet,
        "opentelemetry": otel_snippet,
        "curl_test": curl_snippet,
        "litellm_callback": litellm_snippet,
        "otlp_traces_endpoint": f"{api_url}/v1/traces",
        "otlp_metrics_endpoint": f"{api_url}/v1/metrics",
    }
