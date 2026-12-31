"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PixelCompanion } from "@/components/PixelCompanion";
import {
  DashboardPageHeader,
  FolderSection,
  StatusBadge,
  TactileButton,
} from "@/components/ui/SentinelUI";
import { apiFetch, fmtUsd } from "@/lib/api";

export default function DeploymentsPage() {
  const { id } = useParams<{ id: string }>();
  const [deployments, setDeployments] = useState<any[]>([]);
  const [traces, setTraces] = useState<any>({ events: [], spans: [] });
  const [logs, setLogs] = useState<any[]>([]);
  const [version, setVersion] = useState("");
  const [env, setEnv] = useState("production");
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setError(null);
    try {
      const [d, t, l] = await Promise.all([
        apiFetch(`/api/v1/projects/${id}/deployments`),
        apiFetch(`/api/v1/projects/${id}/traces?limit=40`),
        apiFetch(`/api/v1/projects/${id}/logs?limit=40`),
      ]);
      setDeployments(d);
      setTraces(t);
      setLogs(l);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load deployments and traces.");
    }
  }

  useEffect(() => {
    load();
  }, [id]);

  async function addDeploy(e: React.FormEvent) {
    e.preventDefault();
    if (!version.trim()) return;
    setError(null);
    try {
      await apiFetch(`/api/v1/projects/${id}/deployments`, {
        method: "POST",
        body: JSON.stringify({ version, environment: env, source: "manual", status: "succeeded" }),
      });
      setVersion("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record deployment.");
    }
  }

  return (
    <AppShell projectId={id}>
      <DashboardPageHeader
        eyebrow="Observability · Releases & Traces"
        tone="lavender"
        title="Deployments,"
        highlight="traces & logs"
        subtitle="Release history correlated with model usage and redacted runtime logs."
        rightVisual={<PixelCompanion catId="luna" state="monitoring" size={56} showProp />}
      />

      {error && (
        <div
          role="alert"
          className="mb-5 rounded-[10px] border border-[#EB97AB] bg-[#FCE6EB] px-4 py-3 text-xs text-[#6C1630]"
        >
          {error}
        </div>
      )}

      <FolderSection tab="Record deployment" tabTone="yellow" className="mb-6" bodyClassName="p-5">
        <form onSubmit={addDeploy} className="grid gap-3 md:grid-cols-[1fr_200px_auto]">
          <input
            className="input"
            placeholder="Release version (e.g. v1.5.0)"
            value={version}
            onChange={(e) => setVersion(e.target.value)}
          />
          <select className="input" value={env} onChange={(e) => setEnv(e.target.value)}>
            <option value="production">production</option>
            <option value="staging">staging</option>
            <option value="development">development</option>
          </select>
          <TactileButton variant="yellow" type="submit">
            Record deployment
          </TactileButton>
        </form>
      </FolderSection>

      <FolderSection
        tab="Recent AI telemetry events"
        tabTone="mint"
        className="mb-6"
        bodyClassName="overflow-x-auto p-5"
      >
        <table className="w-full text-left text-xs">
          <thead className="border-b border-[#DEDCD6] font-mono text-[10px] uppercase tracking-wider text-[#746D70]">
            <tr>
              <th className="py-2.5 pr-3">Time</th>
              <th className="py-2.5 pr-3">Feature</th>
              <th className="py-2.5 pr-3">Model</th>
              <th className="py-2.5 pr-3">Tokens</th>
              <th className="py-2.5 pr-3">Latency</th>
              <th className="py-2.5 pr-3">Status</th>
              <th className="py-2.5">Est. Cost</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#DEDCD6]">
            {traces.events.map((ev: any) => (
              <tr key={ev.event_id} className="hover:bg-[#F8FAF7]">
                <td className="py-2.5 pr-3 font-mono text-[#746D70]">
                  {String(ev.timestamp).slice(11, 19)}
                </td>
                <td className="py-2.5 pr-3 font-medium text-[#211C1D]">{ev.feature}</td>
                <td className="py-2.5 pr-3 font-mono text-[#1E78A3]">
                  {ev.provider}/{ev.model}
                </td>
                <td className="py-2.5 pr-3 font-mono">
                  {ev.input_tokens}/{ev.output_tokens}
                </td>
                <td className="py-2.5 pr-3 font-mono">{Math.round(ev.latency_ms)}ms</td>
                <td className="py-2.5 pr-3">
                  <StatusBadge status={ev.status === "ok" ? "ok" : "error"} label={ev.status} />
                </td>
                <td className="py-2.5 font-mono">{fmtUsd(ev.estimated_cost_usd, 6)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </FolderSection>

      <div className="grid gap-4 lg:grid-cols-2">
        <FolderSection tab="Deployments" tabTone="sky" bodyClassName="space-y-2 p-5">
          {deployments.map((d) => (
            <div
              key={d.id}
              className="flex items-center justify-between rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3.5 py-2.5 text-xs"
            >
              <span className="font-medium text-[#211C1D]">
                {d.version}{" "}
                <span className="font-mono text-[#746D70]">({d.environment})</span>
              </span>
              <span className="font-mono text-[11px] text-[#746D70]">
                {d.source} · {d.status}
              </span>
            </div>
          ))}
          {deployments.length === 0 && (
            <p className="text-xs text-[#746D70]">No deployments recorded yet.</p>
          )}
        </FolderSection>

        <FolderSection tab="Redacted logs" tabTone="peach" bodyClassName="p-4">
          <div className="max-h-72 space-y-2 overflow-y-auto rounded-[10px] border border-[#211C1D] bg-[#211C1D] p-3.5 font-mono text-[11px] text-[#F8FAF7]">
            {logs.map((l) => (
              <div key={l.log_id} className="leading-relaxed">
                <span className="mr-2 text-[#FAE261]">[{l.severity}]</span>
                <span className="text-[#F8FAF7]">{l.message}</span>
              </div>
            ))}
            {logs.length === 0 && (
              <div className="text-[#A59EA0]">Awaiting redacted runtime logs…</div>
            )}
          </div>
        </FolderSection>
      </div>
    </AppShell>
  );
}
