export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
export const WS_URL = (process.env.NEXT_PUBLIC_WS_URL || API_URL.replace(/^http/, "ws")).replace(/\/$/, "");

export const DESKTOP_EVENT_FILTERS = ["incident", "cost", "approval", "verification"] as const;
export type DesktopEventFilter = (typeof DESKTOP_EVENT_FILTERS)[number];

export interface DesktopDevice {
  id: string;
  org_id: string;
  device_name: string;
  platform?: string | null;
  enabled: boolean;
  paused: boolean;
  event_filters: string[];
  online?: boolean;
  last_seen_at: string | null;
  expires_at?: string | null;
  revoked_at?: string | null;
  created_at?: string | null;
}

export interface DesktopPairStartResponse {
  pairing_code: string;
  expires_at: string;
  device_name: string;
  org_id: string;
  event_filters: string[];
}

export interface DesktopLegacyPairResponse {
  device_id: string;
  org_id: string;
  device_name: string;
  pairing_token: string;
  enabled: boolean;
  paused: boolean;
  event_filters: string[];
  expires_at?: string | null;
}

export interface NotificationItem {
  id: string;
  project_id: string | null;
  severity: string;
  category: string;
  title: string;
  body: string;
  link: string;
  cat_state: string;
  read_at: string | null;
  acknowledged_at?: string | null;
  acknowledged_by_type?: string | null;
  created_at: string;
}

export interface AcknowledgeNotificationResponse {
  id: string;
  acknowledged_at: string;
  acknowledged_by_type: string;
  already_acknowledged: boolean;
}

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("sentinel_access_token");
}

export function setTokens(access: string, refresh?: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem("sentinel_access_token", access);
  if (refresh) window.localStorage.setItem("sentinel_refresh_token", refresh);
}

export function clearTokens(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem("sentinel_access_token");
  window.localStorage.removeItem("sentinel_refresh_token");
}

function isAuthEndpoint(path: string): boolean {
  return (
    path.startsWith("/api/v1/auth/login") ||
    path.startsWith("/api/v1/auth/register") ||
    path.startsWith("/api/v1/auth/refresh")
  );
}

export async function apiFetch<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const resp = await fetch(`${API_URL}${path}`, { ...init, headers, cache: "no-store" });
  if (resp.status === 204) return undefined as T;
  const text = await resp.text();
  let data: any = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!resp.ok) {
    if (resp.status === 401 && token && !isAuthEndpoint(path)) {
      clearTokens();
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("sentinel:auth-expired"));
      }
      throw new ApiError(
        data?.detail || "Your session has expired. Please sign in again.",
        401
      );
    }
    throw new ApiError(
      data?.detail || `Request failed (${resp.status})`,
      resp.status
    );
  }
  return data as T;
}

export function startDesktopPairing(payload: {
  device_name?: string;
  org_id?: string;
  event_filters?: string[];
  expires_in_days?: number;
}): Promise<DesktopPairStartResponse> {
  return apiFetch<DesktopPairStartResponse>("/api/v1/desktop/pair/start", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function legacyPairDesktop(payload: {
  device_name?: string;
  org_id?: string;
  event_filters?: string[];
}): Promise<DesktopLegacyPairResponse> {
  return apiFetch<DesktopLegacyPairResponse>("/api/v1/desktop/pair", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listDesktopDevices(): Promise<DesktopDevice[]> {
  return apiFetch<DesktopDevice[]>("/api/v1/desktop/devices");
}

export function updateDesktopDevice(
  deviceId: string,
  payload: {
    enabled?: boolean;
    paused?: boolean;
    event_filters?: string[];
    device_name?: string;
  }
): Promise<Partial<DesktopDevice> & { id: string }> {
  return apiFetch(`/api/v1/desktop/devices/${encodeURIComponent(deviceId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function revokeDesktopDevice(deviceId: string): Promise<void> {
  return apiFetch<void>(`/api/v1/desktop/devices/${encodeURIComponent(deviceId)}`, {
    method: "DELETE",
  });
}

export function listNotifications(params?: {
  limit?: number;
  offset?: number;
  severity?: string;
  acknowledged?: boolean;
}): Promise<NotificationItem[]> {
  const query = new URLSearchParams();
  query.set("limit", String(params?.limit ?? 50));
  if (params?.offset !== undefined) query.set("offset", String(params.offset));
  if (params?.severity) query.set("severity", params.severity);
  if (params?.acknowledged !== undefined) {
    query.set("acknowledged", String(params.acknowledged));
  }
  return apiFetch<NotificationItem[]>(`/api/v1/notifications?${query.toString()}`);
}

export function acknowledgeNotification(
  notificationId: string
): Promise<AcknowledgeNotificationResponse> {
  return apiFetch<AcknowledgeNotificationResponse>(
    `/api/v1/notifications/${encodeURIComponent(notificationId)}/acknowledge`,
    { method: "POST" }
  );
}

export function fmtUsd(n: number | null | undefined, digits = 4): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "$0.0000";
  return `$${Number(n).toFixed(digits)}`;
}

export function fmtPct(n: number | null | undefined): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "0.0%";
  return `${(Number(n) * 100).toFixed(1)}%`;
}
