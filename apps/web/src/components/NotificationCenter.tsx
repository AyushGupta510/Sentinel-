"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  AlertCircle,
  Bell,
  BellOff,
  Check,
  CheckCheck,
  ExternalLink,
  RefreshCw,
  X,
} from "lucide-react";
import type { NotificationItem } from "@/lib/api";
import { MonoLabel, StatusBadge } from "@/components/ui/SentinelUI";
import { SENTINEL_EASE } from "@/lib/motion";

export type WsConnectionStatus = "connecting" | "connected" | "reconnecting" | "offline";

const SEVERITY_FILTERS = ["all", "critical", "warning", "info", "success"] as const;
type SeverityFilter = (typeof SEVERITY_FILTERS)[number];

export function isBrowserNotificationSupported(): boolean {
  return typeof window !== "undefined" && "Notification" in window;
}

export function getBrowserNotificationPermission(): NotificationPermission | "unsupported" {
  if (!isBrowserNotificationSupported()) return "unsupported";
  try {
    return window.Notification.permission;
  } catch {
    return "unsupported";
  }
}

function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso.slice(0, 19).replace("T", " ");
  const diffSec = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSec < 45 && diffSec >= 0) return "just now";
  if (diffSec < 3600 && diffSec >= 0) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400 && diffSec >= 0) return `${Math.floor(diffSec / 3600)}h ago`;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function safeInternalLink(item: NotificationItem, fallbackProjectId: string): string {
  const candidate = item.link?.trim();
  if (candidate && candidate.startsWith("/") && !candidate.startsWith("//")) {
    return candidate;
  }
  const targetProject = item.project_id || fallbackProjectId;
  if (item.category === "cost") return `/projects/${targetProject}/costs`;
  if (item.category === "approval" || item.category === "incident") {
    return `/projects/${targetProject}/incidents`;
  }
  return `/projects/${targetProject}`;
}

function severityBadgeStatus(severity: string): string {
  const s = severity.toLowerCase();
  if (s === "critical" || s === "error") return "critical";
  if (s === "warning") return "warning";
  if (s === "success") return "healthy";
  if (s === "info") return "working";
  return "idle";
}

function wsStatusMeta(status: WsConnectionStatus): { label: string; dot: string; bg: string; border: string; text: string } {
  switch (status) {
    case "connected":
      return { label: "Live", dot: "#0F8E62", bg: "#E3F6EE", border: "#9AD8C0", text: "#0A583D" };
    case "reconnecting":
      return { label: "Reconnecting", dot: "#C79C08", bg: "#FDF3B6", border: "#E5C63B", text: "#6E5200" };
    case "connecting":
      return { label: "Connecting", dot: "#1E78A3", bg: "#E8F6FC", border: "#9ED0E6", text: "#0D415A" };
    default:
      return { label: "Offline", dot: "#CA4468", bg: "#FCE6EB", border: "#EB97AB", text: "#6C1630" };
  }
}

