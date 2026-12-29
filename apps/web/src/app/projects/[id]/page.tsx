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
import { apiFetch, fmtPct, fmtUsd } from "@/lib/api";

export default function ProjectOverviewPage() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<any>(null);
  const [hours, setHours] = useState(24);

  useEffect(() => {
    apiFetch(`/api/v1/projects/${id}/overview?hours=${hours}`)
      .then(setData)
      .catch(() => setData(null));
  }, [id, hours]);

  const badgeStyles: Record<string, string> = {
    healthy: "bg-emerald-500/15 text-emerald-300",
    warning: "bg-amber-500/15 text-amber-300",
    critical: "bg-rose-500/15 text-rose-300",
    idle: "bg-slate-500/15 text-slate-300",
  };

  return (
    <AppShell projectId={id}>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-white">Project Health</h1>
          <p className="text-sm text-slate-400">Live reliability, latency, usage, and Sentinel’s five core answers.</p>
        </div>
        <div className="flex items-center gap-2">
          {data && (
            <span className={`badge uppercase ${badgeStyles[data.health_status] || badgeStyles.idle}`}>
              {data.health_status}
            </span>
          )}
          <select className="input w-auto" value={hours} onChange={(e) => setHours(Number(e.target.value))}>
            <option value={1}>Last 1h</option>
            <option value={24}>Last 24h</option>
            <option value={168}>Last 7d</option>
          </select>
        </div>
      </div>

      {data && (
        <>
          <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <div className="card">
              <div className="text-xs text-slate-400">Error Rate</div>
              <div className="mt-1 text-2xl font-semibold text-white">{fmtPct(data.summary.error_rate)}</div>
              <div className="text-xs text-slate-500">{data.summary.error_count} / {data.summary.request_count} reqs</div>
            </div>
            <div className="card">
              <div className="text-xs text-slate-400">p95 Latency</div>
              <div className="mt-1 text-2xl font-semibold text-white">{Math.round(data.summary.latency_p95_ms)}ms</div>
              <div className="text-xs text-slate-500">p50: {Math.round(data.summary.latency_p50_ms)}ms</div>
            </div>
            <div className="card">
              <div className="text-xs text-slate-400">Open Incidents</div>
              <div className="mt-1 text-2xl font-semibold text-white">{data.open_incident_count}</div>
              <div className="text-xs text-slate-500">Timeout rate: {fmtPct(data.summary.timeout_rate)}</div>
            </div>
            <div className="card">
              <div className="text-xs text-slate-400">Retry Rate</div>
              <div className="mt-1 text-2xl font-semibold text-white">{fmtPct(data.summary.retry_rate)}</div>
              <div className="text-xs text-slate-500">{data.summary.retry_count} total retries</div>
            </div>
            <div className="card">
              <div className="text-xs text-slate-400">Estimated API Spend</div>
              <div className="mt-1 text-2xl font-semibold text-white">{fmtUsd(data.summary.estimated_cost_usd)}</div>
              <div className="text-xs text-slate-500">{data.summary.input_tokens + data.summary.output_tokens} tokens</div>
            </div>
          </div>

          <div className="mb-6 grid gap-4 lg:grid-cols-2">
            <div className="card">
              <h2 className="mb-4 text-sm font-medium text-slate-200">Latency Trend (p50 / p95 ms)</h2>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data.timeseries}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e2534" />
                    <XAxis dataKey="timestamp" tickFormatter={(v) => v.slice(11, 16)} stroke="#64748b" fontSize={11} />
                    <YAxis stroke="#64748b" fontSize={11} />
                    <Tooltip contentStyle={{ background: "#0f141e", border: "1px solid #263042" }} />
                    <Area type="monotone" dataKey="latency_p95_ms" stroke="#f59e0b" fill="#f59e0b22" name="p95 ms" />
                    <Area type="monotone" dataKey="latency_p50_ms" stroke="#38bdf8" fill="#38bdf822" name="p50 ms" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="card">
              <h2 className="mb-4 text-sm font-medium text-slate-200">Requests & Errors</h2>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.timeseries}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e2534" />
                    <XAxis dataKey="timestamp" tickFormatter={(v) => v.slice(11, 16)} stroke="#64748b" fontSize={11} />
                    <YAxis stroke="#64748b" fontSize={11} />
                    <Tooltip contentStyle={{ background: "#0f141e", border: "1px solid #263042" }} />
                    <Bar dataKey="requests" fill="#38bdf8" name="Requests" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="errors" fill="#ef4444" name="Errors" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="card mb-6">
            <h2 className="mb-4 text-sm font-semibold text-white">Sentinel’s Five Questions</h2>
            <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-5">
              {[
                ["1. Is it healthy?", data.five_questions.is_healthy],
                ["2. What’s going wrong?", data.five_questions.what_is_wrong],
                ["3. Why is it happening?", data.five_questions.why_happening],
                ["4. What should you do?", data.five_questions.what_should_do],
                ["5. Did the fix work?", data.five_questions.did_fix_work],
              ].map(([q, a]) => (
                <div key={q} className="rounded-lg border border-[#222938] bg-[#0b0e14] p-3">
                  <div className="mb-1 text-xs font-medium text-sky-400">{q}</div>
                  <div className="text-xs leading-relaxed text-slate-300">{a}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="card">
            <h2 className="mb-3 text-sm font-semibold text-white">Recent Deployments</h2>
            {data.recent_deployments.length === 0 ? (
              <p className="text-xs text-slate-400">No deployments recorded yet.</p>
            ) : (
              <div className="divide-y divide-[#222938]">
                {data.recent_deployments.map((d: any) => (
                  <div key={d.id} className="flex items-center justify-between py-2 text-xs">
                    <span className="font-medium text-slate-200">{d.version || "release"} · {d.environment}</span>
                    <span className="text-slate-400">{d.source} · {d.status} · {d.deployed_at.slice(0, 19).replace("T", " ")}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </AppShell>
  );
}
