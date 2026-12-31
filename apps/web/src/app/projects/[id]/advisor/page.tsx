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
import { apiFetch, fmtPct, fmtUsd } from "@/lib/api";

export default function ModelAdvisorPage() {
  const { id } = useParams<{ id: string }>();
  const [runs, setRuns] = useState<any[]>([]);
  const [workloads, setWorkloads] = useState<any[]>([]);
  const [datasets, setDatasets] = useState<any[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>("");
  const [dsName, setDsName] = useState("");
  const [casePrompt, setCasePrompt] = useState("");
  const [caseExpected, setCaseExpected] = useState("");
  const [caseJsonKeys, setCaseJsonKeys] = useState("");
  const [name, setName] = useState("Customer Support Workload");
  const [taskType, setTaskType] = useState("customer_support");
  const [maxLatency, setMaxLatency] = useState(2000);
  const [qualityThreshold] = useState(0.8);
  const [priority, setPriority] = useState("balanced");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setError(null);
    try {
      const [w, r, ds] = await Promise.all([
        apiFetch(`/api/v1/projects/${id}/workloads`),
        apiFetch(`/api/v1/projects/${id}/eval-runs`),
        apiFetch(`/api/v1/projects/${id}/eval-datasets`),
      ]);
      setWorkloads(w);
      setRuns(r);
      const dsList = Array.isArray(ds) ? ds : [];
      setDatasets(dsList);
      if (!selectedDatasetId && dsList.length > 0) {
        setSelectedDatasetId(dsList[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load model advisor data.");
    }
  }

  useEffect(() => {
    load();
  }, [id]);

  async function createDataset(e: React.FormEvent) {
    e.preventDefault();
    if (!dsName.trim()) return;
    setError(null);
    try {
      const ds = await apiFetch(`/api/v1/projects/${id}/eval-datasets`, {
        method: "POST",
        body: JSON.stringify({ name: dsName.trim(), task_type: taskType }),
      });
      setDsName("");
      setSelectedDatasetId(ds.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create evaluation dataset.");
    }
  }

  async function addCase(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedDatasetId || !casePrompt.trim()) return;
    setError(null);
    try {
      const keys = caseJsonKeys
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean);
      await apiFetch(`/api/v1/projects/${id}/eval-datasets/${selectedDatasetId}/cases`, {
        method: "POST",
        body: JSON.stringify({
          prompt_input: casePrompt.trim(),
          expected_output: caseExpected.trim(),
          expected_json_keys: keys,
        }),
      });
      setCasePrompt("");
      setCaseExpected("");
      setCaseJsonKeys("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add evaluation case.");
    }
  }

  async function createAndEvaluate(e: React.FormEvent) {
    e.preventDefault();
    setRunning(true);
    setError(null);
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
        body: JSON.stringify({
          workload_profile_id: wp.id,
          dataset_id: selectedDatasetId || null,
        }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evaluation failed.");
    } finally {
      setRunning(false);
    }
  }

  async function decide(recId: string, decision: string) {
    setError(null);
    try {
      await apiFetch(`/api/v1/projects/${id}/recommendations/${recId}/decision`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update recommendation decision.");
    }
  }

  async function compareStaging(recId: string) {
    setError(null);
    try {
      await apiFetch(`/api/v1/projects/${id}/recommendations/${recId}/compare-staging`, {
        method: "POST",
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to compare staging against baseline.");
    }
  }

  const latest = runs[0];
  const tierBg: Record<string, string> = {
    lowest_cost: "#E3F6EE",
    best_balance: "#FDF3B6",
    best_quality: "#F1ECFE",
  };

  return (
    <AppShell projectId={id}>
      <DashboardPageHeader
        eyebrow="Engine C · Optimization"
        tone="sky"
        title="Model"
        highlight="advisor"
        subtitle="Evidence-backed model alternatives ranked by quality, latency, reliability, and Cost per Successful Task."
        rightVisual={
          <PixelCompanion
            catId="byte"
            state={running ? "working" : "thinking"}
            size={56}
            showProp
          />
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

      <FolderSection tab="New workload evaluation" tabTone="sky" className="mb-6" bodyClassName="space-y-3 p-5">
        <form onSubmit={createAndEvaluate} className="grid gap-3 md:grid-cols-7">
          <input
            className="input md:col-span-2"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Workload profile name"
          />
          <select className="input" value={taskType} onChange={(e) => setTaskType(e.target.value)}>
            <option value="customer_support">Customer support</option>
            <option value="rag_qa">Document Q&A / RAG</option>
            <option value="data_extraction">Data extraction</option>
            <option value="coding">Coding assistant</option>
            <option value="classification">Classification</option>
            <option value="agentic">Agentic workflow</option>
          </select>
          <select
            className="input"
            value={selectedDatasetId}
            onChange={(e) => setSelectedDatasetId(e.target.value)}
          >
            <option value="">No dataset (catalog estimate)</option>
            {datasets.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name} ({d.case_count} cases)
              </option>
            ))}
          </select>
          <input
            className="input"
            type="number"
            value={maxLatency}
            onChange={(e) => setMaxLatency(Number(e.target.value))}
            placeholder="Max p95 ms"
          />
          <select className="input" value={priority} onChange={(e) => setPriority(e.target.value)}>
            <option value="balanced">Balanced</option>
            <option value="lowest_cost">Lowest cost</option>
            <option value="best_quality">Best quality</option>
          </select>
          <TactileButton variant="yellow" type="submit" disabled={running}>
            {running ? "Evaluating…" : "Run evaluation"}
          </TactileButton>
        </form>
        <p className="font-mono text-[10px] text-[#746D70]">
          Select a dataset with cases to trigger live Groq evaluations; otherwise Sentinel uses catalog baselines labeled as estimates.
        </p>
      </FolderSection>

      <FolderSection tab="Evaluation datasets (for live Groq benchmarks)" tabTone="lavender" className="mb-6" bodyClassName="space-y-4 p-5">
        <form onSubmit={createDataset} className="grid gap-2.5 sm:grid-cols-[1fr_auto]">
          <input
            className="input"
            placeholder="New dataset name (e.g. PDF QA Golden Set)"
            value={dsName}
            onChange={(e) => setDsName(e.target.value)}
          />
          <TactileButton variant="dark" size="sm" type="submit">
            Create dataset
          </TactileButton>
        </form>

        {datasets.length > 0 && (
          <form onSubmit={addCase} className="grid gap-2.5 rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] p-3.5 md:grid-cols-4">
            <select
              className="input"
              value={selectedDatasetId}
              onChange={(e) => setSelectedDatasetId(e.target.value)}
            >
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.case_count} cases)
                </option>
              ))}
            </select>
            <input
              className="input"
              placeholder="Prompt input"
              value={casePrompt}
              onChange={(e) => setCasePrompt(e.target.value)}
            />
            <input
              className="input"
              placeholder="Expected text (optional)"
              value={caseExpected}
              onChange={(e) => setCaseExpected(e.target.value)}
            />
            <div className="flex gap-2">
              <input
                className="input min-w-0"
                placeholder="JSON keys (a,b)"
                value={caseJsonKeys}
                onChange={(e) => setCaseJsonKeys(e.target.value)}
              />
              <TactileButton variant="yellow" size="sm" type="submit">
                Add
              </TactileButton>
            </div>
          </form>
        )}
      </FolderSection>

      {latest ? (
        <>
          <div className="mb-6 grid gap-4 md:grid-cols-3">
            {latest.recommendations.map((rec: any) => (
              <div
                key={rec.id}
                className="sentinel-card flex flex-col justify-between hover:border-[#211C1D]"
                style={{ backgroundColor: tierBg[rec.tier] || "#FFFFFF" }}
              >
                <div>
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <span className="rounded-full border border-[#211C1D] bg-white px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-[#211C1D]">
                      {rec.tier.replace("_", " ")}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <span
                        className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                          rec.evidence?.quality_source === "live_eval"
                            ? "border-[#0F8E62] bg-[#E3F6EE] text-[#095C3F]"
                            : "border-[#C8C5BE] bg-white text-[#564F51]"
                        }`}
                      >
                        {rec.evidence?.quality_source === "live_eval" ? "Live eval" : "Catalog estimate"}
                      </span>
                      <StatusBadge status={rec.status} />
                    </div>
                  </div>
                  <div className="font-display text-lg font-semibold text-[#211C1D]">
                    {rec.provider}/{rec.model_id}
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-[#564F51]">{rec.rationale}</p>
                  {rec.staging_comparison?.mode && (
                    <div className="mt-3 rounded-[8px] border border-[#DEDCD6] bg-white/80 p-2.5 font-mono text-[10px] text-[#564F51]">
                      <div>Comparison: {String(rec.staging_comparison.mode).replaceAll("_", " ")}</div>
                      {rec.staging_comparison.deltas ? (
                        <div className="mt-1 text-[#211C1D]">
                          Δp95: {rec.staging_comparison.deltas.latency_p95_ms}ms · Δerr:{" "}
                          {fmtPct(rec.staging_comparison.deltas.error_rate)} · Δcost:{" "}
                          {fmtUsd(rec.staging_comparison.deltas.cost_per_successful_op_usd, 6)}
                        </div>
                      ) : (
                        <div className="mt-1 text-[#746D70]">
                          No production baseline traffic yet — deltas unavailable.
                        </div>
                      )}
                    </div>
                  )}
                </div>
                <div className="mt-5 flex flex-wrap gap-2">
                  <button className="btn-dark px-3 py-1.5 text-[11px]" onClick={() => decide(rec.id, "accept_staging")}>
                    Stage test
                  </button>
                  <button className="btn-secondary px-3 py-1.5 text-[11px]" onClick={() => compareStaging(rec.id)}>
                    Compare
                  </button>
                  <button className="btn-primary px-3 py-1.5 text-[11px]" onClick={() => decide(rec.id, "rollout")}>
                    Approve
                  </button>
                  <button
                    className="btn-secondary border-[#EB97AB] px-3 py-1.5 text-[11px] text-[#6C1630]"
                    onClick={() => decide(rec.id, "reject")}
                  >
                    Reject
                  </button>
                </div>
              </div>
            ))}
          </div>

          <FolderSection
            tab="Candidate evaluation matrix"
            tabTone="mint"
            bodyClassName="overflow-x-auto p-5"
          >
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-[11px] text-[#746D70]">{latest.summary}</span>
              {latest.evaluation_mode && (
                <span className="rounded-full border border-[#DEDCD6] bg-[#F8FAF7] px-2.5 py-0.5 font-mono text-[10px] text-[#564F51]">
                  mode: {latest.evaluation_mode}
                </span>
              )}
            </div>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#DEDCD6] font-mono text-[10px] uppercase tracking-wider text-[#746D70]">
                <tr>
                  <th className="py-2.5 pr-4">Model</th>
                  <th className="py-2.5 pr-4">Quality</th>
                  <th className="py-2.5 pr-4">p50 / p95</th>
                  <th className="py-2.5 pr-4">Reliability</th>
                  <th className="py-2.5 pr-4">Cost / Successful Task</th>
                  <th className="py-2.5 pr-4">Score</th>
                  <th className="py-2.5">Constraints</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#DEDCD6]">
                {latest.results.map((r: any) => (
                  <tr key={r.id} className="hover:bg-[#F8FAF7]">
                    <td className="py-3 pr-4 font-medium text-[#211C1D]">
                      {r.provider}/{r.model_id}
                    </td>
                    <td className="py-3 pr-4 font-mono">{fmtPct(r.quality_score)}</td>
                    <td className="py-3 pr-4 font-mono">
                      {Math.round(r.latency_p50_ms)} / {Math.round(r.latency_p95_ms)}ms
                    </td>
                    <td className="py-3 pr-4 font-mono">{fmtPct(r.reliability_rate)}</td>
                    <td className="py-3 pr-4 font-mono font-semibold text-[#1E78A3]">
                      {fmtUsd(r.cost_per_successful_task, 6)}
                    </td>
                    <td className="py-3 pr-4 font-mono">{r.composite_score.toFixed(3)}</td>
                    <td className="py-3">
                      {r.passed_constraints ? (
                        <StatusBadge status="healthy" label="Passed" />
                      ) : (
                        <span className="font-mono text-[11px] text-[#6E5200]">
                          {r.disqualification_reason}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </FolderSection>
        </>
      ) : (
        <div className="flex flex-col items-center rounded-[12px] border border-dashed border-[#C8C5BE] bg-white px-6 py-14 text-center">
          <PixelCompanion catId="byte" state="thinking" size={72} showProp />
          <p className="mt-4 max-w-md text-sm text-[#564F51]">
            {workloads.length === 0
              ? "Create a workload profile above to run your first model comparison."
              : "No evaluation runs yet."}
          </p>
        </div>
      )}
    </AppShell>
  );
}
