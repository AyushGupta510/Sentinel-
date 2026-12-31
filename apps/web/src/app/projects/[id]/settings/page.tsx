"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronRight,
  Clock,
  Copy,
  KeyRound,
  Laptop,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { PixelCompanion } from "@/components/PixelCompanion";
import {
  DashboardPageHeader,
  FolderSection,
  StatusBadge,
  TactileButton,
} from "@/components/ui/SentinelUI";
import {
  DESKTOP_EVENT_FILTERS,
  apiFetch,
  legacyPairDesktop,
  listDesktopDevices,
  revokeDesktopDevice,
  startDesktopPairing,
  updateDesktopDevice,
  type DesktopDevice,
  type DesktopPairStartResponse,
} from "@/lib/api";

const FILTER_LABELS: Record<string, string> = {
  incident: "Incidents",
  cost: "Cost",
  approval: "Approvals",
  verification: "Verification",
};

function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "Never";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 19).replace("T", " ");
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatCountdown(secondsLeft: number): string {
  const clamped = Math.max(0, Math.floor(secondsLeft));
  const mins = Math.floor(clamped / 60);
  const secs = clamped % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

async function copyText(text: string): Promise<boolean> {
  try {
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // fallback below
  }
  try {
    const el = document.createElement("textarea");
    el.value = text;
    el.setAttribute("readonly", "");
    el.style.position = "fixed";
    el.style.opacity = "0";
    document.body.appendChild(el);
    el.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(el);
    return ok;
  } catch {
    return false;
  }
}

export default function SettingsPage() {
  const { id } = useParams<{ id: string }>();
  const [onboarding, setOnboarding] = useState<any>(null);
  const [keys, setKeys] = useState<any[]>([]);
  const [newKeyValue, setNewKeyValue] = useState("");
  const [devices, setDevices] = useState<DesktopDevice[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [runbooks, setRunbooks] = useState<any[]>([]);
  const [rbTitle, setRbTitle] = useState("");
  const [rbContent, setRbContent] = useState("");
  const [repoUrl, setRepoUrl] = useState("");

  // Quick Connect SDK snippets & External integrations
  const [activeSnippetTab, setActiveSnippetTab] = useState<"python_sdk" | "typescript_sdk">(
    "python_sdk"
  );
  const [copiedSnippet, setCopiedSnippet] = useState(false);
  const [copiedInstall, setCopiedInstall] = useState(false);
  const [integrations, setIntegrations] = useState<any[]>([]);
  const [intProvider, setIntProvider] = useState("github");
  const [intToken, setIntToken] = useState("");
  const [intBusy, setIntBusy] = useState(false);
  const [intNotice, setIntNotice] = useState<string | null>(null);

  const [pageError, setPageError] = useState<string | null>(null);
  const [desktopError, setDesktopError] = useState<string | null>(null);
  const [desktopLoading, setDesktopLoading] = useState(false);

  // Pairing code flow (primary)
  const [pairDeviceName, setPairDeviceName] = useState("Sentinel Desktop");
  const [pairFilters, setPairFilters] = useState<string[]>([...DESKTOP_EVENT_FILTERS]);
  const [pairExpiryDays, setPairExpiryDays] = useState(30);
  const [pairingSession, setPairingSession] = useState<DesktopPairStartResponse | null>(null);
  const [pairBusy, setPairBusy] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState<number>(0);
  const [copiedCode, setCopiedCode] = useState(false);

  // Legacy env token fallback (collapsed secondary)
  const [showLegacyFallback, setShowLegacyFallback] = useState(false);
  const [newPairingToken, setNewPairingToken] = useState("");
  const [legacyBusy, setLegacyBusy] = useState(false);
  const [copiedToken, setCopiedToken] = useState(false);

  // Per-device mutation states
  const [deviceBusyIds, setDeviceBusyIds] = useState<Set<string>>(() => new Set());
  const [confirmRevokeId, setConfirmRevokeId] = useState<string | null>(null);

  const loadDevices = useCallback(async () => {
    setDesktopLoading(true);
    try {
      const list = await listDesktopDevices();
      setDevices(Array.isArray(list) ? list : []);
    } catch (err) {
      setDesktopError(
        err instanceof Error ? err.message : "Failed to load paired desktop devices."
      );
    } finally {
      setDesktopLoading(false);
    }
  }, []);

  const load = useCallback(async () => {
    setPageError(null);
    const results = await Promise.allSettled([
      apiFetch(`/api/v1/projects/${id}/onboarding`),
      apiFetch(`/api/v1/projects/${id}/api-keys`),
      listDesktopDevices(),
      apiFetch(`/api/v1/projects/${id}/audit-logs?limit=25`),
      apiFetch(`/api/v1/projects/${id}/runbooks`),
      apiFetch(`/api/v1/projects/${id}/integrations`),
    ]);

    const errors: string[] = [];

    if (results[0].status === "fulfilled") {
      setOnboarding(results[0].value);
      setRepoUrl(results[0].value?.project?.repo_url || "");
    } else {
      errors.push("onboarding details");
    }

    if (results[1].status === "fulfilled") {
      setKeys(Array.isArray(results[1].value) ? results[1].value : []);
    } else {
      errors.push("API keys");
    }

    if (results[2].status === "fulfilled") {
      setDevices(Array.isArray(results[2].value) ? results[2].value : []);
      setDesktopError(null);
    } else {
      const reason = results[2].reason;
      setDesktopError(
        reason instanceof Error ? reason.message : "Failed to load paired desktop devices."
      );
    }

    if (results[3].status === "fulfilled") {
      setAuditLogs(Array.isArray(results[3].value) ? results[3].value : []);
    } else {
      errors.push("audit logs");
    }

    if (results[4].status === "fulfilled") {
      setRunbooks(Array.isArray(results[4].value) ? results[4].value : []);
    } else {
      errors.push("runbooks");
    }

    if (results[5].status === "fulfilled") {
      setIntegrations(Array.isArray(results[5].value) ? results[5].value : []);
    } else {
      errors.push("integrations");
    }

    if (errors.length > 0) {
      setPageError(`Failed to load ${errors.join(", ")}. Please refresh and try again.`);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  // Listen to live WS device updates dispatched by AppShell
  useEffect(() => {
    function onDeviceUpdated(ev: Event) {
      const detail = (ev as CustomEvent).detail;
      if (!detail || typeof detail !== "object" || !detail.device_id) {
        void loadDevices();
        return;
      }
      setDevices((prev) => {
        const exists = prev.some((d) => d.id === detail.device_id);
        if (!exists) {
          void loadDevices();
          return prev;
        }
        return prev.map((d) =>
          d.id === detail.device_id
            ? {
                ...d,
                enabled: detail.enabled !== undefined ? Boolean(detail.enabled) : d.enabled,
                paused: detail.paused !== undefined ? Boolean(detail.paused) : d.paused,
                event_filters: Array.isArray(detail.event_filters)
                  ? detail.event_filters
                  : d.event_filters,
              }
            : d
        );
      });
    }
    window.addEventListener("sentinel:device-updated", onDeviceUpdated);
    return () => window.removeEventListener("sentinel:device-updated", onDeviceUpdated);
  }, [loadDevices]);

  // Live countdown timer for pairing code
  useEffect(() => {
    if (!pairingSession?.expires_at) {
      setSecondsLeft(0);
      return;
    }
    const updateRemaining = () => {
      const target = new Date(pairingSession.expires_at).getTime();
      if (Number.isNaN(target)) {
        setSecondsLeft(0);
        return;
      }
      setSecondsLeft(Math.max(0, Math.ceil((target - Date.now()) / 1000)));
    };
    updateRemaining();
    const timer = window.setInterval(updateRemaining, 1000);
    return () => window.clearInterval(timer);
  }, [pairingSession]);

  const pairingExpired = useMemo(
    () => Boolean(pairingSession) && secondsLeft <= 0,
    [pairingSession, secondsLeft]
  );

  function setDeviceBusy(deviceId: string, busy: boolean) {
    setDeviceBusyIds((prev) => {
      const next = new Set(prev);
      if (busy) next.add(deviceId);
      else next.delete(deviceId);
      return next;
    });
  }

  async function createKey() {
    setPageError(null);
    try {
      const res = await apiFetch(`/api/v1/projects/${id}/api-keys`, {
        method: "POST",
        body: JSON.stringify({ name: "sdk-key", scopes: ["ingest"] }),
      });
      setNewKeyValue(res.api_key);
      await load();
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to create API key.");
    }
  }

  async function rotateKey(keyId: string) {
    setPageError(null);
    try {
      const res = await apiFetch(`/api/v1/projects/${id}/api-keys/${keyId}/rotate`, {
        method: "POST",
      });
      setNewKeyValue(res.api_key);
      await load();
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to rotate API key.");
    }
  }

  async function revokeKey(keyId: string) {
    setPageError(null);
    try {
      await apiFetch(`/api/v1/projects/${id}/api-keys/${keyId}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to revoke API key.");
    }
  }

  function toggleInitialFilter(filter: string) {
    setPairFilters((prev) =>
      prev.includes(filter) ? prev.filter((f) => f !== filter) : [...prev, filter]
    );
  }

  async function handleStartPairing() {
    setDesktopError(null);
    setPairBusy(true);
    setCopiedCode(false);
    try {
      const res = await startDesktopPairing({
        device_name: pairDeviceName.trim() || "Sentinel Desktop",
        event_filters: pairFilters,
        expires_in_days: pairExpiryDays,
      });
      setPairingSession(res);
    } catch (err) {
      setDesktopError(
        err instanceof Error ? err.message : "Could not generate a pairing code."
      );
    } finally {
      setPairBusy(false);
    }
  }

  async function handleLegacyPair() {
    setDesktopError(null);
    setLegacyBusy(true);
    setCopiedToken(false);
    try {
      const res = await legacyPairDesktop({
        device_name: pairDeviceName.trim() || "Sentinel Desktop (token)",
        event_filters: pairFilters,
      });
      setNewPairingToken(res.pairing_token);
      await loadDevices();
    } catch (err) {
      setDesktopError(
        err instanceof Error ? err.message : "Could not create a manual pairing token."
      );
    } finally {
      setLegacyBusy(false);
    }
  }

  async function handleTogglePause(dev: DesktopDevice) {
    setDesktopError(null);
    setDeviceBusy(dev.id, true);
    try {
      const nextPaused = !dev.paused;
      await updateDesktopDevice(dev.id, { paused: nextPaused });
      setDevices((prev) =>
        prev.map((item) => (item.id === dev.id ? { ...item, paused: nextPaused } : item))
      );
    } catch (err) {
      setDesktopError(
        err instanceof Error ? err.message : "Failed to update device pause state."
      );
      await loadDevices();
    } finally {
      setDeviceBusy(dev.id, false);
    }
  }

  async function handleToggleDeviceFilter(dev: DesktopDevice, filter: string) {
    setDesktopError(null);
    setDeviceBusy(dev.id, true);
    const current = Array.isArray(dev.event_filters) ? dev.event_filters : [];
    const nextFilters = current.includes(filter)
      ? current.filter((f) => f !== filter)
      : [...current, filter];
    try {
      await updateDesktopDevice(dev.id, { event_filters: nextFilters });
      setDevices((prev) =>
        prev.map((item) =>
          item.id === dev.id ? { ...item, event_filters: nextFilters } : item
        )
      );
    } catch (err) {
      setDesktopError(
        err instanceof Error ? err.message : "Failed to update event filters."
      );
      await loadDevices();
    } finally {
      setDeviceBusy(dev.id, false);
    }
  }

  async function handleRevokeDevice(dev: DesktopDevice) {
    setDesktopError(null);
    setDeviceBusy(dev.id, true);
    try {
      await revokeDesktopDevice(dev.id);
      setDevices((prev) => prev.filter((item) => item.id !== dev.id));
      setConfirmRevokeId(null);
    } catch (err) {
      setDesktopError(err instanceof Error ? err.message : "Failed to revoke device.");
      await loadDevices();
    } finally {
      setDeviceBusy(dev.id, false);
    }
  }

  async function analyzeRepo() {
    setPageError(null);
    try {
      const res = await apiFetch(`/api/v1/projects/${id}/github/analyze`, {
        method: "POST",
        body: JSON.stringify({ repo_url: repoUrl }),
      });
      if (res?.error) {
        setPageError(String(res.error));
      }
      await load();
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to analyze repository.");
    }
  }

  async function saveIntegration(e: React.FormEvent) {
    e.preventDefault();
    setPageError(null);
    setIntNotice(null);
    setIntBusy(true);
    try {
      const credentials: Record<string, string> = {};
      if (intToken.trim()) {
        credentials.token = intToken.trim();
        if (intProvider === "langfuse") credentials.secret_key = intToken.trim();
      }
      await apiFetch(`/api/v1/projects/${id}/integrations/${intProvider}`, {
        method: "POST",
        body: JSON.stringify({
          credentials,
          permissions: ["read_only"],
          config: {},
        }),
      });
      setIntToken("");
      setIntNotice(`Saved ${intProvider} connection (encrypted at rest).`);
      await load();
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to save integration.");
    } finally {
      setIntBusy(false);
    }
  }

  function currentInstallCmd(): string {
    const install = onboarding?.snippets?.install;
    if (!install) return "";
    return activeSnippetTab === "python_sdk" ? install.python || "" : install.typescript || "";
  }

  function currentSnippetText(): string {
    const s = onboarding?.snippets;
    if (!s) return "";
    return s[activeSnippetTab] || "";
  }

  async function handleCopyInstall() {
    const cmd = currentInstallCmd();
    if (!cmd) return;
    const ok = await copyText(cmd);
    if (ok) {
      setCopiedInstall(true);
      setTimeout(() => setCopiedInstall(false), 1800);
    }
  }

  async function handleCopySnippet() {
    const txt = currentSnippetText();
    if (!txt) return;
    const ok = await copyText(txt);
    if (ok) {
      setCopiedSnippet(true);
      setTimeout(() => setCopiedSnippet(false), 1800);
    }
  }

  async function addRunbook(e: React.FormEvent) {
    e.preventDefault();
    setPageError(null);
    try {
      await apiFetch(`/api/v1/projects/${id}/runbooks`, {
        method: "POST",
        body: JSON.stringify({ title: rbTitle, content: rbContent }),
      });
      setRbTitle("");
      setRbContent("");
      await load();
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to index runbook.");
    }
  }

  return (
    <AppShell projectId={id}>
      <DashboardPageHeader
        eyebrow="Security & Integrations"
        tone="yellow"
        title="Security,"
        highlight="keys & companion"
        subtitle="API keys, desktop companion pairing, repository analysis, RAG runbooks, and audit history."
        rightVisual={<PixelCompanion catId="sentinel" state="idle" size={56} showProp={false} />}
      />

      {pageError && (
        <div
          role="alert"
          className="mb-5 flex items-start gap-2 rounded-[10px] border border-[#EB97AB] bg-[#FCE6EB] px-4 py-3 text-xs text-[#6C1630]"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span className="min-w-0 break-words">{pageError}</span>
        </div>
      )}

      {/* Desktop Companion Pairing & Connected Devices */}
      <FolderSection
        tab="Desktop companion"
        tabTone="mint"
        className="mb-6"
        bodyClassName="space-y-5 p-4 sm:p-5"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex min-w-0 items-center gap-3">
            <PixelCompanion catId="luna" state="success" size={44} showProp={false} />
            <div className="min-w-0">
              <div className="font-display text-base font-semibold text-[#211C1D]">
                Pair your desktop companion
              </div>
              <p className="mt-0.5 text-xs text-[#564F51]">
                Generate a short-lived code and enter it in the Sentinel Tauri desktop app — no
                environment variables required.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={loadDevices}
            disabled={desktopLoading}
            className="btn-secondary min-h-[38px] px-3 py-1.5 text-[11px]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${desktopLoading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>

        {desktopError && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-[8px] border border-[#EB97AB] bg-[#FCE6EB] px-3.5 py-2.5 text-xs text-[#6C1630]"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span className="min-w-0 flex-1 break-words">{desktopError}</span>
            <button
              type="button"
              onClick={() => setDesktopError(null)}
              className="rounded p-0.5 hover:bg-[#F2A8B8]/40"
              aria-label="Dismiss error"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        {/* Pair New Desktop Controls */}
        <div className="rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] p-4">
          <div className="grid gap-3 sm:grid-cols-[1fr_auto_auto] sm:items-end">
            <label className="block min-w-0">
              <span className="mono-label mb-1 block text-[10px] uppercase text-[#746D70]">
                Device name
              </span>
              <input
                className="input min-h-[40px]"
                value={pairDeviceName}
                onChange={(e) => setPairDeviceName(e.target.value)}
                placeholder="e.g. Work Laptop"
                maxLength={120}
              />
            </label>
            <label className="block">
              <span className="mono-label mb-1 block text-[10px] uppercase text-[#746D70]">
                Token expiry
              </span>
              <select
                className="input min-h-[40px]"
                value={pairExpiryDays}
                onChange={(e) => setPairExpiryDays(Number(e.target.value))}
              >
                <option value={7}>7 days</option>
                <option value={30}>30 days</option>
                <option value={90}>90 days</option>
              </select>
            </label>
            <TactileButton
              variant="dark"
              onClick={handleStartPairing}
              disabled={pairBusy}
              className="min-h-[40px] w-full sm:w-auto"
            >
              <Laptop className="h-3.5 w-3.5" />
              {pairBusy ? "Generating…" : "Pair New Desktop"}
            </TactileButton>
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-2">
            <span className="mono-label text-[10px] uppercase text-[#746D70]">
              Default alerts:
            </span>
            {DESKTOP_EVENT_FILTERS.map((filter) => {
              const checked = pairFilters.includes(filter);
              return (
                <label
                  key={filter}
                  className={`inline-flex min-h-[34px] cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1 font-mono text-[10px] font-medium transition ${
                    checked
                      ? "border-[#211C1D] bg-white text-[#211C1D]"
                      : "border-[#DEDCD6] bg-transparent text-[#746D70]"
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleInitialFilter(filter)}
                    className="h-3.5 w-3.5 accent-[#211C1D]"
                  />
                  {FILTER_LABELS[filter] || filter}
                </label>
              );
            })}
          </div>

          {/* Active pairing code card */}
          {pairingSession && (
            <div
              className={`mt-4 rounded-[10px] border p-4 ${
                pairingExpired
                  ? "border-[#EB97AB] bg-[#FCE6EB]"
                  : "border-[#0F8E62] bg-[#E3F6EE]"
              }`}
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="mono-label text-[10px] font-semibold uppercase tracking-wider text-[#0A583D]">
                    {pairingExpired ? "Pairing code expired" : "One-time pairing code"}
                  </div>
                  <div
                    className={`mt-1 break-all font-mono text-2xl font-bold tracking-[0.12em] sm:text-3xl ${
                      pairingExpired ? "text-[#6C1630] line-through" : "text-[#211C1D]"
                    }`}
                  >
                    {pairingSession.pairing_code}
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-2 font-mono text-[11px] text-[#0A583D]">
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5" />
                      {pairingExpired
                        ? "Expired — generate a new code"
                        : `Expires in ${formatCountdown(secondsLeft)}`}
                    </span>
                    <span className="text-[#564F51]">· Single-use</span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {!pairingExpired && (
                    <button
                      type="button"
                      onClick={async () => {
                        const ok = await copyText(pairingSession.pairing_code);
                        if (ok) {
                          setCopiedCode(true);
                          window.setTimeout(() => setCopiedCode(false), 2000);
                        }
                      }}
                      className="btn-primary min-h-[38px]"
                    >
                      {copiedCode ? (
                        <>
                          <Check className="h-3.5 w-3.5" /> Copied
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" /> Copy code
                        </>
                      )}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={handleStartPairing}
                    disabled={pairBusy}
                    className="btn-secondary min-h-[38px]"
                  >
                    <RefreshCw className="h-3.5 w-3.5" /> New code
                  </button>
                  <button
                    type="button"
                    onClick={() => setPairingSession(null)}
                    className="btn-secondary min-h-[38px] px-2.5"
                    aria-label="Dismiss pairing code"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              <ol className="mt-3 list-decimal space-y-1 pl-5 text-xs text-[#211C1D]">
                <li>Open the Sentinel Desktop companion app on your computer.</li>
                <li>
                  Click the cat companion and select <strong>Pair Companion</strong> (or open{" "}
                  <strong>Settings → Connection</strong>).
                </li>
                <li>
                  Enter this API URL if prompted, paste{" "}
                  <code className="rounded bg-white/80 px-1 font-mono font-semibold">
                    {pairingSession.pairing_code}
                  </code>
                  , and click <strong>Connect</strong>.
                </li>
              </ol>
            </div>
          )}

          {/* Optional collapsible legacy env-token fallback */}
          <div className="mt-3 border-t border-[#DEDCD6] pt-3">
            <button
              type="button"
              onClick={() => setShowLegacyFallback((v) => !v)}
              aria-expanded={showLegacyFallback}
              className="inline-flex min-h-[32px] items-center gap-1.5 font-mono text-[10px] font-medium uppercase tracking-wider text-[#746D70] hover:text-[#211C1D]"
            >
              {showLegacyFallback ? (
                <ChevronDown className="h-3.5 w-3.5" />
              ) : (
                <ChevronRight className="h-3.5 w-3.5" />
              )}
              Advanced: manual env token (optional)
            </button>
            {showLegacyFallback && (
              <div className="mt-2.5 space-y-2.5 rounded-[8px] border border-[#DEDCD6] bg-white p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-[11px] text-[#564F51]">
                    For scripted or legacy CLI setups that set{" "}
                    <code className="font-mono">SENTINEL_DEVICE_TOKEN</code> directly.
                  </p>
                  <button
                    type="button"
                    onClick={handleLegacyPair}
                    disabled={legacyBusy}
                    className="btn-secondary min-h-[36px] text-[11px]"
                  >
                    {legacyBusy ? "Generating…" : "Generate raw token"}
                  </button>
                </div>
                {newPairingToken && (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-[8px] border border-[#1E78A3] bg-[#E8F6FC] p-2.5 text-xs text-[#0D415A]">
                    <div className="min-w-0 flex-1 break-all">
                      Set <code className="font-mono">SENTINEL_DEVICE_TOKEN</code>:{" "}
                      <code className="font-mono font-semibold">{newPairingToken}</code>
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        const ok = await copyText(newPairingToken);
                        if (ok) {
                          setCopiedToken(true);
                          window.setTimeout(() => setCopiedToken(false), 2000);
                        }
                      }}
                      className="btn-secondary min-h-[34px] px-2.5 py-1 text-[10px]"
                    >
                      {copiedToken ? "Copied" : "Copy"}
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Connected Devices */}
        <div className="space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="mono-label text-[11px] font-semibold uppercase tracking-wider text-[#564F51]">
              Connected devices ({devices.length})
            </h3>
          </div>

          {devices.length === 0 ? (
            <div className="rounded-[10px] border border-dashed border-[#DEDCD6] bg-[#F8FAF7] px-4 py-6 text-center text-xs text-[#746D70]">
              No desktop companions paired yet. Click <strong>Pair New Desktop</strong> above to get
              started.
            </div>
          ) : (
            <div className="space-y-3">
              {devices.map((dev) => {
                const isBusy = deviceBusyIds.has(dev.id);
                const isRevoked = Boolean(dev.revoked_at) || !dev.enabled;
                const isOnline = Boolean(dev.online);
                const isConfirmingRevoke = confirmRevokeId === dev.id;
                const filters = Array.isArray(dev.event_filters) ? dev.event_filters : [];
                const expiresMs = dev.expires_at ? new Date(dev.expires_at).getTime() : NaN;
                const isTokenExpired = !Number.isNaN(expiresMs) && expiresMs <= Date.now();

                return (
                  <div
                    key={dev.id}
                    className="rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] p-3.5 sm:p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0 space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="break-words font-display text-sm font-semibold text-[#211C1D]">
                            {dev.device_name}
                          </span>
                          <span className="rounded-full border border-[#DEDCD6] bg-white px-2 py-0.5 font-mono text-[10px] uppercase text-[#564F51]">
                            {dev.platform || "desktop"}
                          </span>
                          <StatusBadge
                            status={isOnline ? "healthy" : "idle"}
                            label={isOnline ? "Online" : "Offline"}
                            pulse={isOnline}
                          />
                          {dev.paused && !isRevoked && (
                            <StatusBadge status="warning" label="Paused" />
                          )}
                          {isRevoked && <StatusBadge status="critical" label="Disabled" />}
                          {isTokenExpired && !isRevoked && (
                            <StatusBadge status="critical" label="Expired" />
                          )}
                        </div>
                        <div className="flex flex-wrap gap-x-4 gap-y-1 font-mono text-[10px] text-[#746D70]">
                          <span>Last seen: {formatDateTime(dev.last_seen_at)}</span>
                          <span>
                            Expires:{" "}
                            <span className={isTokenExpired ? "font-semibold text-[#6C1630]" : ""}>
                              {dev.expires_at ? formatDateTime(dev.expires_at) : "Never"}
                            </span>
                          </span>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        {!isRevoked && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => handleTogglePause(dev)}
                            className="btn-secondary min-h-[38px] px-3 py-1.5 text-[11px]"
                          >
                            {dev.paused ? (
                              <>
                                <Play className="h-3.5 w-3.5" /> Resume
                              </>
                            ) : (
                              <>
                                <Pause className="h-3.5 w-3.5" /> Pause
                              </>
                            )}
                          </button>
                        )}

                        {isConfirmingRevoke ? (
                          <div className="flex flex-wrap items-center gap-1.5">
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => handleRevokeDevice(dev)}
                              className="inline-flex min-h-[38px] items-center gap-1 rounded-full border border-[#6C1630] bg-[#FCE6EB] px-3 py-1.5 font-mono text-[11px] font-medium text-[#6C1630] transition hover:bg-[#F2A8B8] disabled:opacity-50"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                              {isBusy ? "Revoking…" : "Confirm revoke"}
                            </button>
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => setConfirmRevokeId(null)}
                              className="btn-secondary min-h-[38px] px-3 py-1.5 text-[11px]"
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => setConfirmRevokeId(dev.id)}
                            className="btn-secondary min-h-[38px] border-[#EB97AB] px-3 py-1.5 text-[11px] text-[#6C1630] hover:border-[#6C1630] hover:bg-[#FCE6EB]"
                          >
                            <Trash2 className="h-3.5 w-3.5" /> Revoke
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Per-device event filters */}
                    <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[#DEDCD6]/80 pt-3">
                      <span className="mono-label text-[10px] uppercase text-[#746D70]">
                        Events:
                      </span>
                      {DESKTOP_EVENT_FILTERS.map((filter) => {
                        const checked = filters.includes(filter);
                        return (
                          <label
                            key={filter}
                            className={`inline-flex min-h-[34px] cursor-pointer items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[10px] font-medium transition ${
                              checked
                                ? "border-[#211C1D] bg-white text-[#211C1D]"
                                : "border-[#DEDCD6] bg-transparent text-[#746D70]"
                            } ${isBusy || isRevoked ? "pointer-events-none opacity-60" : ""}`}
                          >
                            <input
                              type="checkbox"
                              checked={checked}
                              disabled={isBusy || isRevoked}
                              onChange={() => handleToggleDeviceFilter(dev, filter)}
                              className="h-3.5 w-3.5 accent-[#211C1D]"
                            />
                            {FILTER_LABELS[filter] || filter}
                          </label>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </FolderSection>

      {/* Quick Connect: Sentinel SDK Integration (SDK-only) */}
      <FolderSection
        tab="Quick connect · Sentinel SDK"
        tabTone="mint"
        className="mb-6"
        bodyClassName="space-y-4 p-4 sm:p-5"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <div className="font-display text-sm font-semibold text-[#211C1D]">
              Integrate via Sentinel SDK (Python or TypeScript)
            </div>
            <p className="max-w-2xl text-xs text-[#564F51]">
              Sentinel integrates exclusively through the lightweight Python and TypeScript SDKs.
              Your LLM provider keys stay inside your app — Sentinel only receives redacted telemetry
              events authenticated with <code className="font-mono">X-Sentinel-API-Key</code>.
            </p>
          </div>
          <StatusBadge
            status={onboarding?.has_telemetry ? "healthy" : "idle"}
            label={onboarding?.has_telemetry ? "Telemetry live" : "Waiting for first event"}
          />
        </div>

        {/* 3-step onboarding checklist */}
        <div className="grid gap-2.5 sm:grid-cols-3">
          {[
            ["1. Create key", "Generate a scoped snt_... key in Project API keys below and set SENTINEL_API_KEY."],
            ["2. Install SDK", "Install the Python or TypeScript SDK package shown below in your app."],
            ["3. Wrap LLM calls", "Track calls with sentinel.track(...) — metrics, tokens, latency, and errors flow live."],
          ].map(([title, desc]) => (
            <div
              key={title}
              className="rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3 py-2.5 text-xs"
            >
              <div className="font-mono text-[10px] font-semibold uppercase text-[#211C1D]">{title}</div>
              <div className="mt-0.5 text-[11px] text-[#564F51]">{desc}</div>
            </div>
          ))}
        </div>

        {/* SDK Language Tabs */}
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              ["python_sdk", "Python SDK"],
              ["typescript_sdk", "TypeScript SDK"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setActiveSnippetTab(key)}
              className={`rounded-full border px-3 py-1.5 font-mono text-[10px] font-semibold transition ${
                activeSnippetTab === key
                  ? "border-[#211C1D] bg-[#211C1D] text-white"
                  : "border-[#DEDCD6] bg-[#F8FAF7] text-[#564F51] hover:border-[#211C1D]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Install Command */}
        {currentInstallCmd() && (
          <div className="flex flex-wrap items-center gap-2 rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] px-3.5 py-2.5">
            <span className="mono-label text-[10px] uppercase text-[#746D70]">Install:</span>
            <code className="min-w-0 flex-1 break-all rounded-[6px] border border-[#DEDCD6] bg-white px-3 py-1.5 font-mono text-[11px] text-[#211C1D]">
              {currentInstallCmd()}
            </code>
            <button
              type="button"
              onClick={handleCopyInstall}
              className="btn-secondary min-h-[34px] px-3 py-1 text-[10px]"
            >
              {copiedInstall ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
              {copiedInstall ? "Copied" : "Copy"}
            </button>
          </div>
        )}

        <div className="relative rounded-[10px] border border-[#211C1D] bg-[#191618] p-4">
          <button
            type="button"
            onClick={handleCopySnippet}
            className="absolute right-3 top-3 inline-flex items-center gap-1 rounded-full border border-white/25 bg-white/10 px-2.5 py-1 font-mono text-[10px] font-medium text-white transition hover:bg-white/20"
          >
            {copiedSnippet ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
            {copiedSnippet ? "Copied" : "Copy"}
          </button>
          <pre className="overflow-x-auto pr-16 font-mono text-[11px] leading-relaxed text-[#F5F2EA]">
            {currentSnippetText() || "Loading SDK snippets…"}
          </pre>
        </div>

        {/* Deployment & Error Webhook URLs */}
        {onboarding?.snippets?.webhooks && (
          <details className="rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] px-3.5 py-2.5 text-xs">
            <summary className="cursor-pointer font-mono text-[10px] font-semibold uppercase text-[#211C1D]">
              Deployment & error webhooks (GitHub, Vercel, Sentry)
            </summary>
            <div className="mt-2.5 space-y-1.5">
              {Object.entries(onboarding.snippets.webhooks).map(([name, url]) => (
                <div key={name} className="flex flex-wrap items-center gap-2">
                  <span className="w-16 font-mono text-[10px] font-semibold uppercase text-[#211C1D]">{name}</span>
                  <code className="min-w-0 flex-1 break-all font-mono text-[11px] text-[#564F51]">
                    {String(url)}
                  </code>
                </div>
              ))}
            </div>
          </details>
        )}
      </FolderSection>

      {/* Project API keys */}
      <div className="mb-6 grid gap-4 lg:grid-cols-2">
        <FolderSection tab="Project API keys" tabTone="sky" bodyClassName="space-y-3 p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="flex items-center gap-2 text-sm font-medium text-[#211C1D]">
              <KeyRound className="h-4 w-4 text-[#1E78A3]" /> Scoped ingest keys
            </span>
            <TactileButton variant="yellow" size="sm" onClick={createKey}>
              <Plus className="h-3.5 w-3.5" /> New key
            </TactileButton>
          </div>
          {newKeyValue && (
            <div className="rounded-[8px] border border-[#0F8E62] bg-[#E3F6EE] p-2.5 text-xs text-[#0A583D]">
              Copy now (shown once): <code className="break-all font-mono">{newKeyValue}</code>
            </div>
          )}
          <div className="space-y-2 text-xs">
            {keys.map((k) => (
              <div
                key={k.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3 py-2.5"
              >
                <div className="min-w-0">
                  <div className="break-words font-medium text-[#211C1D]">
                    {k.name} · <code className="font-mono text-[#746D70]">{k.key_prefix}…</code>
                  </div>
                  <div className="mt-1">
                    <StatusBadge
                      status={k.revoked_at ? "critical" : "healthy"}
                      label={k.revoked_at ? "Revoked" : "Active"}
                    />
                  </div>
                </div>
                {!k.revoked_at && (
                  <div className="flex gap-1.5">
                    <button
                      className="btn-secondary min-h-[36px] min-w-[36px] px-2.5 py-1.5 text-xs"
                      onClick={() => rotateKey(k.id)}
                      title="Rotate"
                      aria-label={`Rotate ${k.name}`}
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                    </button>
                    <button
                      className="btn-secondary min-h-[36px] min-w-[36px] border-[#EB97AB] px-2.5 py-1.5 text-xs text-[#6C1630]"
                      onClick={() => revokeKey(k.id)}
                      title="Revoke"
                      aria-label={`Revoke ${k.name}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </FolderSection>

        <FolderSection
          tab="Repository analysis (read-only · never reads .env)"
          tabTone="peach"
          bodyClassName="space-y-3 p-4 sm:p-5"
        >
          <div className="flex flex-wrap gap-2.5 sm:flex-nowrap">
            <input
              className="input min-w-0"
              placeholder="GitHub repo URL or local path"
              value={repoUrl}
              onChange={(e) => setRepoUrl(e.target.value)}
            />
            <TactileButton variant="yellow" onClick={analyzeRepo} className="w-full sm:w-auto">
              Analyze
            </TactileButton>
          </div>
          {onboarding?.latest_analysis && (
            <div className="rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] p-3.5 text-xs text-[#564F51]">
              <div className="break-words font-medium text-[#211C1D]">
                {onboarding.latest_analysis.framework} ({onboarding.latest_analysis.language}) ·{" "}
                {onboarding.latest_analysis.deployment_target}
              </div>
              <div className="mt-1 break-words">{onboarding.latest_analysis.summary}</div>
              {Array.isArray(onboarding.latest_analysis.files_scanned) &&
                onboarding.latest_analysis.files_scanned.length > 0 && (
                  <div className="mt-2 font-mono text-[10px] text-[#746D70]">
                    Scanned: {onboarding.latest_analysis.files_scanned.join(", ")}
                  </div>
                )}
            </div>
          )}
        </FolderSection>
      </div>

      {/* External Provider Integrations (encrypted credentials per project) */}
      <FolderSection
        tab="External integrations (encrypted per project)"
        tabTone="sky"
        className="mb-6"
        bodyClassName="space-y-4 p-4 sm:p-5"
      >
        <p className="text-xs text-[#564F51]">
          Store a read-only GitHub token (for private repos) or provider token for Vercel, Sentry, or Langfuse.
          Credentials are encrypted with Fernet and never returned in API responses.
        </p>
        {intNotice && (
          <div className="rounded-[8px] border border-[#0F8E62] bg-[#E3F6EE] px-3 py-2 text-xs text-[#0A583D]">
            {intNotice}
          </div>
        )}
        <form onSubmit={saveIntegration} className="grid gap-2.5 sm:grid-cols-[180px_1fr_auto]">
          <select
            className="input"
            value={intProvider}
            onChange={(e) => setIntProvider(e.target.value)}
          >
            <option value="github">GitHub (private repos)</option>
            <option value="vercel">Vercel</option>
            <option value="sentry">Sentry</option>
            <option value="langfuse">Langfuse</option>
          </select>
          <input
            className="input"
            type="password"
            placeholder="Token / secret (stored encrypted)"
            value={intToken}
            onChange={(e) => setIntToken(e.target.value)}
          />
          <TactileButton variant="dark" type="submit" disabled={intBusy}>
            {intBusy ? "Saving…" : "Save"}
          </TactileButton>
        </form>
        {integrations.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {integrations.map((conn) => (
              <div
                key={conn.id}
                className="inline-flex items-center gap-2 rounded-full border border-[#DEDCD6] bg-[#F8FAF7] px-3 py-1 font-mono text-[11px] text-[#211C1D]"
              >
                <span className="font-semibold uppercase">{conn.provider}</span>
                <StatusBadge status={conn.status === "connected" ? "healthy" : "warning"} label={conn.status} />
              </div>
            ))}
          </div>
        )}
      </FolderSection>

      <FolderSection
        tab="RAG runbooks"
        tabTone="lavender"
        className="mb-6"
        bodyClassName="space-y-3 p-4 sm:p-5"
      >
        <form onSubmit={addRunbook} className="space-y-2.5">
          <input
            className="input"
            required
            placeholder="Runbook title"
            value={rbTitle}
            onChange={(e) => setRbTitle(e.target.value)}
          />
          <textarea
            className="input min-h-[84px]"
            required
            placeholder="Troubleshooting steps, thresholds, fallback instructions..."
            value={rbContent}
            onChange={(e) => setRbContent(e.target.value)}
          />
          <TactileButton variant="dark" size="sm" type="submit">
            Index runbook
          </TactileButton>
        </form>
        <div className="space-y-2 text-xs">
          {runbooks.map((r) => (
            <div
              key={r.id}
              className="rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3.5 py-2.5"
            >
              <div className="break-words font-medium text-[#211C1D]">{r.title}</div>
              <div className="mt-0.5 break-words text-[#564F51]">{r.content_preview}</div>
            </div>
          ))}
        </div>
      </FolderSection>

      <FolderSection tab="Immutable audit history" tabTone="pink" bodyClassName="space-y-1.5 p-4 sm:p-5">
        {auditLogs.map((a) => (
          <div
            key={a.id}
            className="flex flex-wrap justify-between gap-2 rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3.5 py-2 font-mono text-[11px]"
          >
            <span className="break-all font-medium text-[#1E78A3]">{a.action}</span>
            <span className="text-[#746D70]">
              {a.actor_type} · {String(a.created_at || "").slice(0, 19).replace("T", " ")}
            </span>
          </div>
        ))}
      </FolderSection>
    </AppShell>
  );
}
