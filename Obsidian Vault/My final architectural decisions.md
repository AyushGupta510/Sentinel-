# 

Here is what I would freeze as the initial design direction.

|Decision|My recommendation|
|---|---|
|Product identity|AI application reliability and cost intelligence platform|
|Main customer|Solo developers and early-stage AI startups|
|First integrations|GitHub, Python SDK, OpenTelemetry|
|First deployment targets|Streamlit and FastAPI; Vercel/Next.js as the next target|
|AI framework|LangChain + LangGraph|
|Internal agent observability|LangSmith|
|Telemetry standard|OpenTelemetry|
|Optional gateway|LiteLLM|
|Storage|PostgreSQL + ClickHouse|
|Model recommendations|Pricing registry + representative evaluations + measured performance|
|Remediation|Human-approved, restricted actions|
|Main interface|Next.js dashboard|
|Desktop character|PySide6, built last|

**The three things that should make Sentinel different are:**

1. It understands the health of the actual AI application, not just the agent execution trace.
    
2. It connects reliability information with real usage and cost information.
    
3. It recommends models based on measured quality, latency, reliability and cost for the customer's workload.
    

The most important thing I would avoid is turning this into an oversized clone of LangSmith, Grafana or Datadog. Use those ecosystems and standards wherever practical. Build the product layer that connects their evidence to decisions developers can act on.