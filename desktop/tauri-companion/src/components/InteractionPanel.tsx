import React, { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowUpRight,
  Bell,
  Check,
  ExternalLink,
  KeyRound,
  Moon,
  Settings,
  Sun,
  X,
} from "lucide-react";
import { type DesktopAskLink, type PairClaimResponse } from "../lib/desktopClient";
import { type AssistantBadgeSource, formatAssistantSourceLabel } from "../lib/groundedAnswers";
import { type BubbleItem } from "../lib/notificationController";
import { type CompanionSettings } from "../lib/settings";
import { type CatState } from "../lib/stateMachine";
import { ASTRONAUT_CATS, type CatId, UNIVERSE_COLORS } from "../lib/universe";
import { PairingView } from "./PairingView";
import { SettingsView } from "./SettingsView";

export interface ChatEntry {
  id: string;
  role: "user" | "bot";
  text: string;
  source?: AssistantBadgeSource;
  links?: Array<string | DesktopAskLink>;
}

export type PanelTab = "chat" | "notifications" | "settings" | "pair";

const SEVERITY_COLORS: Record<string, string> = {
  critical: UNIVERSE_COLORS.coralPink,
  warning: UNIVERSE_COLORS.sunsetOrange,
  success: UNIVERSE_COLORS.softMint,
  info: UNIVERSE_COLORS.electricCyan,
};

interface InteractionPanelProps {
  catId: CatId;
  catState: CatState;
  accentColor: string;
  activityLabel: string;
  connectionLabel: string;
  quietMode: boolean;
  paired: boolean;
  devicePaused: boolean;
  deviceName: string;
  platform: string;
  authError: string | null;
  unacknowledgedCritical: BubbleItem | null;
  history: BubbleItem[];
  messages: ChatEntry[];
  processing: boolean;
  activeTab: PanelTab;
  settings: CompanionSettings;
  apiUrl: string;
  dashboardUrl: string;
  sessionType: string;
  isWayland: boolean;
  onTabChange: (tab: PanelTab) => void;
  onAsk: (question: string) => void;
  onClose: () => void;
  onOpenDashboard: () => void;
  onOpenLink: (link: string) => void;
  onToggleQuiet: () => void;
  onTogglePaused: (paused: boolean) => void;
  onAcknowledgeItem: (item: BubbleItem) => void;
  onClearHistory: () => void;
  onUpdateSettings: (next: CompanionSettings) => void;
  onPaired: (claim: PairClaimResponse, resolvedApiUrl: string) => Promise<void> | void;
  onSignOutDevice: () => void;
}

function resolveAskLink(entry: string | DesktopAskLink): { label: string; url: string } | null {
  if (typeof entry === "string") {
    const trimmed = entry.trim();
    if (!trimmed) return null;
    return { label: trimmed.startsWith("/") ? trimmed : "Open link", url: trimmed };
  }
  const url = String(entry?.url ?? entry?.href ?? "").trim();
  if (!url) return null;
  return { label: String(entry?.label ?? "Open").trim() || "Open", url };
}

