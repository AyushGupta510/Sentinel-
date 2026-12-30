import { type SentinelEventPayload } from "./stateMachine";

export interface DesktopStateResponse {
  device_id?: string;
  device_name?: string;
  paused?: boolean;
  event_filters?: string[];
  cat_state?: string;
  open_incidents?: number;
  projects?: number;
  unacknowledged_count?: number;
  dashboard_url?: string;
  expires_at?: string | null;
  updated_at?: string;
}

export interface DesktopNotificationsResponse {
  items: SentinelEventPayload[];
  total: number;
  has_more: boolean;
}

export interface NotificationAckResponse {
  id: string;
  acknowledged_at: string;
  acknowledged_by_type: string;
  already_acknowledged: boolean;
}

export interface DesktopDeviceUpdateResponse {
  id?: string;
  device_id?: string;
  enabled?: boolean;
  paused?: boolean;
  event_filters?: string[];
}

export type AssistantSource =
  | "sentinel_live_state"
  | "existing_investigation"
  | "dashboard_redirect";

export interface DesktopAskLink {
  label?: string;
  url?: string;
  href?: string;
}

export interface DesktopAskResponse {
  answer: string;
  source: AssistantSource;
  health_status?: string;
  open_incidents?: number;
  projects?: number;
  links?: Array<string | DesktopAskLink>;
  generated_at?: string;
}

export interface PairClaimResponse {
  device_id: string;
  org_id: string;
  device_name: string;
  pairing_token: string;
  enabled: boolean;
  paused: boolean;
  event_filters: string[];
  expires_at?: string | null;
  api_url?: string;
  dashboard_url?: string;
}

export interface SentinelDesktopClientOptions {
  apiUrl: string;
  deviceToken: string;
  onEvent: (ev: SentinelEventPayload) => void;
  onConnectionChange: (online: boolean) => void;
  onAuthError?: (message: string) => void;
  onNotificationsRecovered?: (items: SentinelEventPayload[]) => void;
  initialBackoffMs?: number;
  maxBackoffMs?: number;
}

const WS_CLOSE_UNAUTHORIZED = 4401;

export class SentinelDesktopClient {
  readonly apiUrl: string;
  private readonly deviceToken: string;
  private readonly onEvent: (ev: SentinelEventPayload) => void;
  private readonly onConnectionChange: (online: boolean) => void;
  private readonly onAuthError?: (message: string) => void;
  private readonly onNotificationsRecovered?: (items: SentinelEventPayload[]) => void;
  private readonly initialBackoffMs: number;
  private readonly maxBackoffMs: number;

  lastHttpStatus: number | null = null;
  apiReachable = false;
  wsConnected = false;

  private stopped = true;
  private authFailed = false;
  private ws: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof globalThis.setTimeout> | null = null;
  private pingTimer: ReturnType<typeof globalThis.setInterval> | null = null;
  private backoffMs: number;

  constructor(options: SentinelDesktopClientOptions) {
    this.apiUrl = options.apiUrl.replace(/\/+$/, "");
    this.deviceToken = options.deviceToken;
    this.onEvent = options.onEvent;
    this.onConnectionChange = options.onConnectionChange;
    this.onAuthError = options.onAuthError;
    this.onNotificationsRecovered = options.onNotificationsRecovered;
    this.initialBackoffMs = Math.max(100, options.initialBackoffMs ?? 1000);
    this.maxBackoffMs = Math.max(this.initialBackoffMs, options.maxBackoffMs ?? 30000);
    this.backoffMs = this.initialBackoffMs;
  }

  toString(): string {
    return `SentinelDesktopClient(apiUrl=${this.apiUrl}, deviceToken='***')`;
  }

  wsUrl(): string {
    const parsed = new URL(this.apiUrl);
    const scheme = parsed.protocol === "https:" ? "wss:" : "ws:";
    const basePath = parsed.pathname.replace(/\/+$/, "");
    return `${scheme}//${parsed.host}${basePath}/ws/notifications?token=${encodeURIComponent(this.deviceToken)}`;
  }

  static buildStateEvent(state: DesktopStateResponse, wsConnected?: boolean): SentinelEventPayload {
    return {
      type: "state",
      device_id: state.device_id,
      cat_state: state.cat_state,
      open_incidents: state.open_incidents ?? 0,
      projects: state.projects ?? 0,
      event_filters: state.event_filters,
      device_paused: Boolean(state.paused),
      paused: Boolean(state.paused),
      online: wsConnected,
      title: `${state.open_incidents ?? 0} open incident(s)`,
    };
  }

