import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, MotionConfig } from "framer-motion";
import { CompanionSprite } from "./components/CompanionSprite";
import { type ChatEntry, InteractionPanel, type PanelTab } from "./components/InteractionPanel";
import { SpeechBubble } from "./components/SpeechBubble";
import { AnimationController, type AnimationFrame } from "./lib/animationController";
import { type PairClaimResponse, SentinelDesktopClient } from "./lib/desktopClient";
import { composeGroundedAnswer } from "./lib/groundedAnswers";
import { type BubbleItem, NotificationController } from "./lib/notificationController";
import { type CompanionSettings, DEFAULT_SETTINGS } from "./lib/settings";
import {
  CatStateMachine,
  type SentinelEventPayload,
  normalizeEventFilters,
} from "./lib/stateMachine";
import {
  clearDeviceToken,
  getRuntimeConfig,
  isProgrammaticMove,
  isTauriRuntime,
  listenTrayEvent,
  listenWindowBlur,
  listenWindowMoved,
  loadDeviceToken,
  loadSettings,
  openExternalUrl,
  resizeCompanionWindow,
  restoreCompanionPosition,
  saveAnchorPosition,
  saveSettings,
  sendNativeNotification,
  setDashboardUrlNative,
  setWindowAlwaysOnTop,
  startNativeDrag,
  storeDeviceToken,
  syncTrayState,
} from "./lib/tauriBridge";

function computeWindowSize(
  scale: number,
  panelOpen: boolean,
  hasBubble: boolean,
): { width: number; height: number } {
  const spritePx = 32 * scale;
  const catColW = spritePx + 32;
  if (panelOpen) {
    return {
      width: 332 + 12 + catColW + 12,
      height: Math.max(474, spritePx + 184),
    };
  }
  if (hasBubble) {
    return {
      width: Math.max(324, catColW + 12),
      height: spritePx + 178,
    };
  }
  return {
    width: spritePx + 40,
    height: spritePx + 36,
  };
}

function sameStringSet(a: readonly string[], b: readonly string[]): boolean {
  const na = normalizeEventFilters(a);
  const nb = normalizeEventFilters(b);
  return na.length === nb.length && na.every((val, idx) => val === nb[idx]);
}

const PROGRAMMATIC_MOVE_GUARD_MS = 900;

