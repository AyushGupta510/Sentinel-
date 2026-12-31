"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { CheckCircle2, Play, ShieldAlert, XCircle } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { PixelCompanion } from "@/components/PixelCompanion";
import {
  DashboardPageHeader,
  FolderSection,
  StatusBadge,
  TactileButton,
} from "@/components/ui/SentinelUI";
import { apiFetch, fmtPct } from "@/lib/api";

export default function IncidentsPage() {
  const { id } = useParams<{ id: string }>();
  const [incidents, setIncidents] = useState<any[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [detail, setDetail] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadList() {
    setError(null);
    try {
      const list = await apiFetch(`/api/v1/projects/${id}/incidents`);
      setIncidents(list);
      if (!selectedId && list.length > 0) setSelectedId(list[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load incidents.");
    }
  }

  async function loadDetail(incId: string) {
    if (!incId) return;
    setError(null);
    try {
      const d = await apiFetch(`/api/v1/projects/${id}/incidents/${incId}`);
      setDetail(d);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load incident details.");
    }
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
    setError(null);
    try {
      await apiFetch(`/api/v1/projects/${id}/incidents/${selectedId}/investigate`, {
        method: "POST",
      });
      await loadList();
      await loadDetail(selectedId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Incident investigation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function decideApproval(appId: string, decision: "approve" | "reject") {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/projects/${id}/approvals/${appId}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, reason: `Human ${decision} via dashboard` }),
      });
      await loadList();
      await loadDetail(selectedId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record approval decision.");
    } finally {
      setBusy(false);
    }
  }

  const latestInv = detail?.investigations?.[0];
  const companionState = busy
    ? "working"
    : detail?.verifications?.length > 0
    ? "success"
    : incidents.some((i) => i.severity === "critical" && i.status !== "resolved")
    ? "alert"
    : incidents.length > 0
    ? "thinking"
    : "idle";

  return (
    <AppShell projectId={id}>
      <DashboardPageHeader
        eyebrow="LangGraph + RAG · Investigations"
        tone="pink"
        title="Incidents &"
        highlight="investigations"
        subtitle="Parallel evidence collection, RAG runbooks, policy checks, human approvals, and outcome verification."
        rightVisual={<PixelCompanion catId="nova" state={companionState} size={56} showProp />}
        actions={
          selectedId ? (
            <TactileButton variant="yellow" onClick={investigate} disabled={busy}>
              <Play className="h-3.5 w-3.5 fill-current" />{" "}
              {busy ? "Running…" : "Investigate incident"}
            </TactileButton>
          ) : undefined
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

      <div className="grid gap-5 lg:grid-cols-[320px_1fr]">
        <FolderSection tab="Incident queue" tabTone="pink" bodyClassName="space-y-2 p-4">
          {incidents.map((inc) => (
            <button
              key={inc.id}
              type="button"
              onClick={() => setSelectedId(inc.id)}
              className={`w-full rounded-[10px] border p-3.5 text-left text-xs transition ${
                selectedId === inc.id
                  ? "border-[#211C1D] bg-[#FDF3B6] shadow-tactile-sm"
                  : "border-[#DEDCD6] bg-[#F8FAF7] hover:border-[#211C1D]/50"
              }`}
            >
              <div className="mb-1.5 flex items-center justify-between gap-2">
                <StatusBadge
                  status={inc.severity === "critical" ? "critical" : "warning"}
                  label={inc.severity}
                />
                <span className="font-mono text-[10px] text-[#746D70]">{inc.status}</span>
              </div>
              <div className="font-medium text-[#211C1D]">{inc.title}</div>
            </button>
          ))}
          {incidents.length === 0 && (
            <p className="py-4 text-center text-xs text-[#746D70]">No incidents detected yet.</p>
          )}
        </FolderSection>

        <div className="space-y-4">
          {detail?.approvals?.length > 0 && (
            <div className="rounded-[12px] border border-[#211C1D] bg-[#FDF3B6] p-5 shadow-tactile-sm">
              <h2 className="mb-3 flex items-center gap-2 font-display text-base font-semibold text-[#211C1D]">
                <ShieldAlert className="h-4 w-4 text-[#C85625]" /> Human Approval Gate
              </h2>
              {detail.approvals.map((a: any) => (
                <div
                  key={a.id}
                  className="mb-2 rounded-[10px] border border-[#DEDCD6] bg-white p-3.5 text-xs last:mb-0"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <span className="font-semibold text-[#211C1D]">{a.action_type}</span> →{" "}
                      <code className="rounded bg-[#F0F2ED] px-1.5 py-0.5 font-mono text-[#1E78A3]">
                        {a.target}
                      </code>
                      <div className="mt-1.5 text-[#564F51]">{a.rationale}</div>
                      <div className="mt-1 font-mono text-[10px] text-[#746D70]">
                        Policy: {a.policy_decision} · Risk: {a.risk_level} · Status: {a.status}
                      </div>
                    </div>
                    {a.status === "pending" && (
                      <div className="flex gap-2">
                        <button
                          className="btn-primary text-[11px]"
                          disabled={busy}
                          onClick={() => decideApproval(a.id, "approve")}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Approve & execute
                        </button>
                        <button
                          className="btn-secondary border-[#EB97AB] text-[11px] text-[#6C1630]"
                          disabled={busy}
                          onClick={() => decideApproval(a.id, "reject")}
                        >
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
            <div className="rounded-[12px] border border-[#0F8E62] bg-[#E3F6EE] p-4">
              <h2 className="mb-2 font-display text-sm font-semibold text-[#0A583D]">
                Post-Action Verification
              </h2>
              {detail.verifications.map((v: any) => (
                <div key={v.id} className="flex flex-wrap items-center gap-2 text-xs text-[#211C1D]">
                  <StatusBadge status="healthy" label={v.verdict} />
                  <span>
                    {v.summary}{" "}
                    <span className="font-mono text-[#0A583D]">
                      (err: {fmtPct(v.baseline_metrics?.error_rate)} →{" "}
                      {fmtPct(v.post_metrics?.error_rate)})
                    </span>
                  </span>
                </div>
              ))}
            </div>
          )}

          {latestInv ? (
            <>
              <FolderSection tab="Investigation report" tabTone="mint" bodyClassName="p-5">
                <pre className="whitespace-pre-wrap rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] p-4 font-sans text-xs leading-relaxed text-[#211C1D]">
                  {latestInv.report_md}
                </pre>
              </FolderSection>

              <FolderSection
                tab={`LangGraph execution trace (${latestInv.node_trace.length} nodes)`}
                tabTone="lavender"
                bodyClassName="space-y-2 p-5"
              >
                {latestInv.node_trace.map((step: any, i: number) => (
                  <div
                    key={i}
                    className="flex flex-wrap items-start justify-between gap-3 rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3.5 py-2 text-xs"
                  >
                    <code className="font-mono font-semibold text-[#6242C4]">
                      {String(i + 1).padStart(2, "0")} · {step.node}
                    </code>
                    <span className="text-[#564F51]">{step.summary}</span>
                  </div>
                ))}
              </FolderSection>
            </>
          ) : (
            detail && (
              <div className="flex flex-col items-center rounded-[12px] border border-dashed border-[#C8C5BE] bg-white px-6 py-12 text-center text-sm text-[#564F51]">
                <PixelCompanion catId="nova" state="thinking" size={64} showProp />
                <p className="mt-3">
                  Click <strong>Investigate incident</strong> to run the LangGraph evidence-collection
                  & RAG workflow.
                </p>
              </div>
            )
          )}
        </div>
      </div>
    </AppShell>
  );
}
