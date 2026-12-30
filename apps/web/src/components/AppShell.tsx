"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Home, LogOut, Menu, X } from "lucide-react";
import {
  WS_URL,
  acknowledgeNotification,
  apiFetch,
  clearTokens,
  getToken,
  listNotifications,
  type NotificationItem,
} from "@/lib/api";
import { FloatingCompanion, PixelCompanion } from "@/components/PixelCompanion";
import {
  NotificationBellButton,
  NotificationDrawer,
  getBrowserNotificationPermission,
  isBrowserNotificationSupported,
  type WsConnectionStatus,
} from "@/components/NotificationCenter";
import { PixelLogoMark, StatusBadge } from "@/components/ui/SentinelUI";
import type { CatId } from "@/lib/universe";
import { SENTINEL_EASE } from "@/lib/motion";

interface Props {
  projectId: string;
  children: React.ReactNode;
}

const ROUTE_META: {
  suffix: string;
  label: string;
  dot: string;
  cat: CatId;
}[] = [
  { suffix: "", label: "Health Overview", dot: "#0F8E62", cat: "sentinel" },
  { suffix: "/costs", label: "Cost Intelligence", dot: "#C85625", cat: "pixel" },
  { suffix: "/advisor", label: "Model Advisor", dot: "#1E78A3", cat: "byte" },
  { suffix: "/incidents", label: "Incidents", dot: "#CA4468", cat: "nova" },
  { suffix: "/deployments", label: "Deployments & Traces", dot: "#6242C4", cat: "luna" },
  { suffix: "/settings", label: "Security & Integrations", dot: "#C79C08", cat: "sentinel" },
];

const BROWSER_ALERTS_KEY = "sentinel_browser_alerts_enabled";
const MAX_BACKOFF_MS = 30000;
const PING_INTERVAL_MS = 25000;

function readBrowserAlertsPref(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(BROWSER_ALERTS_KEY) === "1";
  } catch {
    return false;
  }
}

function writeBrowserAlertsPref(enabled: boolean): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(BROWSER_ALERTS_KEY, enabled ? "1" : "0");
  } catch {
    // ignore storage errors in restricted browsing modes
  }
}

function upsertNotification(
  prev: NotificationItem[],
  incoming: NotificationItem
): NotificationItem[] {
  const existingIdx = prev.findIndex((item) => item.id === incoming.id);
  if (existingIdx >= 0) {
    const existing = prev[existingIdx];
    const next = [...prev];
    next[existingIdx] = {
      ...existing,
      ...incoming,
      acknowledged_at: incoming.acknowledged_at ?? existing.acknowledged_at ?? null,
      acknowledged_by_type:
        incoming.acknowledged_by_type ?? existing.acknowledged_by_type ?? null,
    };
    return next;
  }
  return [incoming, ...prev].slice(0, 100);
}

