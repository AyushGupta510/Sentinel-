
I would keep these technologies, but use each for a specific responsibility.

|Technology|Sentinel responsibility|
|---|---|
|LangChain|Model interfaces, prompts, structured outputs and tool integration|
|LangGraph|Multi-step incident investigation and stateful workflows|
|LangSmith|Debugging and evaluating Sentinel's own AI workflows|
|RAG|Searching runbooks, documentation and previous incidents|
|OpenTelemetry|Standard application telemetry|
|LiteLLM|Optional multi-provider gateway and routing|

There is an important difference here.

**LangSmith should monitor Sentinel's AI brain, not become Sentinel's entire production monitoring system.**

The LangGraph documentation describes how LangSmith can visualize individual agent execution steps, debug locally running agents, evaluate performance and monitor agents. [LangSmith observability documentation](https://docs.langchain.com/oss/python/langgraph/observability?utm_source=chatgpt.com).

Sentinel's target application telemetry comes from its own SDK, OpenTelemetry and authorized external integrations.

### **The actual incident investigation graph**

Suppose a developer's AI chatbot starts failing.

This is how the LangGraph investigator should work:

![[Pasted image 20261224183534.png]]

For its state, use fields such as:

```
incident_id
project_id
environment
service_name
time_window
logs
metrics
traces
deployment_changes
model_usage
retrieved_documents
hypotheses
evidence_gaps
proposed_action
approval_status
verification_result
```

LangGraph is a good fit here because investigations can branch, persist state and pause for approval. Its current documentation describes checkpointers and persistence for resuming execution, as well as interrupts for human-in-the-loop workflows. [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence?trk=article-ssr-frontend-pulse_little-text-block&utm_source=chatgpt.com) · [Interrupts](https://docs.langchain.com/oss/javascript/langgraph/interrupts?utm_source=chatgpt.com).

A useful design rule:

- Normal monitoring and cost calculations: Python services and SQL.
    
- Incident reasoning and evidence gathering: LangGraph.
    
- Model ranking: an evaluation and scoring service, not an unconstrained AI agent.
    
- Human authorization: deterministic policy code.
    

For complex, long-running workflows in a later production version, evaluate [Temporal](https://docs.temporal.io/durable-execution?utm_source=chatgpt.com) for durable execution. You do not need it in the first MVP.

# **8. Recommended technology stack**

This is the stack I would choose for the first serious product. It uses established technologies with production-oriented capabilities rather than trying to use every recently released framework.

|Layer|Recommended stack|Why|
|---|---|---|
|Web frontend|Next.js, React, TypeScript|Main customer dashboard|
|UI|Tailwind CSS, shadcn/ui|Consistent interface|
|Backend|FastAPI, Python, Pydantic|APIs, integrations and ingestion|
|SDK|Python SDK first, TypeScript SDK next|Customer application instrumentation|
|Telemetry|OpenTelemetry SDK and Collector|Standardized data collection|
|AI orchestration|LangGraph|Stateful investigations|
|LLM interfaces|LangChain|Model and tool integration|
|AI observability|LangSmith|Trace Sentinel's own AI workflows|
|Optional model gateway|LiteLLM|Routing, retries, budgets and provider abstraction|
|Primary database|PostgreSQL|Users, projects, configuration and incidents|
|Analytics database|ClickHouse|High-volume telemetry and usage analysis|
|Vector search|pgvector|Runbook and incident retrieval|
|Cache / initial job queue|Redis|Caching, rate limits and background work|
|Background processing|Python workers|Aggregation, alerts and evaluations|
|Desktop companion|PySide6|Transparent floating desktop character|
|Testing|pytest, Playwright|Backend and UI tests|
|CI/CD|GitHub Actions, Docker|Repeatable tests and deployment|

Some important references for this stack:

- [OpenTelemetry Python instrumentation](https://opentelemetry.io/docs/languages/python/instrumentation/?utm_source=chatgpt.com) and [exporters](https://opentelemetry.io/docs/languages/python/exporters/?utm_source=chatgpt.com).
    
- [ClickHouse observability](https://clickhouse.com/use-cases/observability?utm_source=chatgpt.com) describes its use for querying high-volume logs and traces.
    
- [LiteLLM's model cost map](https://docs.litellm.ai/docs/proxy/model_cost_map?utm_source=chatgpt.com) supplies useful pricing and capability metadata.
    
- [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence?trk=article-ssr-frontend-pulse_little-text-block&utm_source=chatgpt.com) supports resumable stateful workflows.
    

A technical caution: the current OpenTelemetry Python status page lists traces and metrics as stable while its logs component is still marked in development. I would make traces and metrics the first standard pipeline and validate the logging path separately. [OpenTelemetry Python status](https://opentelemetry.io/docs/languages/python/?utm_source=chatgpt.com).

### **Why PostgreSQL and ClickHouse?**

They have different jobs.

**PostgreSQL** stores relatively structured product data:

- Users and organizations.
    
- Projects and environments.
    
- GitHub connections.
    
- Provider configurations.
    
- Alert rules.
    
- Incidents.
    
- Recommendations.
    
- Approvals and audit records.
    

**ClickHouse** stores high-volume analytical telemetry:

- LLM request events.
    
- Model usage.
    
- Latency observations.
    
- Error events.
    
- Time-series aggregations.
    
- Trace/span data.
    

Don't start with a dozen microservices. Build a **modular monolith**: a single FastAPI application with clear internal modules and a separate worker process. Introduce additional infrastructure as actual usage justifies it.