export function InteractionPanel({
  catId,
  catState,
  accentColor,
  activityLabel,
  connectionLabel,
  quietMode,
  paired,
  devicePaused,
  deviceName,
  platform,
  authError,
  unacknowledgedCritical,
  history,
  messages,
  processing,
  activeTab,
  settings,
  apiUrl,
  dashboardUrl,
  sessionType,
  isWayland,
  onTabChange,
  onAsk,
  onClose,
  onOpenDashboard,
  onOpenLink,
  onToggleQuiet,
  onTogglePaused,
  onAcknowledgeItem,
  onClearHistory,
  onUpdateSettings,
  onPaired,
  onSignOutDevice,
}: InteractionPanelProps) {
  const [draft, setDraft] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const cat = ASTRONAUT_CATS[catId] ?? ASTRONAUT_CATS.sentinel;

  useEffect(() => {
    if (activeTab === "chat") {
      inputRef.current?.focus();
    }
  }, [activeTab]);

  useEffect(() => {
    if (activeTab === "chat" && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages.length, activeTab, processing]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = draft.trim();
    if (!q || processing) return;
    setDraft("");
    onAsk(q);
  };

  const latestTitle = history[0]?.title ?? "None yet";
  const unackCount = history.filter((h) => !h.acknowledgedAt).length;

  return (
    <motion.aside
      className={`interaction-panel ${catState === "critical" || unacknowledgedCritical ? "is-critical" : ""}`}
      aria-label="Sentinel companion panel"
      initial={{ opacity: 0, x: 10, scale: 0.97 }}
      animate={{ opacity: 1, x: 0, scale: 1 }}
      exit={{ opacity: 0, x: 10, scale: 0.97 }}
      transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
    >
      <div className="panel-header">
        <div className="panel-avatar" style={{ borderColor: cat.trim }}>
          <img
            src={cat.portrait}
            alt={cat.name}
            width={30}
            height={30}
            className="pixelated"
          />
        </div>
        <div className="panel-identity">
          <div className="panel-name">{cat.name}</div>
          <div className="panel-role" style={{ color: cat.trim }}>
            {cat.title}
          </div>
        </div>
        <span className="state-pill" style={{ backgroundColor: accentColor }}>
          {catState.toUpperCase()}
        </span>
        <button
          type="button"
          className="su-btn icon-only"
          aria-label="Close panel"
          onClick={onClose}
        >
          <X size={13} />
        </button>
      </div>

      <div className="status-grid">
        <span className="status-key">Health</span>
        <span className="status-val" style={{ color: accentColor }}>
          {catState.toUpperCase()}
        </span>
        <span className="status-key">Activity</span>
        <span className="status-val">{activityLabel}</span>
        <span className="status-key">Link</span>
        <span className="status-val">{connectionLabel}</span>
        <span className="status-key">Recent</span>
        <span className="status-val muted" title={latestTitle}>
          {latestTitle}
        </span>
      </div>

      <div className="tabs-row">
        <button
          type="button"
          className={`su-btn ${activeTab === "chat" ? "active" : ""}`}
          onClick={() => onTabChange("chat")}
        >
          Ask {cat.name}
        </button>
        <button
          type="button"
          className={`su-btn ${activeTab === "notifications" ? "active" : ""}`}
          onClick={() => onTabChange("notifications")}
        >
          <Bell size={11} /> Alerts{unackCount > 0 ? ` (${unackCount})` : history.length > 0 ? ` (${history.length})` : ""}
        </button>
      </div>

      <div className="panel-body">
        {unacknowledgedCritical && (
          <div className="pinned-critical-banner" role="alert">
            <div className="pinned-critical-top">
              <AlertTriangle size={12} />
              <span className="pinned-critical-label">CRITICAL ALERT</span>
            </div>
            <div className="pinned-critical-title">{unacknowledgedCritical.title}</div>
            <div className="pinned-critical-actions">
              <button
                type="button"
                className="su-btn danger"
                onClick={() => onAcknowledgeItem(unacknowledgedCritical)}
              >
                <Check size={10} /> Acknowledge
              </button>
              {unacknowledgedCritical.link && (
                <button
                  type="button"
                  className="su-btn"
                  onClick={() => onOpenLink(unacknowledgedCritical.link)}
                >
                  Open <ArrowUpRight size={10} />
                </button>
              )}
            </div>
          </div>
        )}

        {activeTab === "chat" && (
          <>
            {(!paired || authError) && (
              <div className="inline-pair-callout">
                <span>
                  {authError
                    ? "Token expired or revoked — re-pair to resume live monitoring."
                    : "Unpaired — connect with a dashboard pairing code."}
                </span>
                <button
                  type="button"
                  className="su-btn primary"
                  onClick={() => onTabChange("pair")}
                >
                  <KeyRound size={10} /> Pair
                </button>
              </div>
            )}
            <div className="scroll-area" ref={scrollRef}>
              {messages.map((m) => {
                const sourceLabel = m.role === "bot" ? formatAssistantSourceLabel(m.source) : null;
                const resolvedLinks = (m.links ?? [])
                  .map(resolveAskLink)
                  .filter((x): x is { label: string; url: string } => x !== null);
                return (
                  <div key={m.id} className={`chat-msg ${m.role}`}>
                    {sourceLabel && (
                      <div className="chat-source-tag">{sourceLabel}</div>
                    )}
                    <div>{m.text}</div>
                    {resolvedLinks.length > 0 && (
                      <div className="chat-links-row">
                        {resolvedLinks.map((lnk) => (
                          <button
                            key={lnk.url + lnk.label}
                            type="button"
                            className="su-btn"
                            onClick={() => onOpenLink(lnk.url)}
                          >
                            {lnk.label} <ArrowUpRight size={10} />
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
              {processing && (
                <div className="chat-processing">Checking live Sentinel state…</div>
              )}
            </div>
            <form className="chat-input-row" onSubmit={submit}>
              <input
                ref={inputRef}
                className="su-input"
                type="text"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder="Ask about health, incidents, or link…"
              />
              <button type="submit" className="su-btn primary" disabled={processing}>
                Ask
              </button>
            </form>
          </>
        )}

        {activeTab === "notifications" && (
          <>
            <div className="scroll-area">
              {history.length === 0 ? (
                <div className="empty-note">No notifications received in this session yet.</div>
              ) : (
                history.slice(0, 30).map((item) => {
                  const accent = SEVERITY_COLORS[item.severity] ?? UNIVERSE_COLORS.electricCyan;
                  const canAck = !item.acknowledgedAt && (Boolean(item.eventId) || item.persistent);
                  return (
                    <div
                      key={item.dedupKey + item.timestamp}
                      className={`notif-card ${item.acknowledgedAt ? "is-ack" : ""}`}
                      style={{ borderLeftColor: accent }}
                    >
                      <div className="notif-header">
                        <div className="notif-title" style={{ color: accent }}>
                          [{item.severityLabel}] {item.title}
                        </div>
                        {item.acknowledgedAt && (
                          <span className="notif-ack-pill">ACK</span>
                        )}
                      </div>
                      {item.body && <div className="notif-body">{item.body}</div>}
                      {(item.link || canAck) && (
                        <div className="notif-actions">
                          {item.link && (
                            <button
                              type="button"
                              className="su-btn"
                              onClick={() => onOpenLink(item.link)}
                            >
                              Open <ArrowUpRight size={10} />
                            </button>
                          )}
                          {canAck && (
                            <button
                              type="button"
                              className={`su-btn ${item.persistent ? "danger" : ""}`}
                              onClick={() => onAcknowledgeItem(item)}
                            >
                              <Check size={10} /> Acknowledge
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
            <div style={{ display: "flex", gap: 6, justifyContent: "flex-end" }}>
              <button type="button" className="su-btn" onClick={onClearHistory}>
                Clear
              </button>
            </div>
          </>
        )}

        {activeTab === "pair" && (
          <PairingView
            defaultApiUrl={apiUrl}
            dashboardUrl={dashboardUrl}
            platform={platform}
            authError={authError}
            onPaired={onPaired}
            onOpenDashboard={onOpenDashboard}
          />
        )}

        {activeTab === "settings" && (
          <SettingsView
            settings={settings}
            paired={paired}
            devicePaused={devicePaused}
            deviceName={deviceName}
            authError={authError}
            apiUrl={apiUrl}
            dashboardUrl={dashboardUrl}
            sessionType={sessionType}
            isWayland={isWayland}
            onChange={onUpdateSettings}
            onTogglePaused={onTogglePaused}
            onStartRepair={() => onTabChange("pair")}
            onSignOut={onSignOutDevice}
          />
        )}
      </div>

      <div className="quick-actions">
        <button type="button" className="su-btn" onClick={onOpenDashboard}>
          <ExternalLink size={11} /> Dashboard
        </button>
        <button type="button" className="su-btn" onClick={onToggleQuiet}>
          {quietMode ? <Sun size={11} /> : <Moon size={11} />}
          {quietMode ? "Resume" : "Quiet"}
        </button>
        <button
          type="button"
          className={`su-btn ${activeTab === "settings" ? "active" : ""}`}
          onClick={() => onTabChange(activeTab === "settings" ? "chat" : "settings")}
        >
          <Settings size={11} /> Settings
        </button>
      </div>
    </motion.aside>
  );
}
