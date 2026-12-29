"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { CheckCircle2, Play, ShieldAlert, XCircle } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch, fmtPct } from "@/lib/api";

export default function IncidentsPage() {
  const { id } = useParams<{ id: string }>();
  const [incidents, setIncidents] = useState<any[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [detail, setDetail] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  async function loadList() {
    const list = await apiFetch(`/api/v1/projects/${id}/incidents`);
    setIncidents(list);
    if (!selectedId && list.length > 0) setSelectedId(list[0].id);
  }

  async function loadDetail(incId: string) {
    if (!incId) return;
    const d = await apiFetch(`/api/v1/projects/${id}/incidents/${incId}`);
    setDetail(d);
  }

  useEffect(() => {
    loadList();
  }, [id]);

  useEffect(() => {
    if (selectedId) loadDetail(selectedId);
  }, [selectedId]);

  async function investigate() {
    if (!selectedId) return;
    setBusy(true);
    try {
      await apiFetch(`/api/v1/projects/${id}/incidents/${selectedId}/investigate`, { method: "POST" });
      await loadList();
      await loadDetail(selectedId);
    } finally {
      setBusy(false);
    }
  }

  async function decideApproval(appId: string, decision: "approve" | "reject") {
    setBusy(true);
    try {
      await apiFetch(`/api/v1/projects/${id}/approvals/${appId}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, reason: `Human ${decision} via dashboard` }),
      });
      await loadList();
      await loadDetail(selectedId);
    } finally {
      setBusy(false);
    }
  }

  const latestInv = detail?.investigations?.[0];

  return (
    <AppShell projectId={id}>
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white">Incidents & LangGraph Investigations</h1>
          <p className="text-sm text-slate-400">Parallel evidence collection, RAG runbooks, policy checks, human approvals, and outcome verification.</p>
        </div>
        {selectedId && (
          <button className="btn-primary" onClick={investigate} disabled={busy}>
            <Play className="h-4 w-4" /> {busy ? "Running…" : "Investigate incident"}
          </button>
        )}
      </div>

      <div className="grid gap-5 lg:grid-cols-[320px_1fr]">
        <div className="card space-y-2">
          <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Incident Queue</h2>
          {incidents.map((inc) => (
            <button
              key={inc.id}
              onClick={() => setSelectedId(inc.id)}
              className={`w-full rounded-lg border p-3 text-left text-xs transition ${
                selectedId === inc.id ? "border-sky-500 bg-sky-500/10" : "border-[#222938] bg-[#0b0e14] hover:border-slate-600"
              }`}
            >
              <div className="mb-1 flex items-center justify-between">
                <span className={`badge uppercase ${inc.severity === "critical" ? "bg-rose-500/15 text-rose-300" : "bg-amber-500/15 text-amber-300"}`}>
                  {inc.severity}
                </span>
                <span className="text-slate-400">{inc.status}</span>
              </div>
              <div className="font-medium text-white">{inc.title}</div>
            </button>
          ))}
          {incidents.length === 0 && <p className="text-xs text-slate-400">No incidents detected yet.</p>}
        </div>

        <div className="space-y-4">
          {detail?.approvals?.length > 0 && (
            <div className="card border-amber-500/30">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-amber-300">
                <ShieldAlert className="h-4 w-4" /> Human Approval Gate
              </h2>
              {detail.approvals.map((a: any) => (
                <div key={a.id} className="mb-2 rounded-lg bg-[#0b0e14] p-3 text-xs last:mb-0">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-semibold text-white">{a.action_type}</span> → <code className="text-sky-300">{a.target}</code>
                      <div className="mt-1 text-slate-300">{a.rationale}</div>
                      <div className="mt-1 text-slate-500">Policy: {a.policy_decision} · Risk: {a.risk_level} · Status: {a.status}</div>
                    </div>
                    {a.status === "pending" && (
                      <div className="flex gap-2">
                        <button className="btn-primary text-xs" disabled={busy} onClick={() => decideApproval(a.id, "approve")}>
                          <CheckCircle2 className="h-3.5 w-3.5" /> Approve & execute
                        </button>
                        <button className="btn-secondary text-xs text-rose-300" disabled={busy} onClick={() => decideApproval(a.id, "reject")}>
                          <XCircle className="h-3.5 w-3.5" /> Reject
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {detail?.verifications?.length > 0 && (
            <div className="card border-emerald-500/30">
              <h2 className="mb-2 text-sm font-semibold text-emerald-300">Post-Action Verification</h2>
              {detail.verifications.map((v: any) => (
                <div key={v.id} className="text-xs text-slate-200">
                  <span className="badge mr-2 bg-emerald-500/15 uppercase text-emerald-300">{v.verdict}</span>
                  {v.summary} (err: {fmtPct(v.baseline_metrics?.error_rate)} → {fmtPct(v.post_metrics?.error_rate)})
                </div>
              ))}
            </div>
          )}

          {latestInv ? (
            <>
              <div className="card">
                <h2 className="mb-3 text-sm font-semibold text-white">Investigation Report</h2>
                <pre className="whitespace-pre-wrap rounded-lg bg-[#0b0e14] p-4 font-sans text-xs leading-relaxed text-slate-200">
                  {latestInv.report_md}
                </pre>
              </div>
              <div className="card">
                <h2 className="mb-3 text-sm font-semibold text-white">LangGraph Execution Trace ({latestInv.node_trace.length} nodes)</h2>
                <div className="space-y-1.5">
                  {latestInv.node_trace.map((step: any, i: number) => (
                    <div key={i} className="flex items-start justify-between gap-4 rounded bg-[#0b0e14] px-3 py-1.5 text-xs">
                      <code className="text-sky-300">{step.node}</code>
                      <span className="text-slate-300">{step.summary}</span>
                    </div>
                  ))}
                </div>
              </div>
            </>
          ) : (
            detail && (
              <div className="card py-10 text-center text-sm text-slate-400">
                Click <strong>Investigate incident</strong> to run the LangGraph evidence-collection & RAG workflow.
              </div>
            )
          )}
        </div>
      </div>
    </AppShell>
  );
}
