# Sentinel Product Specification

Sentinel is a production intelligence platform for AI-powered applications built by solo developers, startups, AI product teams, and agencies (Streamlit, FastAPI, Vercel, Next.js).

## The Five Questions Sentinel Answers
1. Is the application healthy?
2. What is going wrong?
3. Why might it be happening?
4. What should the developer do?
5. Did the approved fix actually resolve the problem?

## Four Core Capabilities
1. **AI & Traditional Application Monitoring**: Errors, latency (p50/p95), timeouts, retries, unusual token usage, provider outages, and API/job/database health.
2. **Cost Intelligence**: Spend by model, feature, provider, retries, prompt-size outliers, cost anomalies, and cost per successful operation. Clearly distinguishes *Estimated API Cost*, *Provider-Reported Billed Usage*, and *Invoice-Reconciled Cost*.
3. **Model & Provider Recommendations**: Evaluates compatible alternatives against representative, privacy-filtered workloads using quality, latency, reliability, and `Cost per successful task`. Presents *Lowest cost*, *Best balance*, and *Best quality* tiers. Never auto-switches production models.
4. **Incident Investigation**: Collects evidence (logs, metrics, traces, deployments, model usage), retrieves runbooks via RAG, forms hypotheses, creates structured reports, applies deterministic policy checks, requests human approval, runs permitted actions, and verifies post-action outcomes.

## Customer Journey
1. Sign in & connect project (GitHub repo + optional deployment platform).
2. Automated repository analysis (framework, language, AI libraries, models, observability setup).
3. Enable runtime monitoring via Sentinel SDK, OpenTelemetry OTLP, or optional LiteLLM gateway.
4. Establish baseline telemetry & cost accounting.
5. View health, costs, deployments, and incidents in Next.js dashboard (and optional PySide6 cat companion).
6. Investigate incidents via LangGraph + RAG.
7. Evaluate & compare model recommendations in staging.
8. Approve changes & verify measurable improvement against baseline.

## Key Product Metrics Tracked
- Time to first telemetry
- Percentage of connected projects receiving useful insights
- Recommendation acceptance rate
- Verified cost or reliability improvements post-change
