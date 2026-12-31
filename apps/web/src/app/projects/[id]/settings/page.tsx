"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Check,
  Copy,
  KeyRound,
  Plus,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { PixelCompanion } from "@/components/PixelCompanion";
import {
  DashboardPageHeader,
  FolderSection,
  StatusBadge,
  TactileButton,
} from "@/components/ui/SentinelUI";
import { apiFetch } from "@/lib/api";

async function copyText(text: string): Promise<boolean> {
  try {
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // fallback below
  }
  try {
    const el = document.createElement("textarea");
    el.value = text;
    el.setAttribute("readonly", "");
    el.style.position = "fixed";
    el.style.opacity = "0";
    document.body.appendChild(el);
    el.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(el);
    return ok;
  } catch {
    return false;
  }
}

export default function SettingsPage() {
  const { id } = useParams<{ id: string }>();
  const [onboarding, setOnboarding] = useState<any>(null);
  const [keys, setKeys] = useState<any[]>([]);
  const [newKeyValue, setNewKeyValue] = useState("");
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [runbooks, setRunbooks] = useState<any[]>([]);
  const [rbTitle, setRbTitle] = useState("");
  const [rbContent, setRbContent] = useState("");
  const [repoUrl, setRepoUrl] = useState("");

  // Quick Connect SDK snippets & External integrations
  const [activeSnippetTab, setActiveSnippetTab] = useState<"python_sdk" | "typescript_sdk">(
    "python_sdk"
  );
  const [copiedSnippet, setCopiedSnippet] = useState(false);
  const [copiedInstall, setCopiedInstall] = useState(false);
  const [integrations, setIntegrations] = useState<any[]>([]);
  const [intProvider, setIntProvider] = useState("github");
  const [intToken, setIntToken] = useState("");
  const [intBusy, setIntBusy] = useState(false);
  const [intNotice, setIntNotice] = useState<string | null>(null);

  const [pageError, setPageError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setPageError(null);
    const results = await Promise.allSettled([
      apiFetch(`/api/v1/projects/${id}/onboarding`),
      apiFetch(`/api/v1/projects/${id}/api-keys`),
      apiFetch(`/api/v1/projects/${id}/audit-logs?limit=25`),
      apiFetch(`/api/v1/projects/${id}/runbooks`),
      apiFetch(`/api/v1/projects/${id}/integrations`),
    ]);

    const errors: string[] = [];

    if (results[0].status === "fulfilled") {
      setOnboarding(results[0].value);
      setRepoUrl(results[0].value?.project?.repo_url || "");
    } else {
      errors.push("onboarding details");
    }

    if (results[1].status === "fulfilled") {
      setKeys(Array.isArray(results[1].value) ? results[1].value : []);
    } else {
      errors.push("API keys");
    }

    if (results[2].status === "fulfilled") {
      setAuditLogs(Array.isArray(results[2].value) ? results[2].value : []);
    } else {
      errors.push("audit logs");
    }

    if (results[3].status === "fulfilled") {
      setRunbooks(Array.isArray(results[3].value) ? results[3].value : []);
    } else {
      errors.push("runbooks");
    }

    if (results[4].status === "fulfilled") {
      setIntegrations(Array.isArray(results[4].value) ? results[4].value : []);
    } else {
      errors.push("integrations");
    }

    if (errors.length > 0) {
      setPageError(`Failed to load ${errors.join(", ")}. Please refresh and try again.`);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function createKey() {
    setPageError(null);
    try {
      const res = await apiFetch(`/api/v1/projects/${id}/api-keys`, {
        method: "POST",
        body: JSON.stringify({ name: "sdk-key", scopes: ["ingest"] }),
      });
      setNewKeyValue(res.api_key);
      await load();
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to create API key.");
    }
  }

  async function rotateKey(keyId: string) {
    setPageError(null);
    try {
      const res = await apiFetch(`/api/v1/projects/${id}/api-keys/${keyId}/rotate`, {
        method: "POST",
      });
      setNewKeyValue(res.api_key);
      await load();
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to rotate API key.");
    }
  }

  async function revokeKey(keyId: string) {
    setPageError(null);
    try {
      await apiFetch(`/api/v1/projects/${id}/api-keys/${keyId}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to revoke API key.");
    }
  }

  async function analyzeRepo() {
    setPageError(null);
    try {
      const res = await apiFetch(`/api/v1/projects/${id}/github/analyze`, {
        method: "POST",
        body: JSON.stringify({ repo_url: repoUrl }),
      });
      if (res?.error) {
        setPageError(String(res.error));
      }
      await load();
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to analyze repository.");
    }
  }

  async function saveIntegration(e: React.FormEvent) {
    e.preventDefault();
    setPageError(null);
    setIntNotice(null);
    setIntBusy(true);
    try {
      const credentials: Record<string, string> = {};
      if (intToken.trim()) {
        credentials.token = intToken.trim();
        if (intProvider === "langfuse") credentials.secret_key = intToken.trim();
      }
      await apiFetch(`/api/v1/projects/${id}/integrations/${intProvider}`, {
        method: "POST",
        body: JSON.stringify({
          credentials,
          permissions: ["read_only"],
          config: {},
        }),
      });
      setIntToken("");
      setIntNotice(`Saved ${intProvider} connection (encrypted at rest).`);
      await load();
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to save integration.");
    } finally {
      setIntBusy(false);
    }
  }

  function currentInstallCmd(): string {
    const install = onboarding?.snippets?.install;
    if (!install) return "";
    return activeSnippetTab === "python_sdk" ? install.python || "" : install.typescript || "";
  }

  function currentSnippetText(): string {
    const s = onboarding?.snippets;
    if (!s) return "";
    return s[activeSnippetTab] || "";
  }

  async function handleCopyInstall() {
    const cmd = currentInstallCmd();
    if (!cmd) return;
    const ok = await copyText(cmd);
    if (ok) {
      setCopiedInstall(true);
      setTimeout(() => setCopiedInstall(false), 1800);
    }
  }

  async function handleCopySnippet() {
    const txt = currentSnippetText();
    if (!txt) return;
    const ok = await copyText(txt);
    if (ok) {
      setCopiedSnippet(true);
      setTimeout(() => setCopiedSnippet(false), 1800);
    }
  }

  async function addRunbook(e: React.FormEvent) {
    e.preventDefault();
    setPageError(null);
    try {
      await apiFetch(`/api/v1/projects/${id}/runbooks`, {
        method: "POST",
        body: JSON.stringify({ title: rbTitle, content: rbContent }),
      });
      setRbTitle("");
      setRbContent("");
      await load();
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to index runbook.");
    }
  }

  return (
    <AppShell projectId={id}>
      <DashboardPageHeader
        eyebrow="Security & Integrations"
        tone="yellow"
        title="Security,"
        highlight="keys & integrations"
        subtitle="API keys, SDK setup, repository analysis, RAG runbooks, and audit history."
        rightVisual={<PixelCompanion catId="sentinel" state="idle" size={56} showProp={false} />}
      />

      {pageError && (
        <div
          role="alert"
          className="mb-5 flex items-start gap-2 rounded-[10px] border border-[#EB97AB] bg-[#FCE6EB] px-4 py-3 text-xs text-[#6C1630]"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span className="min-w-0 break-words">{pageError}</span>
        </div>
      )}

      {/* Quick Connect: Sentinel SDK Integration (SDK-only) */}
      <FolderSection
        tab="Quick connect · Sentinel SDK"
        tabTone="mint"
        className="mb-6"
        bodyClassName="space-y-4 p-4 sm:p-5"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <div className="font-display text-sm font-semibold text-[#211C1D]">
              Integrate via Sentinel SDK (Python or TypeScript)
            </div>
            <p className="max-w-2xl text-xs text-[#564F51]">
              Sentinel integrates exclusively through the lightweight Python and TypeScript SDKs.
              Your LLM provider keys stay inside your app — Sentinel only receives redacted telemetry
              events authenticated with <code className="font-mono">X-Sentinel-API-Key</code>.
            </p>
          </div>
          <StatusBadge
            status={onboarding?.has_telemetry ? "healthy" : "idle"}
            label={onboarding?.has_telemetry ? "Telemetry live" : "Waiting for first event"}
          />
        </div>

        {/* 3-step onboarding checklist */}
        <div className="grid gap-2.5 sm:grid-cols-3">
          {[
            ["1. Create key", "Generate a scoped snt_... key in Project API keys below and set SENTINEL_API_KEY."],
            ["2. Install SDK", "Install the Python or TypeScript SDK package shown below in your app."],
            ["3. Wrap LLM calls", "Track calls with sentinel.track(...) — metrics, tokens, latency, and errors flow live."],
          ].map(([title, desc]) => (
            <div
              key={title}
              className="rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3 py-2.5 text-xs"
            >
              <div className="font-mono text-[10px] font-semibold uppercase text-[#211C1D]">{title}</div>
              <div className="mt-0.5 text-[11px] text-[#564F51]">{desc}</div>
            </div>
          ))}
        </div>

        {/* SDK Language Tabs */}
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              ["python_sdk", "Python SDK"],
              ["typescript_sdk", "TypeScript SDK"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setActiveSnippetTab(key)}
              className={`rounded-full border px-3 py-1.5 font-mono text-[10px] font-semibold transition ${
                activeSnippetTab === key
                  ? "border-[#211C1D] bg-[#211C1D] text-white"
                  : "border-[#DEDCD6] bg-[#F8FAF7] text-[#564F51] hover:border-[#211C1D]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Install Command */}
        {currentInstallCmd() && (
          <div className="flex flex-wrap items-center gap-2 rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] px-3.5 py-2.5">
            <span className="mono-label text-[10px] uppercase text-[#746D70]">Install:</span>
            <code className="min-w-0 flex-1 break-all rounded-[6px] border border-[#DEDCD6] bg-white px-3 py-1.5 font-mono text-[11px] text-[#211C1D]">
              {currentInstallCmd()}
            </code>
            <button
              type="button"
              onClick={handleCopyInstall}
              className="btn-secondary min-h-[34px] px-3 py-1 text-[10px]"
            >
              {copiedInstall ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
              {copiedInstall ? "Copied" : "Copy"}
            </button>
          </div>
        )}

        <div className="relative rounded-[10px] border border-[#211C1D] bg-[#191618] p-4">
          <button
            type="button"
            onClick={handleCopySnippet}
            className="absolute right-3 top-3 inline-flex items-center gap-1 rounded-full border border-white/25 bg-white/10 px-2.5 py-1 font-mono text-[10px] font-medium text-white transition hover:bg-white/20"
          >
            {copiedSnippet ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
            {copiedSnippet ? "Copied" : "Copy"}
          </button>
          <pre className="overflow-x-auto pr-16 font-mono text-[11px] leading-relaxed text-[#F5F2EA]">
            {currentSnippetText() || "Loading SDK snippets…"}
          </pre>
        </div>

        {/* Deployment & Error Webhook URLs */}
        {onboarding?.snippets?.webhooks && (
          <details className="rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] px-3.5 py-2.5 text-xs">
            <summary className="cursor-pointer font-mono text-[10px] font-semibold uppercase text-[#211C1D]">
              Deployment & error webhooks (GitHub, Vercel, Sentry)
            </summary>
            <div className="mt-2.5 space-y-1.5">
              {Object.entries(onboarding.snippets.webhooks).map(([name, url]) => (
                <div key={name} className="flex flex-wrap items-center gap-2">
                  <span className="w-16 font-mono text-[10px] font-semibold uppercase text-[#211C1D]">{name}</span>
                  <code className="min-w-0 flex-1 break-all font-mono text-[11px] text-[#564F51]">
                    {String(url)}
                  </code>
                </div>
              ))}
            </div>
          </details>
        )}
      </FolderSection>

      {/* Project API keys */}
      <div className="mb-6 grid gap-4 lg:grid-cols-2">
        <FolderSection tab="Project API keys" tabTone="sky" bodyClassName="space-y-3 p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="flex items-center gap-2 text-sm font-medium text-[#211C1D]">
              <KeyRound className="h-4 w-4 text-[#1E78A3]" /> Scoped ingest keys
            </span>
            <TactileButton variant="yellow" size="sm" onClick={createKey}>
              <Plus className="h-3.5 w-3.5" /> New key
            </TactileButton>
          </div>
          {newKeyValue && (
            <div className="rounded-[8px] border border-[#0F8E62] bg-[#E3F6EE] p-2.5 text-xs text-[#0A583D]">
              Copy now (shown once): <code className="break-all font-mono">{newKeyValue}</code>
            </div>
          )}
          <div className="space-y-2 text-xs">
            {keys.map((k) => (
              <div
                key={k.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3 py-2.5"
              >
                <div className="min-w-0">
                  <div className="break-words font-medium text-[#211C1D]">
                    {k.name} · <code className="font-mono text-[#746D70]">{k.key_prefix}…</code>
                  </div>
                  <div className="mt-1">
                    <StatusBadge
                      status={k.revoked_at ? "critical" : "healthy"}
                      label={k.revoked_at ? "Revoked" : "Active"}
                    />
                  </div>
                </div>
                {!k.revoked_at && (
                  <div className="flex gap-1.5">
                    <button
                      className="btn-secondary min-h-[36px] min-w-[36px] px-2.5 py-1.5 text-xs"
                      onClick={() => rotateKey(k.id)}
                      title="Rotate"
                      aria-label={`Rotate ${k.name}`}
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                    </button>
                    <button
                      className="btn-secondary min-h-[36px] min-w-[36px] border-[#EB97AB] px-2.5 py-1.5 text-xs text-[#6C1630]"
                      onClick={() => revokeKey(k.id)}
                      title="Revoke"
                      aria-label={`Revoke ${k.name}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </FolderSection>

        <FolderSection
          tab="Repository analysis (read-only · never reads .env)"
          tabTone="peach"
          bodyClassName="space-y-3 p-4 sm:p-5"
        >
          <div className="flex flex-wrap gap-2.5 sm:flex-nowrap">
            <input
              className="input min-w-0"
              placeholder="GitHub repo URL or local path"
              value={repoUrl}
              onChange={(e) => setRepoUrl(e.target.value)}
            />
            <TactileButton variant="yellow" onClick={analyzeRepo} className="w-full sm:w-auto">
              Analyze
            </TactileButton>
          </div>
          {onboarding?.latest_analysis && (
            <div className="rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] p-3.5 text-xs text-[#564F51]">
              <div className="break-words font-medium text-[#211C1D]">
                {onboarding.latest_analysis.framework} ({onboarding.latest_analysis.language}) ·{" "}
                {onboarding.latest_analysis.deployment_target}
              </div>
              <div className="mt-1 break-words">{onboarding.latest_analysis.summary}</div>
              {Array.isArray(onboarding.latest_analysis.files_scanned) &&
                onboarding.latest_analysis.files_scanned.length > 0 && (
                  <div className="mt-2 font-mono text-[10px] text-[#746D70]">
                    Scanned: {onboarding.latest_analysis.files_scanned.join(", ")}
                  </div>
                )}
            </div>
          )}
        </FolderSection>
      </div>

      {/* External Provider Integrations (encrypted credentials per project) */}
      <FolderSection
        tab="External integrations (encrypted per project)"
        tabTone="sky"
        className="mb-6"
        bodyClassName="space-y-4 p-4 sm:p-5"
      >
        <p className="text-xs text-[#564F51]">
          Store a read-only GitHub token (for private repos) or provider token for Vercel, Sentry, or Langfuse.
          Credentials are encrypted with Fernet and never returned in API responses.
        </p>
        {intNotice && (
          <div className="rounded-[8px] border border-[#0F8E62] bg-[#E3F6EE] px-3 py-2 text-xs text-[#0A583D]">
            {intNotice}
          </div>
        )}
        <form onSubmit={saveIntegration} className="grid gap-2.5 sm:grid-cols-[180px_1fr_auto]">
          <select
            className="input"
            value={intProvider}
            onChange={(e) => setIntProvider(e.target.value)}
          >
            <option value="github">GitHub (private repos)</option>
            <option value="vercel">Vercel</option>
            <option value="sentry">Sentry</option>
            <option value="langfuse">Langfuse</option>
          </select>
          <input
            className="input"
            type="password"
            placeholder="Token / secret (stored encrypted)"
            value={intToken}
            onChange={(e) => setIntToken(e.target.value)}
          />
          <TactileButton variant="dark" type="submit" disabled={intBusy}>
            {intBusy ? "Saving…" : "Save"}
          </TactileButton>
        </form>
        {integrations.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {integrations.map((conn) => (
              <div
                key={conn.id}
                className="inline-flex items-center gap-2 rounded-full border border-[#DEDCD6] bg-[#F8FAF7] px-3 py-1 font-mono text-[11px] text-[#211C1D]"
              >
                <span className="font-semibold uppercase">{conn.provider}</span>
                <StatusBadge status={conn.status === "connected" ? "healthy" : "warning"} label={conn.status} />
              </div>
            ))}
          </div>
        )}
      </FolderSection>

      <FolderSection
        tab="RAG runbooks"
        tabTone="lavender"
        className="mb-6"
        bodyClassName="space-y-3 p-4 sm:p-5"
      >
        <form onSubmit={addRunbook} className="space-y-2.5">
          <input
            className="input"
            required
            placeholder="Runbook title"
            value={rbTitle}
            onChange={(e) => setRbTitle(e.target.value)}
          />
          <textarea
            className="input min-h-[84px]"
            required
            placeholder="Troubleshooting steps, thresholds, fallback instructions..."
            value={rbContent}
            onChange={(e) => setRbContent(e.target.value)}
          />
          <TactileButton variant="dark" size="sm" type="submit">
            Index runbook
          </TactileButton>
        </form>
        <div className="space-y-2 text-xs">
          {runbooks.map((r) => (
            <div
              key={r.id}
              className="rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3.5 py-2.5"
            >
              <div className="break-words font-medium text-[#211C1D]">{r.title}</div>
              <div className="mt-0.5 break-words text-[#564F51]">{r.content_preview}</div>
            </div>
          ))}
        </div>
      </FolderSection>

      <FolderSection tab="Immutable audit history" tabTone="pink" bodyClassName="space-y-1.5 p-4 sm:p-5">
        {auditLogs.map((a) => (
          <div
            key={a.id}
            className="flex flex-wrap justify-between gap-2 rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3.5 py-2 font-mono text-[11px]"
          >
            <span className="break-all font-medium text-[#1E78A3]">{a.action}</span>
            <span className="text-[#746D70]">
              {a.actor_type} · {String(a.created_at || "").slice(0, 19).replace("T", " ")}
            </span>
          </div>
        ))}
      </FolderSection>
    </AppShell>
  );
}