export function NotificationBellButton({
  unreadCount,
  onClick,
  compact = false,
}: {
  unreadCount: number;
  onClick: () => void;
  compact?: boolean;
}) {
  const badgeText = unreadCount > 99 ? "99+" : String(unreadCount);
  if (compact) {
    return (
      <button
        type="button"
        onClick={onClick}
        className="relative inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-[#DEDCD6] bg-[#F8FAF7] text-[#211C1D] transition hover:border-[#211C1D] hover:bg-[#F0F2ED] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#211C1D]"
        aria-label={unreadCount > 0 ? `Open notifications (${unreadCount} unacknowledged)` : "Open notifications"}
      >
        <Bell className="h-4 w-4" />
        {unreadCount > 0 && (
          <span className="absolute -right-1 -top-1 inline-flex min-w-[18px] items-center justify-center rounded-full border border-[#211C1D] bg-[#FAE261] px-1 py-[1px] font-mono text-[9px] font-semibold leading-none text-[#211C1D]">
            {badgeText}
          </span>
        )}
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={onClick}
      className="flex w-full items-center justify-between gap-2 rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3 py-2 text-[12px] font-medium text-[#211C1D] transition hover:border-[#211C1D] hover:bg-[#F0F2ED] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#211C1D]"
      aria-label={unreadCount > 0 ? `Open notifications (${unreadCount} unacknowledged)` : "Open notifications"}
    >
      <span className="flex items-center gap-2">
        <Bell className="h-3.5 w-3.5 text-[#564F51]" />
        <span>Notifications</span>
      </span>
      <span
        className={`inline-flex min-w-[20px] items-center justify-center rounded-full border px-1.5 py-0.5 font-mono text-[10px] font-semibold leading-none ${
          unreadCount > 0
            ? "border-[#211C1D] bg-[#FAE261] text-[#211C1D]"
            : "border-[#DEDCD6] bg-white text-[#746D70]"
        }`}
      >
        {badgeText}
      </span>
    </button>
  );
}

interface NotificationDrawerProps {
  open: boolean;
  onClose: () => void;
  projectId: string;
  notifications: NotificationItem[];
  loading: boolean;
  error: string | null;
  wsStatus: WsConnectionStatus;
  acknowledgingIds: Set<string>;
  browserNotifySupported: boolean;
  browserNotifyPermission: NotificationPermission | "unsupported";
  browserNotifyEnabled: boolean;
  onToggleBrowserNotify: () => void;
  onAcknowledge: (notificationId: string) => void;
  onRefresh: () => void;
}

export function NotificationDrawer({
  open,
  onClose,
  projectId,
  notifications,
  loading,
  error,
  wsStatus,
  acknowledgingIds,
  browserNotifySupported,
  browserNotifyPermission,
  browserNotifyEnabled,
  onToggleBrowserNotify,
  onAcknowledge,
  onRefresh,
}: NotificationDrawerProps) {
  const [severityFilter, setSeverityFilter] = useState<SeverityFilter>("all");
  const [unreadOnly, setUnreadOnly] = useState(false);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  const unacknowledgedCount = useMemo(
    () => notifications.filter((n) => !n.acknowledged_at).length,
    [notifications]
  );

  const filtered = useMemo(() => {
    return notifications.filter((n) => {
      if (unreadOnly && n.acknowledged_at) return false;
      if (severityFilter === "all") return true;
      return n.severity.toLowerCase() === severityFilter;
    });
  }, [notifications, severityFilter, unreadOnly]);

  const wsMeta = wsStatusMeta(wsStatus);

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 bg-[#211C1D]/30 backdrop-blur-[1px]"
            onClick={onClose}
            aria-hidden="true"
          />
          <motion.aside
            role="dialog"
            aria-modal="true"
            aria-label="Notification Center"
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ duration: 0.26, ease: SENTINEL_EASE }}
            className="fixed inset-y-0 right-0 z-50 flex w-full max-w-md flex-col border-l border-[#DEDCD6] bg-white shadow-float"
          >
            {/* Header */}
            <div className="flex items-start justify-between gap-3 border-b border-[#DEDCD6] px-4 py-4 sm:px-5">
              <div className="min-w-0">
                <div className="mb-1 flex flex-wrap items-center gap-2">
                  <MonoLabel tone="yellow">Notification Center</MonoLabel>
                  <span
                    className="inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[10px] font-medium"
                    style={{
                      backgroundColor: wsMeta.bg,
                      borderColor: wsMeta.border,
                      color: wsMeta.text,
                    }}
                  >
                    <span
                      className={`h-1.5 w-1.5 rounded-[1px] ${wsStatus === "connected" ? "animate-pulse" : ""}`}
                      style={{ backgroundColor: wsMeta.dot }}
                    />
                    {wsMeta.label}
                  </span>
                </div>
                <h2 className="font-display text-lg font-semibold leading-tight text-[#211C1D]">
                  Live alerts{" "}
                  <span className="font-mono text-xs font-medium text-[#746D70]">
                    ({unacknowledgedCount} unread)
                  </span>
                </h2>
              </div>
              <div className="flex shrink-0 items-center gap-1.5">
                <button
                  type="button"
                  onClick={onRefresh}
                  disabled={loading}
                  className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-[#DEDCD6] bg-[#F8FAF7] text-[#211C1D] transition hover:border-[#211C1D] hover:bg-[#F0F2ED] disabled:opacity-50"
                  title="Refresh notifications"
                  aria-label="Refresh notifications"
                >
                  <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
                </button>
                <button
                  type="button"
                  onClick={onClose}
                  className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-[#DEDCD6] bg-[#F8FAF7] text-[#211C1D] transition hover:border-[#211C1D] hover:bg-[#F0F2ED]"
                  aria-label="Close notifications"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Browser permission toggle + filters */}
            <div className="space-y-3 border-b border-[#DEDCD6] bg-[#F8FAF7] px-4 py-3 sm:px-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                {browserNotifySupported ? (
                  browserNotifyPermission === "denied" ? (
                    <span className="inline-flex items-center gap-1.5 font-mono text-[10px] text-[#6C1630]">
                      <BellOff className="h-3.5 w-3.5 shrink-0" />
                      Browser alerts blocked in site settings
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={onToggleBrowserNotify}
                      className={`inline-flex min-h-[36px] items-center gap-1.5 rounded-full border px-3 py-1 font-mono text-[10px] font-medium transition ${
                        browserNotifyEnabled && browserNotifyPermission === "granted"
                          ? "border-[#0F8E62] bg-[#E3F6EE] text-[#0A583D]"
                          : "border-[#DEDCD6] bg-white text-[#564F51] hover:border-[#211C1D]"
                      }`}
                      aria-pressed={browserNotifyEnabled && browserNotifyPermission === "granted"}
                    >
                      {browserNotifyEnabled && browserNotifyPermission === "granted" ? (
                        <>
                          <Bell className="h-3.5 w-3.5" /> Browser alerts on
                        </>
                      ) : (
                        <>
                          <BellOff className="h-3.5 w-3.5" /> Enable browser alerts
                        </>
                      )}
                    </button>
                  )
                ) : (
                  <span className="inline-flex items-center gap-1.5 font-mono text-[10px] text-[#746D70]">
                    <BellOff className="h-3.5 w-3.5 shrink-0" />
                    Browser popups unsupported on this device
                  </span>
                )}

                <button
                  type="button"
                  onClick={() => setUnreadOnly((v) => !v)}
                  aria-pressed={unreadOnly}
                  className={`inline-flex min-h-[36px] items-center gap-1.5 rounded-full border px-3 py-1 font-mono text-[10px] font-medium transition ${
                    unreadOnly
                      ? "border-[#211C1D] bg-[#211C1D] text-[#F8FAF7]"
                      : "border-[#DEDCD6] bg-white text-[#564F51] hover:border-[#211C1D]"
                  }`}
                >
                  Unread only
                </button>
              </div>

              <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by severity">
                {SEVERITY_FILTERS.map((sev) => {
                  const active = severityFilter === sev;
                  return (
                    <button
                      key={sev}
                      type="button"
                      onClick={() => setSeverityFilter(sev)}
                      aria-pressed={active}
                      className={`min-h-[34px] rounded-full border px-3 py-1 font-mono text-[10px] font-medium uppercase tracking-wide transition ${
                        active
                          ? "border-[#211C1D] bg-[#FAE261] text-[#211C1D] shadow-tactile-sm"
                          : "border-[#DEDCD6] bg-white text-[#564F51] hover:border-[#211C1D]"
                      }`}
                    >
                      {sev}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Body */}
            <div className="flex-1 space-y-2.5 overflow-y-auto px-4 py-4 sm:px-5">
              {error && (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-[8px] border border-[#EB97AB] bg-[#FCE6EB] p-3 text-xs text-[#6C1630]"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span className="break-words">{error}</span>
                </div>
              )}

              {loading && notifications.length === 0 ? (
                <div className="rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] px-4 py-8 text-center font-mono text-xs text-[#746D70]">
                  Loading notifications…
                </div>
              ) : filtered.length === 0 ? (
                <div className="rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] px-4 py-10 text-center">
                  <div className="font-display text-sm font-semibold text-[#211C1D]">
                    {notifications.length === 0 ? "All quiet" : "No matching alerts"}
                  </div>
                  <p className="mt-1 text-xs text-[#746D70]">
                    {notifications.length === 0
                      ? "New incidents, cost anomalies, approvals, and verifications appear here live."
                      : "Try another severity filter or turn off Unread only."}
                  </p>
                </div>
              ) : (
                filtered.map((n) => {
                  const acked = Boolean(n.acknowledged_at);
                  const isBusy = acknowledgingIds.has(n.id);
                  const href = safeInternalLink(n, projectId);
                  return (
                    <article
                      key={n.id}
                      className={`rounded-[10px] border p-3.5 transition ${
                        acked
                          ? "border-[#DEDCD6] bg-[#F8FAF7]/80"
                          : "border-[#211C1D]/25 bg-white shadow-tactile-sm"
                      }`}
                    >
                      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <StatusBadge
                            status={severityBadgeStatus(n.severity)}
                            label={n.severity}
                            pulse={!acked && n.severity.toLowerCase() === "critical"}
                          />
                          {n.category && (
                            <span className="rounded-[4px] border border-[#DEDCD6] bg-[#F0F2ED] px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-[#564F51]">
                              {n.category}
                            </span>
                          )}
                        </div>
                        <time
                          dateTime={n.created_at}
                          className="font-mono text-[10px] text-[#746D70]"
                        >
                          {formatTimestamp(n.created_at)}
                        </time>
                      </div>

                      <h3 className="break-words text-sm font-semibold text-[#211C1D]">
                        {n.title}
                      </h3>
                      {n.body && (
                        <p className="mt-1 break-words text-xs leading-relaxed text-[#564F51]">
                          {n.body}
                        </p>
                      )}

                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[#DEDCD6]/80 pt-2.5">
                        <Link
                          href={href}
                          onClick={onClose}
                          className="inline-flex min-h-[34px] items-center gap-1 font-mono text-[11px] font-medium text-[#1E78A3] hover:text-[#211C1D]"
                        >
                          Open <ExternalLink className="h-3 w-3" />
                        </Link>

                        {acked ? (
                          <span className="inline-flex items-center gap-1 font-mono text-[10px] text-[#0A583D]">
                            <CheckCheck className="h-3.5 w-3.5" />
                            Acked
                            {n.acknowledged_by_type ? ` via ${n.acknowledged_by_type}` : ""}
                          </span>
                        ) : (
                          <button
                            type="button"
                            onClick={() => onAcknowledge(n.id)}
                            disabled={isBusy}
                            className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full border border-[#211C1D] bg-[#FAE261] px-3 py-1 font-mono text-[10px] font-medium text-[#211C1D] transition hover:bg-[#F3D845] disabled:opacity-50"
                          >
                            <Check className="h-3 w-3" />
                            {isBusy ? "Saving…" : "Acknowledge"}
                          </button>
                        )}
                      </div>
                    </article>
                  );
                })
              )}
            </div>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
