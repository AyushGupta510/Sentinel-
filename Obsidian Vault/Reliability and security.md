

Because customers will connect repositories, application telemetry and potentially API usage data, security cannot be a finishing feature.

I would enforce these rules:

|Concern|Design decision|
|---|---|
|Repository access|Minimum GitHub permissions|
|Customer separation|Strict organization/project isolation|
|API keys|Encrypted storage, rotation and revocation|
|Secrets|Never expose customer provider secrets to the investigation LLM|
|Logs|Redact personal information and credentials|
|Prompt data|Don't capture full prompts or responses by default|
|AI actions|Read-only investigation initially|
|Remediation|Explicit user approval and restricted permissions|
|Audit|Store who approved an action and its outcome|
|Agent safety|Treat logs, repository text and retrieved documents as untrusted input|

One particularly important threat is prompt injection through untrusted application logs, repository files or retrieved documentation. The investigation agent must never treat those sources as instructions to override its permissions.

The AI should recommend actions, but the policy layer—not the LLM—must decide which actions are authorized.