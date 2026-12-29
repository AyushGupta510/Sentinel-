"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppShell } from "@/components/AppShell";
import { apiFetch, fmtUsd } from "@/lib/api";

export default function CostsPage() {
  const { id } = useParams<{ id: string }>();
  const [summary, setSummary] = useState<any>(null);
  const [anomalies, setAnomalies] = useState<any[]>([]);
  const [provider, setProvider] = useState("openai");
  const [costType, setCostType] = useState("provider_billed");
  const [amount, setAmount] = useState("");

  async function load() {
    const [s, a] = await Promise.all([
      apiFetch(`/api/v1/projects/${id}/costs/summary?hours=24`),
      apiFetch(`/api/v1/projects/${id}/costs/anomalies`),
    ]);
    setSummary(s);
    setAnomalies(a);
  }

  useEffect(() => {
    load();
  }, [id]);

  async function runAnomalyCheck() {
    await apiFetch(`/api/v1/projects/${id}/costs/detect-anomalies`, { method: "POST" });
    await load();
  }

  async function addBilled(e: React.FormEvent) {
    e.preventDefault();
    const now = new Date();
    const start = new Date(now.getTime() - 24 * 3600 * 1000);
    await apiFetch(`/api/v1/projects/${id}/costs/billed-records`, {
      method: "POST",
      body: JSON.stringify({
        provider,
        cost_type: costType,
        amount_usd: Number(amount),
        period_start: start.toISOString(),
        period_end: now.toISOString(),
      }),
    });
    setAmount("");
    await load();
  }

  return (
    <AppShell projectId={id}>
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white">Cost Intelligence</h1>
          <p className="text-sm text-slate-400">Token accounting with versioned price snapshots and explicit reconciliation types.</p>
        </div>
        <button className="btn-secondary" onClick={runAnomalyCheck}>Detect anomalies</button>
      </div>

      {summary && (
        <>
          <div className="mb-4 grid gap-4 md:grid-cols-4">
            <div className="card">
              <div className="text-xs text-slate-400">Estimated API Cost</div>
              <div className="mt-1 text-2xl font-semibold text-white">{fmtUsd(summary.estimated_api_cost_usd)}</div>
              <div className="text-[11px] text-amber-300">Observed usage × snapshot</div>
            </div>
            <div className="card">
              <div className="text-xs text-slate-400">Provider-Reported Billed</div>
              <div className="mt-1 text-2xl font-semibold text-white">{fmtUsd(summary.provider_reported_billed_usd)}</div>
              <div className="text-[11px] text-sky-300">Reported by provider</div>
            </div>
            <div className="card">
              <div className="text-xs text-slate-400">Invoice-Reconciled</div>
              <div className="mt-1 text-2xl font-semibold text-white">{fmtUsd(summary.invoice_reconciled_usd)}</div>
              <div className="text-[11px] text-emerald-300">Confirmed statement</div>
            </div>
            <div className="card">
              <div className="text-xs text-slate-400">Retry Overhead</div>
              <div className="mt-1 text-2xl font-semibold text-white">{fmtUsd(summary.retry_cost_usd)}</div>
              <div className="text-[11px] text-slate-400">Cost/success: {fmtUsd(summary.cost_per_successful_op_usd, 5)}</div>
            </div>
          </div>

          <p className="mb-6 text-xs text-slate-500">{summary.disclaimer}</p>

          <div className="mb-6 grid gap-4 lg:grid-cols-2">
            <div className="card">
              <h2 className="mb-3 text-sm font-medium text-white">Spend by Model</h2>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={summary.by_model}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e2534" />
                    <XAxis dataKey="key" stroke="#64748b" fontSize={11} />
                    <YAxis stroke="#64748b" fontSize={11} />
                    <Tooltip contentStyle={{ background: "#0f141e", border: "1px solid #263042" }} />
                    <Bar dataKey="estimated_cost_usd" fill="#38bdf8" name="Est. USD" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="retry_cost_usd" fill="#f59e0b" name="Retry USD" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="card">
              <h2 className="mb-3 text-sm font-medium text-white">Spend by Feature</h2>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={summary.by_feature}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e2534" />
                    <XAxis dataKey="key" stroke="#64748b" fontSize={11} />
                    <YAxis stroke="#64748b" fontSize={11} />
                    <Tooltip contentStyle={{ background: "#0f141e", border: "1px solid #263042" }} />
                    <Bar dataKey="estimated_cost_usd" fill="#10b981" name="Est. USD" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </>
      )}

      <div className="mb-6 card">
        <h2 className="mb-3 text-sm font-semibold text-white">Cost Anomalies</h2>
        {anomalies.length === 0 ? (
          <p className="text-xs text-slate-400">No anomalies detected yet.</p>
        ) : (
          <div className="space-y-2">
            {anomalies.map((a) => (
              <div key={a.id} className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-xs">
                <div className="font-medium text-amber-300">
                  {a.dimension}: {a.dimension_value} (+{a.delta_pct}%)
                </div>
                <div className="mt-0.5 text-slate-300">{a.explanation}</div>
              </div>
            ))}
          </div>
        )}
      </div>

      <form onSubmit={addBilled} className="card grid gap-3 md:grid-cols-[1fr_1fr_1fr_auto]">
        <input className="input" placeholder="Provider (e.g. openai)" value={provider} onChange={(e) => setProvider(e.target.value)} />
        <select className="input" value={costType} onChange={(e) => setCostType(e.target.value)}>
          <option value="provider_billed">Provider-reported billed</option>
          <option value="invoice_reconciled">Invoice-reconciled</option>
        </select>
        <input className="input" type="number" step="0.0001" required placeholder="Amount USD" value={amount} onChange={(e) => setAmount(e.target.value)} />
        <button className="btn-primary" type="submit">Record billing</button>
      </form>
    </AppShell>
  );
}
