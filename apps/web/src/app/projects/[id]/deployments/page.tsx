"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { apiFetch, fmtUsd } from "@/lib/api";

export default function DeploymentsPage() {
  const { id } = useParams<{ id: string }>();
  const [deployments, setDeployments] = useState<any[]>([]);
  const [traces, setTraces] = useState<any>({ events: [], spans: [] });
  const [logs, setLogs] = useState<any[]>([]);
  const [version, setVersion] = useState("");
  const [env, setEnv] = useState("production");

  async function load() {
    const [d, t, l] = await Promise.all([
      apiFetch(`/api/v1/projects/${id}/deployments`),
      apiFetch(`/api/v1/projects/${id}/traces?limit=40`),
      apiFetch(`/api/v1/projects/${id}/logs?limit=40`),
    ]);
    setDeployments(d);
    setTraces(t);
    setLogs(l);
  }

  useEffect(() => {
    load();
  }, [id]);

  async function addDeploy(e: React.FormEvent) {
    e.preventDefault();
    if (!version.trim()) return;
    await apiFetch(`/api/v1/projects/${id}/deployments`, {
      method: "POST",
      body: JSON.stringify({ version, environment: env, source: "manual", status: "succeeded" }),
    });
    setVersion("");
    await load();
  }

  return (
    <AppShell projectId={id}>
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-white">Deployments, Traces & Logs</h1>
        <p className="text-sm text-slate-400">Release history correlated with model usage and redacted runtime logs.</p>
      </div>

      <form onSubmit={addDeploy} className="card mb-6 grid gap-3 md:grid-cols-[1fr_200px_auto]">
        <input className="input" placeholder="Release version (e.g. v1.5.0)" value={version} onChange={(e) => setVersion(e.target.value)} />
        <select className="input" value={env} onChange={(e) => setEnv(e.target.value)}>
          <option value="production">production</option>
          <option value="staging">staging</option>
          <option value="development">development</option>
        </select>
        <button className="btn-primary" type="submit">Record deployment</button>
      </form>

      <div className="mb-6 card overflow-x-auto">
        <h2 className="mb-3 text-sm font-semibold text-white">Recent AI Telemetry Events</h2>
        <table className="w-full text-left text-xs">
          <thead className="border-b border-[#222938] text-slate-400">
            <tr>
              <th className="py-2 pr-3">Time</th>
              <th className="py-2 pr-3">Feature</th>
              <th className="py-2 pr-3">Model</th>
              <th className="py-2 pr-3">Tokens</th>
              <th className="py-2 pr-3">Latency</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2">Est. Cost</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#1a202e]">
            {traces.events.map((ev: any) => (
              <tr key={ev.event_id}>
                <td className="py-2 pr-3 text-slate-400">{String(ev.timestamp).slice(11, 19)}</td>
                <td className="py-2 pr-3 text-slate-200">{ev.feature}</td>
                <td className="py-2 pr-3 font-mono text-sky-300">{ev.provider}/{ev.model}</td>
                <td className="py-2 pr-3">{ev.input_tokens}/{ev.output_tokens}</td>
                <td className="py-2 pr-3">{Math.round(ev.latency_ms)}ms</td>
                <td className="py-2 pr-3">
                  <span className={`badge ${ev.status === "ok" ? "bg-emerald-500/15 text-emerald-300" : "bg-rose-500/15 text-rose-300"}`}>
                    {ev.status}
                  </span>
                </td>
                <td className="py-2 font-mono">{fmtUsd(ev.estimated_cost_usd, 6)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card">
          <h2 className="mb-3 text-sm font-semibold text-white">Deployments</h2>
          <div className="space-y-2 text-xs">
            {deployments.map((d) => (
              <div key={d.id} className="flex justify-between rounded bg-[#0b0e14] px-3 py-2">
                <span className="font-medium text-white">{d.version} ({d.environment})</span>
                <span className="text-slate-400">{d.source} · {d.status}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="card">
          <h2 className="mb-3 text-sm font-semibold text-white">Redacted Logs</h2>
          <div className="space-y-2 text-xs">
            {logs.map((l) => (
              <div key={l.log_id} className="rounded bg-[#0b0e14] px-3 py-2 font-mono">
                <span className="mr-2 text-amber-300">[{l.severity}]</span>
                <span className="text-slate-200">{l.message}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
