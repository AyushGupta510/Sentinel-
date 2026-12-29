"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { apiFetch, fmtPct, fmtUsd } from "@/lib/api";

export default function ModelAdvisorPage() {
  const { id } = useParams<{ id: string }>();
  const [runs, setRuns] = useState<any[]>([]);
  const [workloads, setWorkloads] = useState<any[]>([]);
  const [name, setName] = useState("Customer Support Workload");
  const [taskType, setTaskType] = useState("customer_support");
  const [maxLatency, setMaxLatency] = useState(2000);
  const [qualityThreshold, setQualityThreshold] = useState(0.8);
  const [priority, setPriority] = useState("balanced");
  const [running, setRunning] = useState(false);

  async function load() {
    const [w, r] = await Promise.all([
      apiFetch(`/api/v1/projects/${id}/workloads`),
      apiFetch(`/api/v1/projects/${id}/eval-runs`),
    ]);
    setWorkloads(w);
    setRuns(r);
  }

  useEffect(() => {
    load();
  }, [id]);

  async function createAndEvaluate(e: React.FormEvent) {
    e.preventDefault();
    setRunning(true);
    try {
      const wp = await apiFetch(`/api/v1/projects/${id}/workloads`, {
        method: "POST",
        body: JSON.stringify({
          name,
          task_type: taskType,
          required_capabilities: ["structured_output", "tool_calling"],
          max_latency_ms: Number(maxLatency),
          quality_threshold: Number(qualityThreshold),
          budget_priority: priority,
        }),
      });
      await apiFetch(`/api/v1/projects/${id}/eval-runs`, {
        method: "POST",
        body: JSON.stringify({ workload_profile_id: wp.id }),
      });
      await load();
    } finally {
      setRunning(false);
    }
  }

  async function decide(recId: string, decision: string) {
    await apiFetch(`/api/v1/projects/${id}/recommendations/${recId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    });
    await load();
  }

  async function compareStaging(recId: string) {
    await apiFetch(`/api/v1/projects/${id}/recommendations/${recId}/compare-staging`, { method: "POST" });
    await load();
  }

  const latest = runs[0];

  return (
    <AppShell projectId={id}>
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-white">Model Advisor</h1>
        <p className="text-sm text-slate-400">
          Evidence-backed model alternatives ranked by quality, latency, reliability, and Cost per Successful Task.
        </p>
      </div>

      <form onSubmit={createAndEvaluate} className="card mb-6 grid gap-3 md:grid-cols-6">
        <input className="input md:col-span-2" value={name} onChange={(e) => setName(e.target.value)} placeholder="Workload profile name" />
        <select className="input" value={taskType} onChange={(e) => setTaskType(e.target.value)}>
          <option value="customer_support">Customer support</option>
          <option value="rag_qa">Document Q&A / RAG</option>
          <option value="data_extraction">Data extraction</option>
          <option value="coding">Coding assistant</option>
          <option value="classification">Classification</option>
          <option value="agentic">Agentic workflow</option>
        </select>
        <input className="input" type="number" value={maxLatency} onChange={(e) => setMaxLatency(Number(e.target.value))} placeholder="Max p95 ms" />
        <select className="input" value={priority} onChange={(e) => setPriority(e.target.value)}>
          <option value="balanced">Balanced</option>
          <option value="lowest_cost">Lowest cost</option>
          <option value="best_quality">Best quality</option>
        </select>
        <button className="btn-primary" type="submit" disabled={running}>
          {running ? "Evaluating…" : "Run evaluation"}
        </button>
      </form>

      {latest ? (
        <>
          <div className="mb-6 grid gap-4 md:grid-cols-3">
            {latest.recommendations.map((rec: any) => (
              <div key={rec.id} className="card flex flex-col justify-between border-sky-500/30">
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <span className="badge bg-sky-500/15 uppercase text-sky-300">{rec.tier.replace("_", " ")}</span>
                    <span className="badge bg-slate-700/60 text-slate-200">{rec.status}</span>
                  </div>
                  <div className="text-lg font-semibold text-white">{rec.provider}/{rec.model_id}</div>
                  <p className="mt-2 text-xs leading-relaxed text-slate-300">{rec.rationale}</p>
                </div>
                <div className="mt-4 flex flex-wrap gap-2">
                  <button className="btn-primary text-xs" onClick={() => decide(rec.id, "accept_staging")}>Stage test</button>
                  <button className="btn-secondary text-xs" onClick={() => compareStaging(rec.id)}>Compare</button>
                  <button className="btn-secondary text-xs" onClick={() => decide(rec.id, "rollout")}>Approve rollout</button>
                  <button className="btn-secondary text-xs text-rose-300" onClick={() => decide(rec.id, "reject")}>Reject</button>
                </div>
              </div>
            ))}
          </div>

          <div className="card overflow-x-auto">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Candidate Evaluation Matrix</h2>
              <span className="text-xs text-slate-400">{latest.summary}</span>
            </div>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#222938] text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Model</th>
                  <th className="py-2 pr-4">Quality</th>
                  <th className="py-2 pr-4">p50 / p95</th>
                  <th className="py-2 pr-4">Reliability</th>
                  <th className="py-2 pr-4">Cost / Successful Task</th>
                  <th className="py-2 pr-4">Score</th>
                  <th className="py-2">Constraints</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1a202e]">
                {latest.results.map((r: any) => (
                  <tr key={r.id}>
                    <td className="py-2.5 pr-4 font-medium text-white">{r.provider}/{r.model_id}</td>
                    <td className="py-2.5 pr-4">{fmtPct(r.quality_score)}</td>
                    <td className="py-2.5 pr-4">{Math.round(r.latency_p50_ms)} / {Math.round(r.latency_p95_ms)}ms</td>
                    <td className="py-2.5 pr-4">{fmtPct(r.reliability_rate)}</td>
                    <td className="py-2.5 pr-4 font-mono text-sky-300">{fmtUsd(r.cost_per_successful_task, 6)}</td>
                    <td className="py-2.5 pr-4">{r.composite_score.toFixed(3)}</td>
                    <td className="py-2.5">
                      {r.passed_constraints ? (
                        <span className="badge bg-emerald-500/15 text-emerald-300">Passed</span>
                      ) : (
                        <span className="text-amber-300">{r.disqualification_reason}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <div className="card py-12 text-center text-sm text-slate-400">
          {workloads.length === 0 ? "Create a workload profile above to run your first model comparison." : "No evaluation runs yet."}
        </div>
      )}
    </AppShell>
  );
}
