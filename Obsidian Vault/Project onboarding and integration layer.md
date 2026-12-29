Project onboarding and integration layer

### **A. Repository intelligence**

When a developer connects GitHub, Sentinel should inspect the permitted repository information and look for:

- Python, JavaScript or TypeScript.
    
- Streamlit, FastAPI, Flask, Next.js and other frameworks.
    
- OpenAI, Anthropic, Gemini or compatible model SDKs.
    
- LangChain, LangGraph and other AI frameworks.
    
- Model identifiers and relevant configuration references.
    
- Existing observability libraries.
    
- Deployment configuration and dependency files.
    

Its output might look like this:

**Repository analysis**

Detected framework

**Streamlit**

Language

**Python**

AI integration

**OpenAI-compatible SDK**

Deployment

**Streamlit Cloud**

**Monitoring setup**

- Runtime instrumentation not yet configured.
    
- Model usage data not yet available.
    
- Application health endpoint not yet configured.
    
    Setup required

Never treat the presence of an API key variable or model name in a repository as proof of live usage. Also, do not read or transmit `.env` values or exposed credentials.

### **B. Sentinel SDK**

This is one of the most important things you will build.

Developers need an easy way to send telemetry to Sentinel.

Eventually provide two packages:

```
sentinel-sdk-python
@sentinel/sdk
```

The Python package supports Python applications, including Streamlit and FastAPI. The TypeScript package supports Node.js and JavaScript applications.

For example, a developer should be able to initialize monitoring:

```
from sentinel import Sentinel

sentinel = Sentinel(
    api_key="PROJECT_KEY",
    environment="production"
)
```

And associate an AI operation with a feature:

```
with sentinel.track(
    feature="customer-support",
    operation="chat"
):
    response = model.invoke(question)
```

This is illustrative API design, not a finished SDK.

The SDK should capture information such as:

```
project_id
environment
service_name
deployment_id
trace_id
timestamp
provider
model
operation
input_tokens
output_tokens
latency_ms
status
error_type
estimated_cost
feature
```

It should not automatically save every conversation or raw prompt.

Developers should control what content is sent, and sensitive data should be filtered before telemetry leaves their application.

### **C. OpenTelemetry integration**

I recommend making [OpenTelemetry](https://opentelemetry.io/docs/languages/python/instrumentation/?utm_source=chatgpt.com) the standard telemetry interface rather than inventing an entirely separate instrumentation standard.

OpenTelemetry lets applications emit telemetry through SDKs and exporters. Its Python documentation covers instrumentation, while the [exporter documentation](https://opentelemetry.io/docs/languages/python/exporters/?utm_source=chatgpt.com) explains how data can be sent through an OpenTelemetry Collector to different backends. [GenAI semantic conventions](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/registry/spans/gen_ai.client.invoke_agent.md?utm_source=chatgpt.com) also define useful model and token-usage attributes.

This makes Sentinel more portable.

We can also make an OTLP ingestion endpoint so applications with existing instrumentation can connect without adopting our custom SDK first.

### **D. Optional AI gateway**

This is where [LiteLLM](https://docs.litellm.ai/docs/router/learn/reliability?utm_source=chatgpt.com) becomes useful.

Some developers already route all their model requests through an AI gateway. Others directly call providers using their own SDKs.

Offer LiteLLM as an optional integration:

```
Customer application
        |
        v
 LiteLLM Proxy
        |
        v
 AI model provider
        |
        v
 Usage and request telemetry
        |
        v
     Sentinel
```

LiteLLM's documentation describes model routing, retries, fallback behavior and deployment cooldowns. Its [model cost map](https://docs.litellm.ai/docs/proxy/model_cost_map?utm_source=chatgpt.com) includes model prices, context limits and capabilities, and can be updated without upgrading the proxy. [Budget controls](https://docs.litellm.ai/docs/proxy/ai_tool_budgets?utm_source=chatgpt.com) are also available.

**Don't force every customer to use LiteLLM.** Sentinel should work with direct provider SDKs, its own instrumentation and an optional gateway.