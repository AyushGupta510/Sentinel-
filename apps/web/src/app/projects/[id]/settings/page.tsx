"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Cat, KeyRound, Plus, RefreshCw, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function SettingsPage() {
  const { id } = useParams<{ id: string }>();
  const [onboarding, setOnboarding] = useState<any>(null);
  const [keys, setKeys] = useState<any[]>([]);
  const [newKeyValue, setNewKeyValue] = useState("");
  const [devices, setDevices] = useState<any[]>([]);
  const [newPairingToken, setNewPairingToken] = useState("");
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [runbooks, setRunbooks] = useState<any[]>([]);
  const [rbTitle, setRbTitle] = useState("");
  const [rbContent, setRbContent] = useState("");
  const [repoUrl, setRepoUrl] = useState("");

  async function load() {
    const [o, k, d, a, r] = await Promise.all([
      apiFetch(`/api/v1/projects/${id}/onboarding`),
      apiFetch(`/api/v1/projects/${id}/api-keys`),
      apiFetch(`/api/v1/desktop/devices`),
      apiFetch(`/api/v1/projects/${id}/audit-logs?limit=25`),
      apiFetch(`/api/v1/projects/${id}/runbooks`),
    ]);
    setOnboarding(o);
    setRepoUrl(o.project?.repo_url || "");
    setKeys(k);
    setDevices(d);
    setAuditLogs(a);
    setRunbooks(r);
  }

  useEffect(() => {
    load();
  }, [id]);

  async function createKey() {
    const res = await apiFetch(`/api/v1/projects/${id}/api-keys`, {
      method: "POST",
      body: JSON.stringify({ name: "sdk-key", scopes: ["ingest"] }),
    });
    setNewKeyValue(res.api_key);
    await load();
  }

  async function rotateKey(keyId: string) {
    const res = await apiFetch(`/api/v1/projects/${id}/api-keys/${keyId}/rotate`, { method: "POST" });
    setNewKeyValue(res.api_key);
    await load();
  }

  async function revokeKey(keyId: string) {
    await apiFetch(`/api/v1/projects/${id}/api-keys/${keyId}`, { method: "DELETE" });
    await load();
  }

  async function pairDesktop() {
    const res = await apiFetch(`/api/v1/desktop/pair`, {
      method: "POST",
      body: JSON.stringify({ device_name: "Sentinel Cat Companion" }),
    });
    setNewPairingToken(res.pairing_token);
    await load();
  }

  async function toggleDevice(dev: any) {
    await apiFetch(`/api/v1/desktop/devices/${dev.id}`, {
      method: "PATCH",
      body: JSON.stringify({ enabled: !dev.enabled }),
    });
    await load();
  }

  async function analyzeRepo() {
    await apiFetch(`/api/v1/projects/${id}/github/analyze`, {
      method: "POST",
      body: JSON.stringify({ repo_url: repoUrl }),
    });
    await load();
  }

  async function addRunbook(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch(`/api/v1/projects/${id}/runbooks`, {
      method: "POST",
      body: JSON.stringify({ title: rbTitle, content: rbContent }),
    });
    setRbTitle("");
    setRbContent("");
    await load();
  }

  return (
    <AppShell projectId={id}>
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-white">Security, Integrations & Companion</h1>
        <p className="text-sm text-slate-400">API keys, repository analysis, RAG runbooks, desktop cat pairing, and audit history.</p>
      </div>

      <div className="mb-6 grid gap-4 lg:grid-cols-2">
        <div className="card space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white"><KeyRound className="h-4 w-4 text-sky-400" /> Project API Keys</h2>
            <button className="btn-primary text-xs" onClick={createKey}><Plus className="h-3.5 w-3.5" /> New key</button>
          </div>
          {newKeyValue && (
            <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-2 text-xs text-emerald-200">
              Copy now (shown once): <code className="break-all font-mono">{newKeyValue}</code>
            </div>
          )}
          <div className="space-y-2 text-xs">
            {keys.map((k) => (
              <div key={k.id} className="flex items-center justify-between rounded bg-[#0b0e14] px-3 py-2">
                <div>
                  <div className="font-medium text-white">{k.name} · <code>{k.key_prefix}…</code></div>
                  <div className="text-slate-500">{k.revoked_at ? "Revoked" : "Active"}</div>
                </div>
                {!k.revoked_at && (
                  <div className="flex gap-1.5">
                    <button className="btn-secondary px-2 py-1 text-xs" onClick={() => rotateKey(k.id)} title="Rotate"><RefreshCw className="h-3 w-3" /></button>
                    <button className="btn-secondary px-2 py-1 text-xs text-rose-300" onClick={() => revokeKey(k.id)} title="Revoke"><Trash2 className="h-3 w-3" /></button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="card space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white"><Cat className="h-4 w-4 text-emerald-400" /> Desktop Cat Companion</h2>
            <button className="btn-primary text-xs" onClick={pairDesktop}>Pair device</button>
          </div>
          {newPairingToken && (
            <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 p-2 text-xs text-sky-200">
              Set <code>SENTINEL_DEVICE_TOKEN</code>: <code className="break-all font-mono">{newPairingToken}</code>
            </div>
          )}
          <div className="space-y-2 text-xs">
            {devices.map((d) => (
              <div key={d.id} className="flex items-center justify-between rounded bg-[#0b0e14] px-3 py-2">
                <span className="text-white">{d.device_name}</span>
                <button className="btn-secondary text-xs" onClick={() => toggleDevice(d)}>
                  {d.enabled ? "Disable" : "Enable"}
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="mb-6 card space-y-3">
        <h2 className="text-sm font-semibold text-white">Repository Analysis (Read-Only, never reads .env)</h2>
        <div className="flex gap-2">
          <input className="input" placeholder="GitHub repo URL or local path" value={repoUrl} onChange={(e) => setRepoUrl(e.target.value)} />
          <button className="btn-primary shrink-0" onClick={analyzeRepo}>Analyze</button>
        </div>
        {onboarding?.latest_analysis && (
          <div className="rounded-lg bg-[#0b0e14] p-3 text-xs text-slate-300">
            <div className="font-medium text-white">{onboarding.latest_analysis.framework} ({onboarding.latest_analysis.language}) · {onboarding.latest_analysis.deployment_target}</div>
            <div className="mt-1">{onboarding.latest_analysis.summary}</div>
          </div>
        )}
      </div>

      <div className="mb-6 card space-y-3">
        <h2 className="text-sm font-semibold text-white">RAG Runbooks</h2>
        <form onSubmit={addRunbook} className="space-y-2">
          <input className="input" required placeholder="Runbook title" value={rbTitle} onChange={(e) => setRbTitle(e.target.value)} />
          <textarea className="input min-h-[80px]" required placeholder="Troubleshooting steps, thresholds, fallback instructions..." value={rbContent} onChange={(e) => setRbContent(e.target.value)} />
          <button className="btn-primary text-xs" type="submit">Index runbook</button>
        </form>
        <div className="space-y-1.5 text-xs">
          {runbooks.map((r) => (
            <div key={r.id} className="rounded bg-[#0b0e14] px-3 py-2">
              <div className="font-medium text-white">{r.title}</div>
              <div className="text-slate-400">{r.content_preview}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="card">
        <h2 className="mb-3 text-sm font-semibold text-white">Immutable Audit History</h2>
        <div className="space-y-1.5 text-xs">
          {auditLogs.map((a) => (
            <div key={a.id} className="flex justify-between rounded bg-[#0b0e14] px-3 py-1.5 font-mono">
              <span className="text-sky-300">{a.action}</span>
              <span className="text-slate-400">{a.actor_type} · {a.created_at.slice(0, 19).replace("T", " ")}</span>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
