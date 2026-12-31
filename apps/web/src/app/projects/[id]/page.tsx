"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { PixelCompanion } from "@/components/PixelCompanion";
import {
  DashboardPageHeader,
  FolderSection,
  MonoLabel,
  SentinelChartTooltip,
  StatusBadge,
} from "@/components/ui/SentinelUI";
import { apiFetch, fmtPct, fmtUsd } from "@/lib/api";

export default function ProjectOverviewPage() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<any>(null);
  const [hours, setHours] = useState(24);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setError(null);
    apiFetch(`/api/v1/projects/${id}/overview?hours=${hours}`)
      .then(setData)
      .catch((err) => {
        setData(null);
        setError(err instanceof Error ? err.message : "Failed to load project overview.");
      });
  }, [id, hours]);

  return (
    <AppShell projectId={id}>
      <DashboardPageHeader
        eyebrow="Engine A · Reliability"
        tone="mint"
        title="Project"
        highlight="health"
        subtitle="Live reliability, latency, usage, and Sentinel’s five core answers."
        rightVisual={
          <PixelCompanion
            catId="sentinel"
            systemState={data?.health_status || "monitoring"}
            size={56}
            showProp
          />
        }
        actions={
          <div className="flex items-center gap-2.5">
            {data && <StatusBadge status={data.health_status} pulse />}
            <select
              className="input w-auto rounded-full py-1.5 font-mono text-xs"
              value={hours}
              onChange={(e) => setHours(Number(e.target.value))}
            >
              <option value={1}>Last 1h</option>
              <option value={24}>Last 24h</option>
              <option value={168}>Last 7d</option>
            </select>
          </div>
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

      {data && (
        <>
          <div className="mb-6 grid gap-3.5 sm:grid-cols-2 lg:grid-cols-5">
            {[
              {
                label: "Error Rate",
                value: fmtPct(data.summary.error_rate),
                sub: `${data.summary.error_count} / ${data.summary.request_count} reqs`,
                accent: "#F2A8B8",
              },
              {
                label: "p95 Latency",
                value: `${Math.round(data.summary.latency_p95_ms)}ms`,
                sub: `p50: ${Math.round(data.summary.latency_p50_ms)}ms`,
                accent: "#C5E7F5",
              },
              {
                label: "Open Incidents",
                value: data.open_incident_count,
                sub: `Timeout rate: ${fmtPct(data.summary.timeout_rate)}`,
                accent: "#F9C9B2",
              },
              {
                label: "Retry Rate",
                value: fmtPct(data.summary.retry_rate),
                sub: `${data.summary.retry_count} total retries`,
                accent: "#FAE261",
              },
              {
                label: "Estimated Spend",
                value: fmtUsd(data.summary.estimated_cost_usd),
                sub: `${data.summary.input_tokens + data.summary.output_tokens} tokens`,
                accent: "#B9E7D5",
              },
            ].map((kpi) => (
              <div
                key={kpi.label}
                className="sentinel-card relative overflow-hidden p-4 hover:border-[#211C1D]/45"
              >
                <span
                  className="absolute inset-x-0 top-0 h-[4px]"
                  style={{ backgroundColor: kpi.accent }}
                />
                <div className="mono-label text-[10px] uppercase text-[#746D70]">{kpi.label}</div>
                <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-[#211C1D]">
                  {kpi.value}
                </div>
                <div className="mt-1 font-mono text-[11px] text-[#746D70]">{kpi.sub}</div>
              </div>
            ))}
          </div>

          <div className="mb-6 grid gap-4 lg:grid-cols-2">
            <div className="sentinel-card">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="font-display text-base font-semibold text-[#211C1D]">
                  Latency Trend (p50 / p95 ms)
                </h2>
                <MonoLabel tone="sky">timeseries</MonoLabel>
              </div>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data.timeseries}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#DEDCD6" />
                    <XAxis
                      dataKey="timestamp"
                      tickFormatter={(v) => v.slice(11, 16)}
                      stroke="#746D70"
                      fontSize={11}
                    />
                    <YAxis stroke="#746D70" fontSize={11} />
                    <Tooltip content={<SentinelChartTooltip />} />
                    <Area
                      type="monotone"
                      dataKey="latency_p95_ms"
                      stroke="#C85625"
                      strokeWidth={2}
                      fill="#F9C9B2"
                      fillOpacity={0.35}
                      name="p95 ms"
                    />
                    <Area
                      type="monotone"
                      dataKey="latency_p50_ms"
                      stroke="#1E78A3"
                      strokeWidth={2}
                      fill="#C5E7F5"
                      fillOpacity={0.4}
                      name="p50 ms"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="sentinel-card">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="font-display text-base font-semibold text-[#211C1D]">
                  Requests & Errors
                </h2>
                <MonoLabel tone="pink">volume</MonoLabel>
              </div>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.timeseries}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#DEDCD6" />
                    <XAxis
                      dataKey="timestamp"
                      tickFormatter={(v) => v.slice(11, 16)}
                      stroke="#746D70"
                      fontSize={11}
                    />
                    <YAxis stroke="#746D70" fontSize={11} />
                    <Tooltip content={<SentinelChartTooltip />} />
                    <Bar dataKey="requests" fill="#0F8E62" name="Requests" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="errors" fill="#CA4468" name="Errors" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <FolderSection
            tab="Sentinel’s five questions"
            tabTone="yellow"
            className="mb-6"
            bodyClassName="overflow-hidden"
          >
            <div className="grid gap-px bg-[#DEDCD6] md:grid-cols-2 lg:grid-cols-5">
              {[
                ["01 · Is it healthy?", data.five_questions.is_healthy, "#E3F6EE"],
                ["02 · What’s wrong?", data.five_questions.what_is_wrong, "#FCE6EB"],
                ["03 · Why happening?", data.five_questions.why_happening, "#FDF3B6"],
                ["04 · What to do?", data.five_questions.what_should_do, "#E8F6FC"],
                ["05 · Did fix work?", data.five_questions.did_fix_work, "#F1ECFE"],
              ].map(([q, a, bg]) => (
                <div key={q} className="bg-white p-4">
                  <div
                    className="mb-2 inline-block rounded-full border border-[#DEDCD6] px-2.5 py-0.5 font-mono text-[10px] font-medium text-[#211C1D]"
                    style={{ backgroundColor: bg }}
                  >
                    {q}
                  </div>
                  <div className="text-xs leading-relaxed text-[#564F51]">{a}</div>
                </div>
              ))}
            </div>
          </FolderSection>

          <FolderSection tab="Recent deployments" tabTone="lavender" bodyClassName="p-5">
            {data.recent_deployments.length === 0 ? (
              <p className="text-xs text-[#746D70]">No deployments recorded yet.</p>
            ) : (
              <div className="divide-y divide-[#DEDCD6]">
                {data.recent_deployments.map((d: any) => (
                  <div key={d.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs">
                    <span className="font-medium text-[#211C1D]">
                      {d.version || "release"} ·{" "}
                      <span className="font-mono text-[#746D70]">{d.environment}</span>
                    </span>
                    <div className="flex items-center gap-2 font-mono text-[11px] text-[#746D70]">
                      <StatusBadge status={d.status} />
                      <span>{d.source}</span>
                      <span>{d.deployed_at.slice(0, 19).replace("T", " ")}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </FolderSection>
        </>
      )}
    </AppShell>
  );
}