export function App() {
  const machineRef = useRef<CatStateMachine | null>(null);
  if (!machineRef.current) {
    machineRef.current = new CatStateMachine({ state: "idle" });
  }
  const animatorRef = useRef<AnimationController | null>(null);
  if (!animatorRef.current) {
    animatorRef.current = new AnimationController(machineRef.current);
  }
  const notifRef = useRef<NotificationController | null>(null);
  if (!notifRef.current) {
    notifRef.current = new NotificationController();
  }
  const clientRef = useRef<SentinelDesktopClient | null>(null);

  const [settings, setSettings] = useState<CompanionSettings>(DEFAULT_SETTINGS);
  const [apiUrl, setApiUrl] = useState("http://localhost:8000");
  const [dashboardUrl, setDashboardUrl] = useState("http://localhost:3000");
  const [paired, setPaired] = useState(false);
  const [devicePaused, setDevicePaused] = useState(false);
  const [deviceName, setDeviceName] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);
  const [sessionType, setSessionType] = useState("unknown");
  const [platform, setPlatform] = useState("desktop");
  const [isWayland, setIsWayland] = useState(false);

  const [frame, setFrame] = useState<AnimationFrame>(() => animatorRef.current!.step());
  const [activeBubble, setActiveBubble] = useState<BubbleItem | null>(null);
  const [unackCritical, setUnackCritical] = useState<BubbleItem | null>(null);
  const [queueSize, setQueueSize] = useState(0);
  const [history, setHistory] = useState<BubbleItem[]>([]);
  const [panelOpen, setPanelOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<PanelTab>("chat");
  const [processing, setProcessing] = useState(false);
  const [, setRenderTick] = useState(0);
  const [messages, setMessages] = useState<ChatEntry[]>([
    {
      id: "welcome",
      role: "bot",
      source: "local",
      text: "Ready to check live Sentinel health, open incidents, existing investigations, or recent notifications.",
    },
  ]);

  const settingsRef = useRef(settings);
  settingsRef.current = settings;
  const dashboardRef = useRef(dashboardUrl);
  dashboardRef.current = dashboardUrl;
  const isWaylandRef = useRef(isWayland);
  isWaylandRef.current = isWayland;
  const panelOpenRef = useRef(panelOpen);
  panelOpenRef.current = panelOpen;
  const hasVisibleBubble = activeBubble !== null && !panelOpen;
  const hasVisibleBubbleRef = useRef(hasVisibleBubble);
  hasVisibleBubbleRef.current = hasVisibleBubble;
  const moveSaveTimerRef = useRef<number | null>(null);
  const programmaticMoveUntilRef = useRef(0);

  const forceSync = useCallback(() => {
    const m = machineRef.current!;
    const n = notifRef.current!;
    setActiveBubble(n.active);
    setUnackCritical(n.unacknowledgedCritical);
    setQueueSize(n.queueSize);
    setHistory(n.history);
    setDevicePaused(m.paused);
    setRenderTick((t) => t + 1);
    void syncTrayState(m.label, m.quietMode, settingsRef.current.always_on_top);
  }, []);

  const applySettings = useCallback(
    (
      next: CompanionSettings,
      options?: { persist?: boolean; fromServer?: boolean },
    ) => {
      const persist = options?.persist ?? true;
      const fromServer = options?.fromServer ?? false;
      const prev = settingsRef.current;
      const m = machineRef.current!;
      const n = notifRef.current!;

      const filtersChanged = !sameStringSet(prev.event_filters, next.event_filters);
      const normalizedNext: CompanionSettings = {
        ...next,
        event_filters: normalizeEventFilters(next.event_filters),
      };

      settingsRef.current = normalizedNext;
      setSettings(normalizedNext);
      m.setCharacter(normalizedNext.active_character);
      m.setQuietMode(normalizedNext.quiet_mode, normalizedNext.allow_critical_in_quiet);
      m.reducedMotion = normalizedNext.reduced_motion;
      m.eventFilters = new Set(normalizedNext.event_filters);
      n.setQuietMode(normalizedNext.quiet_mode, normalizedNext.allow_critical_in_quiet);
      n.updateDurations(normalizedNext.bubble_duration_ms, normalizedNext.warning_duration_ms);
      if (normalizedNext.quiet_mode && n.active && !n.active.persistent) {
        n.dismissCurrent(true);
      }
      void setWindowAlwaysOnTop(normalizedNext.always_on_top);
      if (persist) {
        void saveSettings(normalizedNext);
      }
      // Sync server-owned event_filters only on local user changes (prevent echo loops).
      if (!fromServer && filtersChanged && clientRef.current) {
        void clientRef.current.updateDevicePreferences({
          event_filters: normalizedNext.event_filters,
        });
      }
      forceSync();
    },
    [forceSync],
  );

  const attachClient = useCallback(
    (targetApiUrl: string, token: string) => {
      clientRef.current?.stop();
      clientRef.current = null;

      const handleBackendEvent = (ev: SentinelEventPayload) => {
        const m = machineRef.current!;
        const n = notifRef.current!;
        const type = String(ev.type ?? "").trim().toLowerCase();

        if (type === "notification_ack") {
          if (ev.id) {
            n.acknowledgeById(ev.id, ev.acknowledged_at ?? undefined);
          }
          forceSync();
          return;
        }

        if (type === "device_updated") {
          if (ev.enabled === false) {
            clientRef.current?.stop();
            clientRef.current = null;
            void clearDeviceToken();
            m.setOnline(false);
            setPaired(false);
            setAuthError("This device was disabled or revoked from the Sentinel dashboard.");
            setActiveTab("pair");
            forceSync();
            return;
          }
          const changed = m.applyServerDeviceMeta(ev);
          if (changed) {
            const nextSettings: CompanionSettings = {
              ...settingsRef.current,
              event_filters: [...m.eventFilters].sort(),
            };
            applySettings(nextSettings, { persist: false, fromServer: true });
          } else {
            forceSync();
          }
          return;
        }

        const prev = m.state;
        const { state: next, notify } = m.handleEvent(ev);
        if (type === "state") {
          const nextSettings: CompanionSettings = {
            ...settingsRef.current,
            event_filters: [...m.eventFilters].sort(),
          };
          applySettings(nextSettings, { persist: false, fromServer: true });
        }
        animatorRef.current!.onStateTransition(prev, next);
        const presented = n.ingestEvent(ev, notify);
        if (presented && presented.persistent && !panelOpenRef.current) {
          void sendNativeNotification(presented.title, presented.body, true);
        }
        forceSync();
      };

      const handleConnectionChange = (online: boolean) => {
        const m = machineRef.current!;
        const n = notifRef.current!;
        const prev = m.state;
        const next = m.setOnline(online);
        animatorRef.current!.onStateTransition(prev, next);
        n.notifyConnectionChange(online);
        forceSync();
      };

      const handleAuthError = (message: string) => {
        const m = machineRef.current!;
        m.setOnline(false);
        setAuthError(message);
        setActiveTab("pair");
        forceSync();
      };

      const handleNotificationsRecovered = (items: SentinelEventPayload[]) => {
        const n = notifRef.current!;
        const { added, updated } = n.mergeHistorical(items);
        if (added > 0 || updated > 0) {
          forceSync();
        }
      };

      const client = new SentinelDesktopClient({
        apiUrl: targetApiUrl,
        deviceToken: token,
        onEvent: handleBackendEvent,
        onConnectionChange: handleConnectionChange,
        onAuthError: handleAuthError,
        onNotificationsRecovered: handleNotificationsRecovered,
      });
      clientRef.current = client;
      client.start();
    },
    [applySettings, forceSync],
  );

  // Resize native Tauri window tightly around active UI so empty desktop space stays clickable.
  useEffect(() => {
    const { width, height } = computeWindowSize(
      settings.sprite_scale,
      panelOpen,
      hasVisibleBubble,
    );
    programmaticMoveUntilRef.current = Date.now() + PROGRAMMATIC_MOVE_GUARD_MS;
    void resizeCompanionWindow(width, height, true);
  }, [settings.sprite_scale, panelOpen, hasVisibleBubble]);

  // Animation loop (~15 FPS, stops cleanly on unmount).
  useEffect(() => {
    const id = window.setInterval(() => {
      setFrame(animatorRef.current!.step());
    }, 65);
    return () => window.clearInterval(id);
  }, []);

  // Bootstrap runtime config, persisted settings, OS credential token, backend client, and native listeners.
  useEffect(() => {
    let disposed = false;
    const unlisteners: Array<() => void> = [];

    const registerUnlistener = (un: () => void) => {
      if (disposed) {
        un();
      } else {
        unlisteners.push(un);
      }
    };

    async function init() {
      const [cfg, loaded, storedToken] = await Promise.all([
        getRuntimeConfig(),
        loadSettings(),
        loadDeviceToken(),
      ]);
      if (disposed) return;

      setApiUrl(cfg.api_url);
      setDashboardUrl(cfg.dashboard_url);
      dashboardRef.current = cfg.dashboard_url;
      setSessionType(cfg.session_type);
      setPlatform(cfg.platform || "desktop");
      setIsWayland(cfg.is_wayland);
      isWaylandRef.current = cfg.is_wayland;

      // OS credential storage takes precedence; SENTINEL_DEVICE_TOKEN env var stays working for dev.
      const effectiveToken = (storedToken || cfg.device_token || "").trim();
      const hasToken = effectiveToken.length > 0;
      setPaired(hasToken);
      setAuthError(null);
      machineRef.current!.setOnline(false);
      machineRef.current!.state = hasToken ? "offline" : "idle";
      applySettings(loaded, { persist: false, fromServer: true });
      if (!hasToken) {
        setActiveTab("pair");
      }

      void setDashboardUrlNative(cfg.dashboard_url);

      programmaticMoveUntilRef.current = Date.now() + PROGRAMMATIC_MOVE_GUARD_MS;
      await restoreCompanionPosition();
      if (disposed) return;

      if (hasToken) {
        attachClient(cfg.api_url, effectiveToken);
      }

      registerUnlistener(
        await listenWindowBlur(() => {
          setPanelOpen(false);
        }),
      );
      if (disposed) return;

      registerUnlistener(
        await listenWindowMoved((x, y) => {
          if (isWaylandRef.current) return;
          // Ignore moves caused by programmatic anchor resizes or while panel/bubble is expanded.
          if (Date.now() < programmaticMoveUntilRef.current) return;
          if (panelOpenRef.current || hasVisibleBubbleRef.current) return;

          if (moveSaveTimerRef.current !== null) {
            window.clearTimeout(moveSaveTimerRef.current);
          }
          moveSaveTimerRef.current = window.setTimeout(() => {
            void (async () => {
              if (disposed) return;
              if (Date.now() < programmaticMoveUntilRef.current) return;
              if (panelOpenRef.current || hasVisibleBubbleRef.current) return;
              if (await isProgrammaticMove()) return;
              if (disposed) return;

              const updated = isTauriRuntime()
                ? await saveAnchorPosition(x, y)
                : null;
              if (disposed) return;
              const next: CompanionSettings = updated ?? {
                ...settingsRef.current,
                pos_x: x,
                pos_y: y,
              };
              settingsRef.current = next;
              setSettings(next);
              if (!isTauriRuntime()) {
                void saveSettings(next);
              }
            })();
          }, 300);
        }),
      );
      if (disposed) return;

      registerUnlistener(
        await listenTrayEvent("tray://toggle-quiet", () => {
          applySettings({ ...settingsRef.current, quiet_mode: !settingsRef.current.quiet_mode });
        }),
      );
      if (disposed) return;

      registerUnlistener(
        await listenTrayEvent("tray://toggle-top", () => {
          applySettings({ ...settingsRef.current, always_on_top: !settingsRef.current.always_on_top });
        }),
      );
      if (disposed) return;

      registerUnlistener(
        await listenTrayEvent("tray://open-settings", () => {
          setActiveTab("settings");
          setPanelOpen(true);
        }),
      );
      if (disposed) return;

      registerUnlistener(
        await listenTrayEvent("tray://hide", () => {
          setPanelOpen(false);
        }),
      );
    }

    void init();

    return () => {
      disposed = true;
      if (moveSaveTimerRef.current !== null) {
        window.clearTimeout(moveSaveTimerRef.current);
        moveSaveTimerRef.current = null;
      }
      for (const un of unlisteners) {
        un();
      }
      unlisteners.length = 0;
      clientRef.current?.stop();
      clientRef.current = null;
    };
  }, [applySettings, attachClient]);

  // Escape closes the interaction panel.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && panelOpen) {
        setPanelOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [panelOpen]);

  const handleDismissBubble = useCallback(
    (userInitiated: boolean) => {
      notifRef.current!.dismissCurrent(userInitiated);
      forceSync();
    },
    [forceSync],
  );

  const handleAcknowledgeItem = useCallback(
    (item: BubbleItem) => {
      const n = notifRef.current!;
      if (item.eventId) {
        n.acknowledgeById(item.eventId);
        if (clientRef.current) {
          void clientRef.current.acknowledgeNotification(item.eventId);
        }
      } else {
        n.dismissCurrent(true);
      }
      forceSync();
    },
    [forceSync],
  );

  const handleOpenLink = useCallback((link: string) => {
    const target =
      link.startsWith("http://") || link.startsWith("https://")
        ? link
        : `${dashboardRef.current.replace(/\/+$/, "")}${link}`;
    void openExternalUrl(target);
  }, []);

  const handleTogglePaused = useCallback(
    (nextPaused: boolean) => {
      const m = machineRef.current!;
      m.setPaused(nextPaused);
      if (clientRef.current) {
        void clientRef.current.updateDevicePreferences({ paused: nextPaused });
      }
      forceSync();
    },
    [forceSync],
  );

  const handlePaired = useCallback(
    async (claim: PairClaimResponse, resolvedApiUrl: string) => {
      await storeDeviceToken(claim.pairing_token);

      const nextDashboard = (claim.dashboard_url || dashboardRef.current || "http://localhost:3000").replace(
        /\/+$/,
        "",
      );
      setApiUrl(resolvedApiUrl);
      setDashboardUrl(nextDashboard);
      dashboardRef.current = nextDashboard;
      void setDashboardUrlNative(nextDashboard);

      const m = machineRef.current!;
      m.setDeviceId(claim.device_id);
      m.applyServerDeviceMeta({
        device_id: claim.device_id,
        paused: claim.paused,
        event_filters: claim.event_filters,
      });
      m.setOnline(false);
      m.state = "offline";

      setDeviceName(claim.device_name || "Sentinel Desktop");
      setPaired(true);
      setAuthError(null);

      applySettings(
        {
          ...settingsRef.current,
          event_filters: Array.isArray(claim.event_filters)
            ? normalizeEventFilters(claim.event_filters)
            : settingsRef.current.event_filters,
        },
        { persist: false, fromServer: true },
      );

      attachClient(resolvedApiUrl, claim.pairing_token);
      setActiveTab("chat");
      setMessages((prev) => [
        ...prev,
        {
          id: `paired-${Date.now()}`,
          role: "bot",
          source: "sentinel_live_state",
          text: `Paired as "${claim.device_name || "Sentinel Desktop"}". Connecting to live Sentinel monitoring…`,
        },
      ]);
      forceSync();
    },
    [applySettings, attachClient, forceSync],
  );

  const handleSignOutDevice = useCallback(() => {
    clientRef.current?.stop();
    clientRef.current = null;
    void clearDeviceToken();
    const m = machineRef.current!;
    m.setDeviceId(null);
    m.setOnline(false);
    m.state = "idle";
    m.setPaused(false);
    setPaired(false);
    setDeviceName("");
    setAuthError(null);
    setActiveTab("pair");
    forceSync();
  }, [forceSync]);

  const handleAsk = useCallback(
    async (question: string) => {
      const m = machineRef.current!;
      const n = notifRef.current!;
      setMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: "user", text: question }]);
      setProcessing(true);
      animatorRef.current!.setThinkingRequest(true);

      let entry: ChatEntry | null = null;
      if (clientRef.current) {
        const liveResp = await clientRef.current.askAssistant(question);
        if (liveResp) {
          if (typeof liveResp.open_incidents === "number") {
            m.openIncidents = Math.max(0, Math.floor(liveResp.open_incidents));
          }
          if (typeof liveResp.projects === "number") {
            m.projects = Math.max(0, Math.floor(liveResp.projects));
          }
          entry = {
            id: `b-${Date.now()}`,
            role: "bot",
            source: liveResp.source,
            text: liveResp.answer,
            links: liveResp.links,
          };
        }
      }

      if (!entry) {
        const fallback = composeGroundedAnswer(question, m, n, {
          paired: clientRef.current !== null,
          dashboardUrl: dashboardRef.current,
        });
        entry = {
          id: `b-${Date.now()}`,
          role: "bot",
          source: "local",
          text: fallback,
        };
      }

      setMessages((prev) => [...prev, entry!]);
      setProcessing(false);
      animatorRef.current!.setThinkingRequest(false);
      forceSync();
    },
    [forceSync],
  );

  const m = machineRef.current!;
  const isBrowserPreview = !isTauriRuntime();

  return (
    <MotionConfig reducedMotion={settings.reduced_motion ? "always" : "user"}>
      <main className={`companion-stage ${isBrowserPreview ? "preview-backdrop" : ""}`}>
        <AnimatePresence>
          {panelOpen && (
            <InteractionPanel
              key="interaction-panel"
              catId={m.activeCharacter}
              catState={m.state}
              accentColor={m.accentColor}
              activityLabel={m.quietMode ? "Sleeping" : frame.behavior}
              connectionLabel={
                authError ? "Re-pair" : !paired ? "Unpaired" : m.online ? "Online" : "Offline"
              }
              quietMode={m.quietMode}
              paired={paired}
              devicePaused={devicePaused}
              deviceName={deviceName}
              platform={platform}
              authError={authError}
              unacknowledgedCritical={unackCritical}
              history={history}
              messages={messages}
              processing={processing}
              activeTab={activeTab}
              settings={settings}
              apiUrl={apiUrl}
              dashboardUrl={dashboardUrl}
              sessionType={sessionType}
              isWayland={isWayland}
              onTabChange={setActiveTab}
              onAsk={(q) => void handleAsk(q)}
              onClose={() => setPanelOpen(false)}
              onOpenDashboard={() => void openExternalUrl(dashboardRef.current)}
              onOpenLink={handleOpenLink}
              onToggleQuiet={() => applySettings({ ...settings, quiet_mode: !settings.quiet_mode })}
              onTogglePaused={handleTogglePaused}
              onAcknowledgeItem={handleAcknowledgeItem}
              onClearHistory={() => {
                notifRef.current!.clearHistory();
                forceSync();
              }}
              onUpdateSettings={(next) => applySettings(next)}
              onPaired={handlePaired}
              onSignOutDevice={handleSignOutDevice}
            />
          )}
        </AnimatePresence>

        <div className="cat-column">
          <AnimatePresence>
            {activeBubble && !panelOpen && (
              <SpeechBubble
                key={activeBubble.dedupKey}
                item={activeBubble}
                queuedCount={queueSize}
                onDismiss={handleDismissBubble}
                onAcknowledge={handleAcknowledgeItem}
                onOpenLink={handleOpenLink}
              />
            )}
          </AnimatePresence>

          <CompanionSprite
            catId={m.activeCharacter}
            frame={frame}
            scale={settings.sprite_scale}
            accentColor={m.accentColor}
            quietOrPaused={m.quietMode || m.paused}
            label={m.label}
            onClick={() => setPanelOpen((v) => !v)}
            onDragStart={(dx) => {
              animatorRef.current!.notifyMovement(dx);
              void startNativeDrag();
            }}
            onDragMove={(dx) => {
              animatorRef.current!.notifyMovement(dx);
            }}
          />
        </div>
      </main>
    </MotionConfig>
  );
}
