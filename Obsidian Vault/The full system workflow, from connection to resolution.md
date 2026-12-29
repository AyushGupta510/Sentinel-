# 

Let's connect all these components in one practical scenario.

Imagine a startup has built an AI customer-support application and deployed it using Streamlit.

## **Example: customer-support application**

**Connected project**

Monitoring enabled

The example below illustrates the complete product behavior, not actual monitored data.

**Step 1 — Initial setup**

The developer connects GitHub and configures the Sentinel SDK in the application.

**Step 2 — Application monitoring**

Sentinel observes API requests, model calls, errors, latency and deployment events.

**Step 3 — Distress detected**

The application begins experiencing increased response latency and a higher model failure rate.

Incident detected

**Step 4 — Investigation**

LangGraph gathers relevant traces, logs, model errors and deployment changes. RAG searches the application's runbooks.

**Step 5 — Model analysis**

Sentinel identifies that the current model configuration is contributing to a performance issue. Its model advisor evaluates compatible alternatives.

**Step 6 — Recommendation**

Sentinel provides a report showing the likely issue, evidence and alternative model options with evaluation results.

**Step 7 — Human decision**

The developer reviews the recommendation and tests the selected change in staging.

**Step 8 — Verification**

Sentinel compares the new latency, error rate, quality and estimated cost against the previous baseline.

Outcome recorded

Notice that Sentinel does not blindly change the application. It gives the developer a useful diagnosis and a safe route to improve the system.

# **10. The dashboard I would build**

The web dashboard is the main product. It should be useful without installing the desktop cat.

I would organize it into these pages:

**Sentinel dashboard concept**

Product layout

**Project health**

Healthy

Error rate

# **0.8%**

p95 latency

# **820ms**

Incidents

# **2**

Illustrative values.

**Cost intelligence**

Spend, model usage, cost trends and anomalies.

**Model advisor**

Best-fit models, evaluation results and savings estimates.

**Incidents**

Investigation history, evidence and recommended actions.

**Deployments**

Release history and correlation with failures.

**Security and integrations**

Connected providers, API keys, permissions, retention and audit history.

For real customers, the dashboard should prioritize useful answers over simply displaying dozens of graphs.