export function AppShell({ projectId, children }: Props) {
  const pathname = usePathname();
  const router = useRouter();
  const [projectName, setProjectName] = useState("Loading...");
  const [catState, setCatState] = useState<string>("healthy");
  const [lastAlert, setLastAlert] = useState<string>("");
  const [mobileOpen, setMobileOpen] = useState(false);

  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [notificationsLoading, setNotificationsLoading] = useState(false);
  const [notificationsError, setNotificationsError] = useState<string | null>(null);
  const [acknowledgingIds, setAcknowledgingIds] = useState<Set<string>>(() => new Set());
  const [wsStatus, setWsStatus] = useState<WsConnectionStatus>("connecting");

  const [browserNotifySupported, setBrowserNotifySupported] = useState(false);
  const [browserNotifyPermission, setBrowserNotifyPermission] = useState<
    NotificationPermission | "unsupported"
  >("unsupported");
  const [browserNotifyEnabled, setBrowserNotifyEnabled] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const pingTimerRef = useRef<number | null>(null);
  const attemptRef = useRef(0);
  const stoppedRef = useRef(false);
  const browserNotifyEnabledRef = useRef(false);

  useEffect(() => {
    browserNotifyEnabledRef.current = browserNotifyEnabled;
  }, [browserNotifyEnabled]);

  useEffect(() => {
    const supported = isBrowserNotificationSupported();
    setBrowserNotifySupported(supported);
    if (supported) {
      const perm = getBrowserNotificationPermission();
      setBrowserNotifyPermission(perm);
      setBrowserNotifyEnabled(perm === "granted" && readBrowserAlertsPref());
    } else {
      setBrowserNotifyPermission("unsupported");
      setBrowserNotifyEnabled(false);
    }
  }, []);

  const clearTimers = useCallback(() => {
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (pingTimerRef.current !== null) {
      window.clearInterval(pingTimerRef.current);
      pingTimerRef.current = null;
    }
  }, []);

  const stopRealtime = useCallback(() => {
    stoppedRef.current = true;
    clearTimers();
    if (wsRef.current) {
      try {
        wsRef.current.onopen = null;
        wsRef.current.onmessage = null;
        wsRef.current.onerror = null;
        wsRef.current.onclose = null;
        wsRef.current.close(1000, "client_closed");
      } catch {
        // ignore close errors
      }
      wsRef.current = null;
    }
  }, [clearTimers]);

  const fetchHistory = useCallback(async () => {
    if (!getToken()) return;
    setNotificationsLoading(true);
    setNotificationsError(null);
    try {
      const rows = await listNotifications({ limit: 50 });
      if (Array.isArray(rows)) {
        setNotifications(rows);
        if (rows[0]?.title) setLastAlert(rows[0].title);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load notifications.";
      setNotificationsError(msg);
    } finally {
      setNotificationsLoading(false);
    }
  }, []);

  useEffect(() => {
    const initialToken = getToken();
    if (!initialToken) {
      router.replace("/");
      return;
    }

    stoppedRef.current = false;
    attemptRef.current = 0;

    apiFetch(`/api/v1/projects/${projectId}`)
      .then((p) => {
        if (!stoppedRef.current && p?.name) setProjectName(p.name);
      })
      .catch(() => {
        if (!stoppedRef.current) setProjectName("Project");
      });

    void fetchHistory();

    const handleAuthExpired = () => {
      stopRealtime();
      clearTokens();
      router.replace("/");
    };
    window.addEventListener("sentinel:auth-expired", handleAuthExpired);

    const scheduleReconnect = () => {
      if (stoppedRef.current) return;
      if (!getToken()) {
        setWsStatus("offline");
        return;
      }
      const delay = Math.min(MAX_BACKOFF_MS, 1000 * 2 ** Math.min(attemptRef.current, 5));
      attemptRef.current += 1;
      setWsStatus("reconnecting");
      reconnectTimerRef.current = window.setTimeout(() => {
        reconnectTimerRef.current = null;
        connect();
      }, delay);
    };

    const connect = () => {
      if (stoppedRef.current) return;
      const token = getToken();
      if (!token) {
        setWsStatus("offline");
        return;
      }

      clearTimers();
      setWsStatus(attemptRef.current === 0 ? "connecting" : "reconnecting");

      let ws: WebSocket;
      try {
        ws = new WebSocket(`${WS_URL}/ws/notifications?token=${encodeURIComponent(token)}`);
      } catch {
        scheduleReconnect();
        return;
      }
      wsRef.current = ws;

      ws.onopen = () => {
        if (stoppedRef.current || wsRef.current !== ws) return;
        const wasReconnect = attemptRef.current > 0;
        attemptRef.current = 0;
        setWsStatus("connected");
        if (wasReconnect) {
          void fetchHistory();
        }
        pingTimerRef.current = window.setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            try {
              ws.send("ping");
            } catch {
              // socket closing; onclose will handle reconnect
            }
          }
        }, PING_INTERVAL_MS);
      };

      ws.onmessage = (ev) => {
        if (stoppedRef.current) return;
        try {
          const msg = JSON.parse(ev.data);
          if (!msg || typeof msg !== "object") return;

          if (msg.type === "pong") return;

          if (msg.type === "connected") {
            if (msg.cat_state) setCatState(msg.cat_state);
            return;
          }

          if (msg.type === "device_updated") {
            window.dispatchEvent(new CustomEvent("sentinel:device-updated", { detail: msg }));
            return;
          }

          if (msg.type === "notification_ack") {
            if (msg.id) {
              setNotifications((prev) =>
                prev.map((item) =>
                  item.id === msg.id
                    ? {
                        ...item,
                        acknowledged_at: msg.acknowledged_at || new Date().toISOString(),
                        acknowledged_by_type: msg.acknowledged_by_type ?? item.acknowledged_by_type ?? null,
                      }
                    : item
                )
              );
            }
            return;
          }

          if (msg.type === "notification" && msg.id) {
            const incoming: NotificationItem = {
              id: String(msg.id),
              project_id: msg.project_id ?? null,
              severity: String(msg.severity || "info"),
              category: String(msg.category || ""),
              title: String(msg.title || "Sentinel alert"),
              body: String(msg.body || ""),
              link: String(msg.link || ""),
              cat_state: String(msg.cat_state || "healthy"),
              read_at: msg.read_at ?? null,
              acknowledged_at: msg.acknowledged_at ?? null,
              acknowledged_by_type: msg.acknowledged_by_type ?? null,
              created_at: String(msg.created_at || new Date().toISOString()),
            };
            setNotifications((prev) => upsertNotification(prev, incoming));
            if (incoming.cat_state) setCatState(incoming.cat_state);
            if (incoming.title) setLastAlert(incoming.title);

            if (
              browserNotifyEnabledRef.current &&
              isBrowserNotificationSupported() &&
              getBrowserNotificationPermission() === "granted" &&
              typeof document !== "undefined" &&
              document.visibilityState !== "visible"
            ) {
              try {
                new window.Notification(incoming.title, {
                  body: incoming.body || undefined,
                  tag: `sentinel-${incoming.id}`,
                });
              } catch {
                // Mobile Safari / Android Chrome may disallow direct constructor without SW
              }
            }
            return;
          }

          if (msg.cat_state) setCatState(msg.cat_state);
          if (msg.title) setLastAlert(msg.title);
        } catch {
          // ignore malformed frames
        }
      };

      ws.onerror = () => {
        // onclose handles reconnect timing
      };

      ws.onclose = (ev) => {
        clearTimers();
        if (wsRef.current === ws) wsRef.current = null;
        if (stoppedRef.current) return;
        if (ev.code === 4401) {
          stopRealtime();
          clearTokens();
          router.replace("/");
          return;
        }
        scheduleReconnect();
      };
    };

    connect();

    return () => {
      window.removeEventListener("sentinel:auth-expired", handleAuthExpired);
      stopRealtime();
    };
  }, [projectId, router, fetchHistory, clearTimers, stopRealtime]);

  const handleAcknowledge = useCallback(async (notificationId: string) => {
    setNotificationsError(null);
    setAcknowledgingIds((prev) => {
      const next = new Set(prev);
      next.add(notificationId);
      return next;
    });
    try {
      const res = await acknowledgeNotification(notificationId);
      setNotifications((prev) =>
        prev.map((item) =>
          item.id === notificationId
            ? {
                ...item,
                acknowledged_at: res.acknowledged_at || new Date().toISOString(),
                acknowledged_by_type: res.acknowledged_by_type || "user",
              }
            : item
        )
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to acknowledge notification.";
      setNotificationsError(msg);
    } finally {
      setAcknowledgingIds((prev) => {
        const next = new Set(prev);
        next.delete(notificationId);
        return next;
      });
    }
  }, []);

  const handleToggleBrowserNotify = useCallback(async () => {
    if (!isBrowserNotificationSupported()) {
      setBrowserNotifySupported(false);
      setBrowserNotifyPermission("unsupported");
      return;
    }

    if (browserNotifyEnabled && browserNotifyPermission === "granted") {
      setBrowserNotifyEnabled(false);
      writeBrowserAlertsPref(false);
      return;
    }

    const currentPerm = getBrowserNotificationPermission();
    setBrowserNotifyPermission(currentPerm);
    if (currentPerm === "granted") {
      setBrowserNotifyEnabled(true);
      writeBrowserAlertsPref(true);
      return;
    }
    if (currentPerm === "denied") {
      setBrowserNotifyEnabled(false);
      writeBrowserAlertsPref(false);
      return;
    }

    try {
      const maybePromise = window.Notification.requestPermission();
      const result: NotificationPermission =
        maybePromise && typeof (maybePromise as Promise<NotificationPermission>).then === "function"
          ? await maybePromise
          : window.Notification.permission;
      setBrowserNotifyPermission(result);
      const enabled = result === "granted";
      setBrowserNotifyEnabled(enabled);
      writeBrowserAlertsPref(enabled);
    } catch {
      setBrowserNotifyPermission(getBrowserNotificationPermission());
      setBrowserNotifyEnabled(false);
      writeBrowserAlertsPref(false);
    }
  }, [browserNotifyEnabled, browserNotifyPermission]);

  const handleLogout = useCallback(() => {
    stopRealtime();
    clearTokens();
    router.push("/");
  }, [router, stopRealtime]);

  const unreadCount = useMemo(
    () => notifications.filter((n) => !n.acknowledged_at).length,
    [notifications]
  );

  const nav = ROUTE_META.map((item) => ({
    ...item,
    href: `/projects/${projectId}${item.suffix}`,
  }));
  const activeNav = nav.find((n) => n.href === pathname) || nav[0];

  const SidebarBody = (
    <>
      <Link href="/" className="mb-6 flex items-center gap-2.5 px-2">
        <PixelLogoMark className="h-7 w-7" />
        <div>
          <div className="font-display text-lg font-bold leading-none tracking-tight text-[#211C1D]">
            sentinel
          </div>
          <div className="mt-0.5 font-mono text-[9px] uppercase tracking-[0.06em] text-[#746D70]">
            AI Guardian
          </div>
        </div>
      </Link>

      {/* Folder-style active project card */}
      <div className="mb-4">
        <div className="inline-block rounded-t-[6px] border border-b-0 border-[#DEDCD6] bg-[#F8FAF7] px-2.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-[#746D70]">
          Project
        </div>
        <div className="rounded-b-[10px] rounded-tr-[10px] border border-[#DEDCD6] bg-[#F8FAF7] px-3 py-2.5">
          <div className="truncate font-display text-sm font-semibold text-[#211C1D]">
            {projectName}
          </div>
        </div>
      </div>

      {/* Shared Notification Center trigger */}
      <div className="mb-4">
        <NotificationBellButton
          unreadCount={unreadCount}
          onClick={() => {
            setMobileOpen(false);
            setNotificationsOpen(true);
          }}
        />
      </div>

      {/* Navigation with animated shared layoutId active pill */}
      <nav aria-label="Project navigation" className="flex-1 space-y-1">
        {nav.map((item) => {
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={`relative isolate flex min-h-[38px] items-center gap-2.5 rounded-[8px] px-3 py-2 text-[13px] font-medium transition-colors ${
                active ? "text-[#211C1D]" : "text-[#564F51] hover:bg-[#F0F2ED] hover:text-[#211C1D]"
              }`}
            >
              {active && (
                <motion.span
                  layoutId="sentinelActiveNav"
                  transition={{ type: "spring", stiffness: 420, damping: 34 }}
                  className="absolute inset-0 z-0 rounded-[8px] border border-[#211C1D] bg-[#FAE261] shadow-tactile-sm"
                />
              )}
              <span
                className="relative z-10 inline-block h-[7px] w-[7px] shrink-0 rounded-[1px]"
                style={{ backgroundColor: active ? "#211C1D" : item.dot }}
                aria-hidden="true"
              />
              <span className="relative z-10 truncate">{item.label}</span>
            </Link>
          );
        })}
      </nav>

      {/* Live Companion Card */}
      <div className="mt-5 space-y-3 border-t border-[#DEDCD6] pt-4">
        <div className="rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] p-3">
          <div className="flex items-center gap-2.5">
            <PixelCompanion
              catId={activeNav.cat}
              systemState={catState}
              size={44}
              showProp={false}
            />
            <div className="min-w-0">
              <div className="mb-1">
                <StatusBadge status={catState} label={catState} />
              </div>
              <div className="truncate font-mono text-[10px] text-[#746D70]">
                {lastAlert || "Companion watching live"}
              </div>
            </div>
          </div>
        </div>

        <div className="flex gap-2">
          <Link href="/" className="btn-secondary min-h-[36px] flex-1 py-1.5 text-[11px]">
            <Home className="h-3.5 w-3.5" /> Projects
          </Link>
          <button
            type="button"
            className="btn-secondary min-h-[36px] min-w-[36px] px-2.5 py-1.5 text-[11px]"
            onClick={handleLogout}
            title="Sign out"
            aria-label="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </>
  );

  return (
    <div className="flex min-h-screen overflow-x-clip bg-[#F8FAF7] text-[#211C1D]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-[#DEDCD6] bg-white p-4 lg:flex">
        {SidebarBody}
      </aside>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="fixed inset-0 z-40 bg-[#211C1D]/30 lg:hidden"
              onClick={() => setMobileOpen(false)}
            />
            <motion.aside
              initial={{ x: -260 }}
              animate={{ x: 0 }}
              exit={{ x: -260 }}
              transition={{ duration: 0.25, ease: SENTINEL_EASE }}
              className="fixed inset-y-0 left-0 z-50 flex w-64 max-w-[85vw] flex-col overflow-y-auto border-r border-[#DEDCD6] bg-white p-4 lg:hidden"
            >
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="absolute right-3 top-3 inline-flex h-9 w-9 items-center justify-center rounded-full border border-[#DEDCD6] bg-[#F8FAF7] text-[#211C1D]"
                aria-label="Close navigation menu"
              >
                <X className="h-4 w-4" />
              </button>
              {SidebarBody}
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile Top Bar */}
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-2 border-b border-[#DEDCD6] bg-white/95 px-3 backdrop-blur-md sm:px-4 lg:hidden">
          <div className="flex min-w-0 items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-[#DEDCD6] bg-[#F8FAF7]"
              aria-label="Open navigation menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <PixelLogoMark className="h-6 w-6" />
            <span className="truncate font-display text-sm font-semibold">{projectName}</span>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <StatusBadge
              status={catState}
              label={catState}
              className="hidden sm:inline-flex"
            />
            <NotificationBellButton
              compact
              unreadCount={unreadCount}
              onClick={() => setNotificationsOpen(true)}
            />
          </div>
        </header>

        <main className="min-w-0 flex-1 overflow-y-auto px-4 py-6 sm:px-7 lg:px-10 lg:py-9">
          <div className="mx-auto min-w-0 max-w-[1220px]">{children}</div>
        </main>
      </div>

      <NotificationDrawer
        open={notificationsOpen}
        onClose={() => setNotificationsOpen(false)}
        projectId={projectId}
        notifications={notifications}
        loading={notificationsLoading}
        error={notificationsError}
        wsStatus={wsStatus}
        acknowledgingIds={acknowledgingIds}
        browserNotifySupported={browserNotifySupported}
        browserNotifyPermission={browserNotifyPermission}
        browserNotifyEnabled={browserNotifyEnabled}
        onToggleBrowserNotify={handleToggleBrowserNotify}
        onAcknowledge={handleAcknowledge}
        onRefresh={fetchHistory}
      />

      <FloatingCompanion
        catId={activeNav.cat}
        systemState={catState}
        label={lastAlert || `Live status for ${projectName}`}
        href={`/projects/${projectId}/incidents`}
      />
    </div>
  );
}
