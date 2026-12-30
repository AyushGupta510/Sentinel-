import { type CompanionSettings, DEFAULT_SETTINGS, sanitizeSettings } from "./settings";

export interface RuntimeConfig {
  api_url: string;
  dashboard_url: string;
  device_token: string;
  session_type: string;
  is_wayland: boolean;
  platform: string;
}

const STORAGE_KEY = "sentinel_companion_settings_v1";

export function isTauriRuntime(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

async function tauriInvoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke<T>(cmd, args);
}

export async function getRuntimeConfig(): Promise<RuntimeConfig> {
  if (isTauriRuntime()) {
    return tauriInvoke<RuntimeConfig>("get_runtime_config");
  }
  return {
    api_url: "http://localhost:8000",
    dashboard_url: "http://localhost:3000",
    device_token: "",
    session_type: "browser-preview",
    is_wayland: false,
    platform: "web",
  };
}

export async function loadSettings(): Promise<CompanionSettings> {
  if (isTauriRuntime()) {
    try {
      const s = await tauriInvoke<CompanionSettings>("load_settings");
      return sanitizeSettings(s);
    } catch {
      return DEFAULT_SETTINGS;
    }
  }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    return raw ? sanitizeSettings(JSON.parse(raw)) : DEFAULT_SETTINGS;
  } catch {
    return DEFAULT_SETTINGS;
  }
}

export async function saveSettings(settings: CompanionSettings): Promise<CompanionSettings> {
  const clean = sanitizeSettings(settings);
  if (isTauriRuntime()) {
    try {
      return await tauriInvoke<CompanionSettings>("save_settings", { settings: clean });
    } catch {
      return clean;
    }
  }
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(clean));
  } catch {
    // ignore storage errors
  }
  return clean;
}

export async function saveAnchorPosition(x?: number, y?: number): Promise<CompanionSettings | null> {
  if (!isTauriRuntime()) return null;
  try {
    const updated = await tauriInvoke<CompanionSettings>("save_anchor_position", { x, y });
    return sanitizeSettings(updated);
  } catch {
    return null;
  }
}

export async function isProgrammaticMove(): Promise<boolean> {
  if (!isTauriRuntime()) return false;
  try {
    return Boolean(await tauriInvoke<boolean>("is_programmatic_move"));
  } catch {
    return false;
  }
}

/**
 * Store the paired device token in OS-native credential storage.
 * Never persists to localStorage or companion.json.
 */
export async function storeDeviceToken(token: string): Promise<void> {
  if (!isTauriRuntime()) {
    // Browser preview intentionally refuses to persist secrets in localStorage.
    return;
  }
  await tauriInvoke<void>("store_device_token", { token });
}

export async function loadDeviceToken(): Promise<string | null> {
  if (!isTauriRuntime()) return null;
  try {
    const token = await tauriInvoke<string | null>("load_device_token");
    return token && token.trim().length > 0 ? token.trim() : null;
  } catch {
    return null;
  }
}

export async function clearDeviceToken(): Promise<void> {
  if (!isTauriRuntime()) return;
  try {
    await tauriInvoke<void>("clear_device_token");
  } catch {
    // non-fatal during sign-out cleanup
  }
}

export async function sendNativeNotification(
  title: string,
  body: string,
  critical: boolean,
): Promise<boolean> {
  if (!isTauriRuntime()) return false;
  try {
    return Boolean(await tauriInvoke<boolean>("send_native_notification", { title, body, critical }));
  } catch {
    return false;
  }
}

export async function setDashboardUrlNative(url: string): Promise<void> {
  if (!isTauriRuntime()) return;
  if (!url.startsWith("http://") && !url.startsWith("https://")) return;
  try {
    await tauriInvoke<void>("set_dashboard_url", { url });
  } catch {
    // non-fatal
  }
}

export async function openExternalUrl(url: string): Promise<void> {
  if (!url.startsWith("http://") && !url.startsWith("https://")) return;
  if (isTauriRuntime()) {
    await tauriInvoke("open_external", { url });
    return;
  }
  window.open(url, "_blank", "noopener,noreferrer");
}

export async function syncTrayState(
  statusLabel: string,
  quietMode: boolean,
  alwaysOnTop: boolean,
): Promise<void> {
  if (!isTauriRuntime()) return;
  try {
    await tauriInvoke("sync_tray_state", { statusLabel, quietMode, alwaysOnTop });
  } catch {
    // non-fatal
  }
}

export async function resizeCompanionWindow(
  width: number,
  height: number,
  anchorBottomRight: boolean,
): Promise<void> {
  if (!isTauriRuntime()) return;
  try {
    await tauriInvoke("resize_companion_window", { width, height, anchorBottomRight });
  } catch {
    // non-fatal
  }
}

export async function restoreCompanionPosition(): Promise<void> {
  if (!isTauriRuntime()) return;
  try {
    await tauriInvoke("restore_companion_position");
  } catch {
    // non-fatal
  }
}

export async function setWindowAlwaysOnTop(enabled: boolean): Promise<void> {
  if (!isTauriRuntime()) return;
  try {
    await tauriInvoke("set_always_on_top", { enabled });
  } catch {
    // non-fatal
  }
}

export async function startNativeDrag(): Promise<void> {
  if (!isTauriRuntime()) return;
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  await getCurrentWindow().startDragging();
}

export async function listenWindowBlur(cb: () => void): Promise<() => void> {
  if (!isTauriRuntime()) return () => {};
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  return getCurrentWindow().onFocusChanged(({ payload: focused }) => {
    if (!focused) cb();
  });
}

export async function listenWindowMoved(cb: (x: number, y: number) => void): Promise<() => void> {
  if (!isTauriRuntime()) return () => {};
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  return getCurrentWindow().onMoved(({ payload }) => {
    cb(payload.x, payload.y);
  });
}

export async function listenTrayEvent(name: string, cb: () => void): Promise<() => void> {
  if (!isTauriRuntime()) return () => {};
  const { listen } = await import("@tauri-apps/api/event");
  return listen(name, () => cb());
}
