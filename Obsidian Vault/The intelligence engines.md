

This is where Sentinel becomes more than a collection of dashboards.

I would implement three separate engines.

## **Engine A — Reliability and distress detection**

Its job is to detect whether the application is experiencing problems.

Some metrics it should observe:

|Metric|What it tells us|
|---|---|
|Request count|How many requests the system processes|
|Error rate|How frequently requests fail|
|p50/p95 latency|Typical and slower-end response times|
|Timeout rate|How often requests exceed time limits|
|Provider error rate|Whether AI model calls are failing|
|Retry rate|Whether repeated attempts are occurring|
|Dependency health|Whether databases or external services are failing|
|Deployment changes|Whether an incident followed a release|

The detection process should be deterministic initially.

For example:

```
if error_rate > configured_threshold:
    create_incident("High error rate")
```

Later you can introduce baselines and anomaly detection.

Don't make an LLM responsible for deciding whether a system has crossed a critical reliability threshold. Rules, measured data and configured service objectives should drive that decision.

## **Engine B — Cost intelligence**

This engine answers:

- How much is the application spending?
    
- Which model is consuming the most money?
    
- Which feature is expensive?
    
- Which provider is generating the most cost?
    
- Are retries increasing spending?
    
- Are prompts unnecessarily large?
    
- Is the cost per successful operation increasing?
    

The fundamental requirement is accurate token accounting.

For example:

**Illustrative cost analysis**

Example figures, not real provider pricing.

**Support chatbot**

# **$42**

|Category|Estimated cost|
|---|---|
|Model A|$25|
|Model B|$11|
|Retries|$4|
|Other model calls|$2|

Cost anomaly

Spending increased compared with the previous baseline.

The important detail: calculate costs using the correct model and provider rates at the time the request was made, including cached tokens and other billable units where applicable.

You should store a versioned price snapshot with a timestamp.

Also distinguish:

- **Estimated API cost:** Calculated from observed usage and known rates.
    
- **Provider-reported billed usage:** Usage or amounts supplied by the provider.
    
- **Invoice-reconciled cost:** Amount confirmed against a billing statement or invoice.
    

Don't advertise estimated token costs as exact invoices.

## **Engine C — Model intelligence and recommendation**

This is the feature I would use to differentiate Sentinel.

Your product should not recommend a model simply because it is the cheapest.

It should recommend the model that best satisfies the application's requirements.

### **How should it work?**

First, Sentinel identifies what the application does.

For example:

|Application workload|Important requirements|
|---|---|
|Customer support chatbot|Accuracy, latency, cost, context|
|Document Q&A / RAG|Grounded answers, retrieval quality, citations|
|Data extraction|Structured output accuracy, consistency|
|Coding assistant|Reasoning, code correctness, context|
|Classification|Accuracy and low cost|
|Agentic application|Tool calling, multi-step reliability, latency|

Next, Sentinel builds a requirement profile.

Example:

```
{
  "task": "customer_support",
  "required_capabilities": [
    "structured_output",
    "tool_calling"
  ],
  "max_latency_ms": 3000,
  "quality_requirement": 0.90,
  "budget_priority": "balanced"
}
```

These are illustrative configuration fields. In the actual product, quality targets need a well-defined evaluation method.

### **Model recommendation workflow**

![[Pasted image 20261224183349.png]]

### **How Sentinel determines the best model**

It should calculate at least four dimensions:

**1. Quality:** Does the candidate answer the application's representative tasks correctly?

**2. Cost:** What is the total billable cost for that workload?

**3. Latency:** How quickly does the model respond under comparable conditions?

**4. Reliability:** What percentage of calls succeed? How often do timeouts, rate limits and provider errors occur?

A particularly valuable metric would be:

\[ \text{Cost per successful task} = \frac{\text{Total model and retry cost}} {\text{Number of tasks passing the quality threshold}} \]

This is much more useful than simply comparing the price of one million input tokens.

### **What should the dashboard recommend?**

**Model recommendation**

Illustrative comparison. Actual results must come from evaluation and measured application traffic.

**Lowest cost**

Budget choice

Model A

Lowest estimated cost among the candidates that passed the minimum quality requirement.

**Best balance**

Model B

The strongest balance of measured quality, latency, reliability and cost for the selected workload.

**Best quality**

Model C

Highest evaluation score, but potentially higher cost or latency.

**Recommendation explanation**

Model B is recommended because it passed the quality threshold and had a better measured cost/performance balance on the test dataset.

This system should have a proper evaluation dataset. It can use a collection of representative, privacy-filtered inputs and expected outputs, with human review for subjective quality.

You can also run a limited canary or shadow evaluation before changing production traffic.

**Never automatically switch a customer's production model just because an algorithm thinks another one is cheaper.** Provide evidence and let the developer approve it.