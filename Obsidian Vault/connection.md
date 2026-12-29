## **3. One important technical reality: connecting a repository is not enough**

This is probably the most important architectural decision in the entire project.

Imagine someone gives Sentinel:

- A GitHub repository.
    
- A deployed Streamlit URL.
    
- Their Vercel project.
    
- A website built using an AI model.
    

What can Sentinel learn from those things?

|Source|What Sentinel can learn|
|---|---|
|GitHub repository|Frameworks, dependencies, model SDKs, configured model identifiers and likely integration points|
|Deployment platform|Deployment history, project metadata and whatever runtime information its authorized APIs expose|
|Runtime instrumentation|Actual requests, latency, errors, token counts, model usage and application events|
|Provider usage/billing data|Additional usage or billing information, where the provider exposes it|

A repository cannot tell Sentinel how many tokens a production application actually used yesterday. It cannot reliably reveal how much a customer paid, which API calls timed out or which model response was poor.

Those facts must come from runtime telemetry, provider usage data or authorized integrations.

### **Therefore, Sentinel needs three connection methods**

**A. Repository connection**

Build first

Connect a GitHub repository through a GitHub App. Identify frameworks, AI libraries and deployment clues. Initially use read-only permissions.

**B. Runtime instrumentation**

Core requirement

A Sentinel SDK or OpenTelemetry integration sends runtime information to Sentinel.

**C. External provider integrations**

Expand over time

Connect platforms such as Vercel, Sentry, existing observability services and AI provider usage sources through authorized APIs and webhooks.

For GitHub, build a GitHub App and request the minimum necessary permissions. GitHub explicitly recommends selecting only the permissions an app requires. Later, offer optional permission to create an instrumentation pull request rather than asking for write access on day one. [GitHub App permission documentation](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app?apiVersion=2022-11-28&utm_source=chatgpt.com).

For Vercel, its [REST API](https://vercel.com/docs/rest-api?utm_source=chatgpt.com) and [webhooks](https://vercel.com/docs/webhooks?utm_source=chatgpt.com) give us a route to deployment and project integrations.

For Streamlit, the [Community Cloud documentation](https://docs.streamlit.io/deploy/streamlit-community-cloud?trk=article-ssr-frontend-pulse_little-text-block&utm_source=chatgpt.com) describes GitHub-connected deployment and application management, including logs in its management experience. I would not assume that every Streamlit deployment exposes a universal programmatic log API. Our own SDK and telemetry endpoint should be the reliable cross-platform route.

**My recommendation:** Make runtime instrumentation the universal foundation. Integrate platforms as additional evidence sources, rather than attempting to scrape every deployed website.