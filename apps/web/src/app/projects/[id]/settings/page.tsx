"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { KeyRound, Plus, RefreshCw, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { PixelCompanion } from "@/components/PixelCompanion";
import {
  DashboardPageHeader,
  FolderSection,
  StatusBadge,
  TactileButton,
} from "@/components/ui/SentinelUI";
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
    const res = await apiFetch(`/api/v1/projects/${id}/api-keys/${keyId}/rotate`, {
      method: "POST",
    });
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
      <DashboardPageHeader
        eyebrow="Security & Integrations"
        tone="yellow"
        title="Security,"
        highlight="keys & companion"
        subtitle="API keys, repository analysis, RAG runbooks, desktop cat pairing, and audit history."
        rightVisual={<PixelCompanion catId="sentinel" state="idle" size={56} showProp={false} />}
      />

      <div className="mb-6 grid gap-4 lg:grid-cols-2">
        <FolderSection tab="Project API keys" tabTone="sky" bodyClassName="space-y-3 p-5">
          <div className="flex items-center justify-between">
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
                className="flex items-center justify-between rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3 py-2.5"
              >
                <div>
                  <div className="font-medium text-[#211C1D]">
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
                      className="btn-secondary px-2.5 py-1.5 text-xs"
                      onClick={() => rotateKey(k.id)}
                      title="Rotate"
                    >
                      <RefreshCw className="h-3 w-3" />
                    </button>
                    <button
                      className="btn-secondary border-[#EB97AB] px-2.5 py-1.5 text-xs text-[#6C1630]"
                      onClick={() => revokeKey(k.id)}
                      title="Revoke"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </FolderSection>

        <FolderSection tab="Desktop cat companion" tabTone="mint" bodyClassName="space-y-3 p-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <PixelCompanion catId="luna" state="success" size={44} showProp={false} />
              <span className="text-sm font-medium text-[#211C1D]">PySide6 paired devices</span>
            </div>
            <TactileButton variant="dark" size="sm" onClick={pairDesktop}>
              Pair device
            </TactileButton>
          </div>
          {newPairingToken && (
            <div className="rounded-[8px] border border-[#1E78A3] bg-[#E8F6FC] p-2.5 text-xs text-[#0D415A]">
              Set <code>SENTINEL_DEVICE_TOKEN</code>:{" "}
              <code className="break-all font-mono">{newPairingToken}</code>
            </div>
          )}
          <div className="space-y-2 text-xs">
            {devices.map((d) => (
              <div
                key={d.id}
                className="flex items-center justify-between rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3 py-2.5"
              >
                <span className="font-medium text-[#211C1D]">{d.device_name}</span>
                <button className="btn-secondary px-3 py-1 text-[11px]" onClick={() => toggleDevice(d)}>
                  {d.enabled ? "Disable" : "Enable"}
                </button>
              </div>
            ))}
          </div>
        </FolderSection>
      </div>

      <FolderSection
        tab="Repository analysis (read-only · never reads .env)"
        tabTone="peach"
        className="mb-6"
        bodyClassName="space-y-3 p-5"
      >
        <div className="flex flex-wrap gap-2.5 sm:flex-nowrap">
          <input
            className="input"
            placeholder="GitHub repo URL or local path"
            value={repoUrl}
            onChange={(e) => setRepoUrl(e.target.value)}
          />
          <TactileButton variant="yellow" onClick={analyzeRepo}>
            Analyze
          </TactileButton>
        </div>
        {onboarding?.latest_analysis && (
          <div className="rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] p-3.5 text-xs text-[#564F51]">
            <div className="font-medium text-[#211C1D]">
              {onboarding.latest_analysis.framework} ({onboarding.latest_analysis.language}) ·{" "}
              {onboarding.latest_analysis.deployment_target}
            </div>
            <div className="mt-1">{onboarding.latest_analysis.summary}</div>
          </div>
        )}
      </FolderSection>

      <FolderSection tab="RAG runbooks" tabTone="lavender" className="mb-6" bodyClassName="space-y-3 p-5">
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
              <div className="font-medium text-[#211C1D]">{r.title}</div>
              <div className="mt-0.5 text-[#564F51]">{r.content_preview}</div>
            </div>
          ))}
        </div>
      </FolderSection>

      <FolderSection tab="Immutable audit history" tabTone="pink" bodyClassName="space-y-1.5 p-5">
        {auditLogs.map((a) => (
          <div
            key={a.id}
            className="flex flex-wrap justify-between gap-2 rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3.5 py-2 font-mono text-[11px]"
          >
            <span className="font-medium text-[#1E78A3]">{a.action}</span>
            <span className="text-[#746D70]">
              {a.actor_type} · {a.created_at.slice(0, 19).replace("T", " ")}
            </span>
          </div>
        ))}
      </FolderSection>
    </AppShell>
  );
}