  static parseWsMessage(raw: string): SentinelEventPayload | null {
    let parsed: unknown;
    try {
      parsed = JSON.parse(raw);
    } catch {
      return null;
    }
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return null;
    }
    const payload = parsed as SentinelEventPayload;
    const type = String(payload.type ?? "").trim().toLowerCase();
    if (type === "ping" || type === "pong") {
      return null;
    }
    return payload;
  }

  static async claimPairing(params: {
    apiUrl: string;
    pairingCode: string;
    deviceName?: string;
    platform?: string;
  }): Promise<PairClaimResponse> {
    const baseUrl = params.apiUrl.trim().replace(/\/+$/, "");
    if (!baseUrl.startsWith("http://") && !baseUrl.startsWith("https://")) {
      throw new Error("API URL must start with http:// or https://");
    }
    const code = params.pairingCode.trim().toUpperCase();
    if (!code) {
      throw new Error("Enter the pairing code shown in the Sentinel dashboard.");
    }

    const controller = new AbortController();
    const timer = globalThis.setTimeout(() => controller.abort(), 10000);
    try {
      const resp = await fetch(`${baseUrl}/api/v1/desktop/pair/claim`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          pairing_code: code,
          device_name: params.deviceName?.trim() || "Sentinel Desktop",
          platform: params.platform?.trim() || "desktop",
        }),
        signal: controller.signal,
      });

      if (!resp.ok) {
        let detail = "";
        try {
          const errBody = (await resp.json()) as { detail?: string; message?: string };
          detail = errBody?.detail || errBody?.message || "";
        } catch {
          detail = "";
        }
        if (resp.status === 400 || resp.status === 401 || resp.status === 404) {
          throw new Error(detail || "Invalid, used, or expired pairing code.");
        }
        throw new Error(detail || `Pairing failed (HTTP ${resp.status}).`);
      }

      const data = (await resp.json()) as PairClaimResponse;
      if (!data || typeof data !== "object" || !data.pairing_token) {
        throw new Error("Server returned an incomplete pairing response.");
      }
      return data;
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") {
        throw new Error("Timed out reaching Sentinel API. Check the API URL and try again.");
      }
      throw err;
    } finally {
      globalThis.clearTimeout(timer);
    }
  }

  private handleAuthError(message: string): void {
    if (this.authFailed) return;
    this.authFailed = true;
    this.apiReachable = false;
    this.wsConnected = false;
    this.stopped = true;
    this.clearTimers();
    if (this.ws) {
      const socket = this.ws;
      this.ws = null;
      try {
        socket.close();
      } catch {
        // ignore close errors
      }
    }
    this.onConnectionChange(false);
    this.onAuthError?.(message);
  }

  private async requestJson<T>(
    path: string,
    init: { method: string; body?: unknown; timeoutMs?: number },
  ): Promise<T | null> {
    if (!this.deviceToken || this.authFailed) return null;
    const controller = new AbortController();
    const timer = globalThis.setTimeout(() => controller.abort(), init.timeoutMs ?? 6000);
    try {
      const headers: Record<string, string> = {
        "X-Sentinel-Device-Token": this.deviceToken,
      };
      if (init.body !== undefined) {
        headers["Content-Type"] = "application/json";
      }
      const resp = await fetch(`${this.apiUrl}${path}`, {
        method: init.method,
        headers,
        body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
        signal: controller.signal,
      });
      this.lastHttpStatus = resp.status;
      if (resp.status === 401) {
        this.handleAuthError("Device token expired or revoked. Please re-pair this device.");
        return null;
      }
      if (!resp.ok) {
        return null;
      }
      this.apiReachable = true;
      const data = await resp.json();
      return data && typeof data === "object" ? (data as T) : null;
    } catch {
      this.lastHttpStatus = null;
      this.apiReachable = false;
      return null;
    } finally {
      globalThis.clearTimeout(timer);
    }
  }

  async fetchState(): Promise<DesktopStateResponse | null> {
    const data = await this.requestJson<DesktopStateResponse>("/api/v1/desktop/state", {
      method: "GET",
    });
    return data && !Array.isArray(data) ? data : null;
  }

  async fetchNotifications(limit = 30, offset = 0): Promise<DesktopNotificationsResponse | null> {
    const data = await this.requestJson<DesktopNotificationsResponse>(
      `/api/v1/desktop/notifications?limit=${encodeURIComponent(String(limit))}&offset=${encodeURIComponent(String(offset))}`,
      { method: "GET" },
    );
    if (!data || !Array.isArray(data.items)) return null;
    return data;
  }

  async acknowledgeNotification(notificationId: string): Promise<NotificationAckResponse | null> {
    const id = notificationId.trim();
    if (!id) return null;
    return this.requestJson<NotificationAckResponse>(
      `/api/v1/desktop/notifications/${encodeURIComponent(id)}/acknowledge`,
      { method: "POST" },
    );
  }

  async updateDevicePreferences(patch: {
    paused?: boolean;
    event_filters?: string[];
  }): Promise<DesktopDeviceUpdateResponse | null> {
    return this.requestJson<DesktopDeviceUpdateResponse>("/api/v1/desktop/me", {
      method: "PATCH",
      body: patch,
    });
  }

  async askAssistant(question: string): Promise<DesktopAskResponse | null> {
    const q = question.trim();
    if (!q) return null;
    const data = await this.requestJson<DesktopAskResponse>("/api/v1/desktop/ask", {
      method: "POST",
      body: { question: q },
      timeoutMs: 12000,
    });
    if (!data || typeof data.answer !== "string") return null;
    return data;
  }

  async fetchSummary(): Promise<DesktopAskResponse | null> {
    const data = await this.requestJson<DesktopAskResponse>("/api/v1/desktop/summary", {
      method: "GET",
      timeoutMs: 10000,
    });
    if (!data || typeof data.answer !== "string") return null;
    return data;
  }

  start(): void {
    if (!this.stopped || !this.deviceToken || this.authFailed) return;
    this.stopped = false;
    this.backoffMs = this.initialBackoffMs;
    void this.connectCycle();
  }

  stop(): void {
    this.stopped = true;
    this.wsConnected = false;
    this.clearTimers();
    if (this.ws) {
      const socket = this.ws;
      this.ws = null;
      try {
        socket.close();
      } catch {
        // ignore close errors
      }
    }
  }

  private clearTimers(): void {
    if (this.reconnectTimer !== null) {
      globalThis.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.pingTimer !== null) {
      globalThis.clearInterval(this.pingTimer);
      this.pingTimer = null;
    }
  }

  private scheduleReconnect(): void {
    if (this.stopped || this.authFailed) return;
    this.clearTimers();
    const delay = this.backoffMs;
    this.backoffMs = Math.min(this.maxBackoffMs, this.backoffMs * 2);
    this.reconnectTimer = globalThis.setTimeout(() => {
      void this.connectCycle();
    }, delay);
  }

  private async connectCycle(): Promise<void> {
    if (this.stopped || this.authFailed) return;

    // Probe REST state first to catch 401/revoked tokens and pre-load state.
    // Do NOT emit onConnectionChange(true) here — WS connectivity is strictly socket.onopen.
    const state = await this.fetchState();
    if (this.stopped || this.authFailed) return;

    if (this.lastHttpStatus === 401) {
      this.handleAuthError("Device token expired or revoked. Please re-pair this device.");
      return;
    }

    try {
      const socket = new WebSocket(this.wsUrl());
      this.ws = socket;

      socket.onopen = () => {
        if (this.stopped || this.authFailed) {
          socket.close();
          return;
        }
        this.wsConnected = true;
        this.backoffMs = this.initialBackoffMs;
        this.onConnectionChange(true);

        if (state) {
          this.onEvent(SentinelDesktopClient.buildStateEvent(state, true));
        }

        // Recover recent notifications on connect & every reconnect (deduplicated downstream).
        void this.fetchNotifications(30, 0).then((res) => {
          if (res && !this.stopped && !this.authFailed) {
            this.onNotificationsRecovered?.(res.items);
          }
        });

        if (this.pingTimer !== null) globalThis.clearInterval(this.pingTimer);
        this.pingTimer = globalThis.setInterval(() => {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send("ping");
          }
        }, 15000);
      };

      socket.onmessage = (ev) => {
        if (typeof ev.data !== "string") return;
        const parsed = SentinelDesktopClient.parseWsMessage(ev.data);
        if (parsed) {
          this.onEvent(parsed);
        }
      };

      socket.onerror = () => {
        // onclose handles cleanup and backoff reconnect
      };

      socket.onclose = (ev) => {
        if (this.pingTimer !== null) {
          globalThis.clearInterval(this.pingTimer);
          this.pingTimer = null;
        }
        if (this.ws === socket) {
          this.ws = null;
        }
        this.wsConnected = false;

        if (ev && ev.code === WS_CLOSE_UNAUTHORIZED) {
          this.handleAuthError("Device token expired or revoked. Please re-pair this device.");
          return;
        }

        if (!this.stopped && !this.authFailed) {
          this.onConnectionChange(false);
          this.scheduleReconnect();
        }
      };
    } catch {
      this.wsConnected = false;
      if (!this.stopped && !this.authFailed) {
        this.onConnectionChange(false);
        this.scheduleReconnect();
      }
    }
  }
}
