# Sentinel Security Model

Enforced rules from product documentation:

1. **Minimum GitHub Permissions**: Read-only repository inspection by default; write/PR permissions only when explicitly granted for optional instrumentation PRs. Never read or transmit `.env` values or exposed credentials.
2. **Strict Tenant Isolation**: Every query and API route scopes strictly by `org_id` and `project_id` verified against the authenticated user's membership. RAG similarity search filters by `project_id`.
3. **API Keys & Secrets**: Ingestion keys are stored hashed (SHA-256) with lookup prefix and Fernet-encrypted envelope for lifecycle management, instant rotation, and revocation. Never hardcoded.
4. **LLM Context Isolation**: Customer provider secrets and integration tokens are never exposed to the investigation LLM.
5. **PII & Credential Redaction**: Redaction runs both client-side (SDKs) and server-side (ingestion pipeline) before storage.
6. **Prompt Privacy Default**: Raw prompts and completions are NOT captured or stored unless a project explicitly opts in.
7. **Read-Only AI Investigation Initially**: AI collects evidence and proposes actions; deterministic policy code decides what is authorized.
8. **Human-Approved Remediation**: State-changing actions require explicit approval from an authorized role (`owner | admin | developer` depending on risk level) via resumable interrupt state.
9. **Immutable Audit History**: All key operations, approvals, rejections, policy denials, remediation executions, and verifications append to `audit_logs`.
10. **Prompt-Injection Defense**: Logs, traces, repo snippets, and retrieved runbooks are wrapped as delimited untrusted evidence data. Structured outputs and allowlisted tools prevent untrusted text from overriding permissions.
