"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppShell } from "@/components/AppShell";
import { PixelCompanion } from "@/components/PixelCompanion";
import {
  DashboardPageHeader,
  FolderSection,
  MonoLabel,
  SentinelChartTooltip,
  TactileButton,
} from "@/components/ui/SentinelUI";
import { apiFetch, fmtUsd } from "@/lib/api";

export default function CostsPage() {
  const { id } = useParams<{ id: string }>();
  const [summary, setSummary] = useState<any>(null);
  const [anomalies, setAnomalies] = useState<any[]>([]);
  const [provider, setProvider] = useState("openai");
  const [costType, setCostType] = useState("provider_billed");
  const [amount, setAmount] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setError(null);
    try {
      const [s, a] = await Promise.all([
        apiFetch(`/api/v1/projects/${id}/costs/summary?hours=24`),
        apiFetch(`/api/v1/projects/${id}/costs/anomalies`),
      ]);
      setSummary(s);
      setAnomalies(a);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load cost intelligence data.");
    }
  }

  useEffect(() => {
    load();
  }, [id]);

  async function runAnomalyCheck() {
    setError(null);
    try {
      await apiFetch(`/api/v1/projects/${id}/costs/detect-anomalies`, { method: "POST" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run anomaly detection.");
    }
  }

  async function addBilled(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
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
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save billing record.");
    }
  }

  return (
    <AppShell projectId={id}>
      <DashboardPageHeader
        eyebrow="Engine B · Spend Accounting"
        tone="peach"
        title="Cost"
        highlight="intelligence"
        subtitle="Token accounting with versioned price snapshots and explicit reconciliation types."
        rightVisual={<PixelCompanion catId="pixel" state="working" size={56} showProp />}
        actions={
          <TactileButton variant="outline" size="sm" onClick={runAnomalyCheck}>
            Detect anomalies
          </TactileButton>
        }
      />

      {error && (
        <div
          role="alert"
          className="mb-5 rounded-[10px] border border-[#EB97AB] bg-[#FCE6EB] px-4 py-3 text-xs text-[#6C1630]"
        >
          {error}
        </div>
      )}

      {summary && (
        <>
          <div className="mb-3 grid gap-3.5 md:grid-cols-4">
            {[
              {
                label: "Estimated API Cost",
                value: fmtUsd(summary.estimated_api_cost_usd),
                note: "Observed usage × snapshot",
                accent: "#FAE261",
              },
              {
                label: "Provider-Reported Billed",
                value: fmtUsd(summary.provider_reported_billed_usd),
                note: "Reported by provider",
                accent: "#C5E7F5",
              },
              {
                label: "Invoice-Reconciled",
                value: fmtUsd(summary.invoice_reconciled_usd),
                note: "Confirmed statement",
                accent: "#B9E7D5",
              },
              {
                label: "Retry Overhead",
                value: fmtUsd(summary.retry_cost_usd),
                note: `Cost/success: ${fmtUsd(summary.cost_per_successful_op_usd, 5)}`,
                accent: "#F9C9B2",
              },
            ].map((card) => (
              <div key={card.label} className="sentinel-card relative overflow-hidden p-4">
                <span className="absolute inset-x-0 top-0 h-[4px]" style={{ backgroundColor: card.accent }} />
                <div className="mono-label text-[10px] uppercase text-[#746D70]">{card.label}</div>
                <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-[#211C1D]">
                  {card.value}
                </div>
                <div className="mt-1 font-mono text-[11px] text-[#746D70]">{card.note}</div>
              </div>
            ))}
          </div>

          <p className="mb-6 font-mono text-[11px] text-[#746D70]">{summary.disclaimer}</p>

          <div className="mb-6 grid gap-4 lg:grid-cols-2">
            <div className="sentinel-card">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="font-display text-base font-semibold text-[#211C1D]">Spend by Model</h2>
                <MonoLabel tone="sky">usd</MonoLabel>
              </div>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={summary.by_model}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#DEDCD6" />
                    <XAxis dataKey="key" stroke="#746D70" fontSize={11} />
                    <YAxis stroke="#746D70" fontSize={11} />
                    <Tooltip content={<SentinelChartTooltip formatter={(v) => fmtUsd(Number(v), 4)} />} />
                    <Bar dataKey="estimated_cost_usd" fill="#1E78A3" name="Est. USD" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="retry_cost_usd" fill="#C85625" name="Retry USD" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="sentinel-card">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="font-display text-base font-semibold text-[#211C1D]">Spend by Feature</h2>
                <MonoLabel tone="mint">usd</MonoLabel>
              </div>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={summary.by_feature}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#DEDCD6" />
                    <XAxis dataKey="key" stroke="#746D70" fontSize={11} />
                    <YAxis stroke="#746D70" fontSize={11} />
                    <Tooltip content={<SentinelChartTooltip formatter={(v) => fmtUsd(Number(v), 4)} />} />
                    <Bar dataKey="estimated_cost_usd" fill="#0F8E62" name="Est. USD" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </>
      )}

      <FolderSection tab="Cost anomalies" tabTone="pink" className="mb-6" bodyClassName="p-5">
        {anomalies.length === 0 ? (
          <p className="text-xs text-[#746D70]">No anomalies detected yet.</p>
        ) : (
          <div className="space-y-2.5">
            {anomalies.map((a) => (
              <div
                key={a.id}
                className="rounded-[10px] border border-[#EB97AB] bg-[#FCE6EB]/55 p-3.5 text-xs"
              >
                <div className="font-mono font-semibold text-[#6C1630]">
                  {a.dimension}: {a.dimension_value} (+{a.delta_pct}%)
                </div>
                <div className="mt-1 text-[#211C1D]">{a.explanation}</div>
              </div>
            ))}
          </div>
        )}
      </FolderSection>

      <FolderSection tab="Record billing reconciliation" tabTone="yellow" bodyClassName="p-5">
        <form onSubmit={addBilled} className="grid gap-3 md:grid-cols-[1fr_1fr_1fr_auto]">
          <input
            className="input"
            placeholder="Provider (e.g. openai)"
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
          />
          <select className="input" value={costType} onChange={(e) => setCostType(e.target.value)}>
            <option value="provider_billed">Provider-reported billed</option>
            <option value="invoice_reconciled">Invoice-reconciled</option>
          </select>
          <input
            className="input"
            type="number"
            step="0.0001"
            required
            placeholder="Amount USD"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
          />
          <TactileButton variant="yellow" type="submit">
            Record billing
          </TactileButton>
        </form>
      </FolderSection>
    </AppShell>
  );
}
