import { type CatActivity, type CatId, POSE_ORDER, UNIVERSE_COLORS, resolveCharacterId } from "./universe";

export type CatState =
  | "idle"
  | "working"
  | "healthy"
  | "warning"
  | "critical"
  | "success"
  | "offline";

export type InteractionState = "normal" | "dragging" | "interacting" | "paused";

export const VALID_CAT_STATES: ReadonlySet<CatState> = new Set([
  "idle",
  "working",
  "healthy",
  "warning",
  "critical",
  "success",
  "offline",
]);

export const DEFAULT_EVENT_FILTERS: readonly string[] = [
  "incident",
  "cost",
  "approval",
  "verification",
];

export const IGNORED_EVENT_TYPES = new Set(["ping", "pong", "preview", "decorative"]);
export const SILENT_EVENT_TYPES = new Set([
  "ping",
  "pong",
  "preview",
  "decorative",
  "connected",
  "state",
  "device_updated",
  "notification_ack",
]);
export const DECORATIVE_SOURCES = new Set(["preview", "simulated", "decorative"]);
const URGENT_STATES = new Set<CatState>(["critical", "warning"]);

export const STATE_LABELS: Record<CatState, string> = {
  idle: "Idle — watching quietly",
  working: "Working — investigating incident",
  healthy: "Healthy — all systems nominal",
  warning: "Warning — attention recommended",
  critical: "Critical — incident detected!",
  success: "Success — fix verified!",
  offline: "Offline — disconnected",
};

export const STATE_COLORS: Record<CatState, string> = {
  idle: UNIVERSE_COLORS.inkMuted,
  working: UNIVERSE_COLORS.electricBlue,
  healthy: UNIVERSE_COLORS.softMint,
  warning: UNIVERSE_COLORS.sunsetOrange,
  critical: UNIVERSE_COLORS.coralPink,
  success: UNIVERSE_COLORS.goldenYellow,
  offline: UNIVERSE_COLORS.borderStrong,
};

export const STATE_TO_ACTIVITY: Record<CatState, CatActivity> = {
  idle: "idle",
  working: "working",
  healthy: "happy",
  warning: "thinking",
  critical: "alert",
  success: "celebrating",
  offline: "sleeping",
};

const SEVERITY_TO_STATE: Record<string, CatState> = {
  critical: "critical",
  error: "critical",
  warning: "warning",
  success: "success",
  healthy: "healthy",
  info: "healthy",
};

export interface SentinelEventPayload {
  type?: string;
  id?: string;
  org_id?: string;
  project_id?: string | null;
  device_id?: string;
  severity?: string;
  category?: string;
  title?: string;
  body?: string;
  link?: string;
  cat_state?: string;
  created_at?: string;
  acknowledged_at?: string | null;
  acknowledged_by_type?: string | null;
  open_incidents?: number;
  projects?: number;
  event_filters?: string[];
  device_paused?: boolean;
  paused?: boolean;
  enabled?: boolean;
  online?: boolean;
  decorative?: boolean;
  source?: string;
}

export function normalizeEventFilters(filters: readonly string[]): string[] {
  return [...new Set(filters.map((f) => String(f).trim().toLowerCase()).filter(Boolean))].sort();
}

function coerceCatState(value: unknown): CatState | null {
  const raw = String(value ?? "").trim().toLowerCase();
  return VALID_CAT_STATES.has(raw as CatState) ? (raw as CatState) : null;
}

function coerceActivity(value: unknown): CatActivity | null {
  const raw = String(value ?? "").trim().toLowerCase();
  return (POSE_ORDER as readonly string[]).includes(raw) ? (raw as CatActivity) : null;
}

export class CatStateMachine {
  state: CatState;
  deviceId: string | null = null;
  paused = false;
  quietMode = false;
  allowCriticalInQuiet = true;
  reducedMotion = false;
  eventFilters: Set<string>;
  online = false;
  openIncidents = 0;
  projects = 0;
  activeCharacter: CatId;
  previewActivity: CatActivity | null = null;
  activityHint: CatActivity | null = null;
  lastMessage = "";
  lastLink = "";

  private dragging = false;
  private interacting = false;
  private hasAuthoritativeState = false;

  constructor(options?: {
    state?: CatState;
    deviceId?: string | null;
    eventFilters?: Iterable<string>;
    activeCharacter?: string;
    quietMode?: boolean;
    allowCriticalInQuiet?: boolean;
    reducedMotion?: boolean;
  }) {
    this.state = options?.state ?? "offline";
    this.deviceId = options?.deviceId ?? null;
    this.eventFilters = new Set(
      options?.eventFilters ? [...options.eventFilters].map((f) => f.toLowerCase()) : DEFAULT_EVENT_FILTERS,
    );
    this.activeCharacter = resolveCharacterId(options?.activeCharacter);
    this.quietMode = Boolean(options?.quietMode);
    this.allowCriticalInQuiet = options?.allowCriticalInQuiet ?? true;
    this.reducedMotion = Boolean(options?.reducedMotion);
  }

  get activity(): CatActivity {
    if (this.previewActivity !== null) {
      return this.previewActivity;
    }
    if (this.activityHint !== null && this.state === "working") {
      return this.activityHint;
    }
    return STATE_TO_ACTIVITY[this.state] ?? "idle";
  }

  get interactionState(): InteractionState {
    if (this.dragging) return "dragging";
    if (this.paused) return "paused";
    if (this.interacting) return "interacting";
    return "normal";
  }

  get label(): string {
    const base = STATE_LABELS[this.state] ?? STATE_LABELS.idle;
    if (this.paused) return `${base} (paused)`;
    if (this.quietMode) return `${base} (quiet)`;
    return base;
  }

  get accentColor(): string {
    return STATE_COLORS[this.state] ?? STATE_COLORS.idle;
  }

  setDeviceId(deviceId: string | null): void {
    this.deviceId = deviceId && deviceId.trim().length > 0 ? deviceId.trim() : null;
  }

  transition(next: string | CatState, message = "", link = ""): CatState {
    this.state = coerceCatState(next) ?? "idle";
    if (this.state === "offline") {
      this.online = false;
    }
    if (message) this.lastMessage = message;
    if (link) this.lastLink = link;
    return this.state;
  }

  setOnline(online: boolean): CatState {
    this.online = Boolean(online);
    if (!this.online) {
      this.state = "offline";
      this.hasAuthoritativeState = false;
    }
    return this.state;
  }

  setCharacter(catId: string): CatId {
    this.activeCharacter = resolveCharacterId(catId);
    return this.activeCharacter;
  }

  setActivity(activity: string | CatActivity | null): CatActivity {
    if (activity === null) {
      this.previewActivity = null;
      this.interacting = false;
    } else {
      this.previewActivity = coerceActivity(activity);
    }
    return this.activity;
  }

  pet(): CatActivity {
    this.interacting = true;
    this.previewActivity = "happy";
    return this.activity;
  }

  setDragging(dragging: boolean): InteractionState {
    this.dragging = Boolean(dragging);
    return this.interactionState;
  }

  setPaused(paused: boolean): InteractionState {
    this.paused = Boolean(paused);
    return this.interactionState;
  }

  setQuietMode(enabled: boolean, allowCritical?: boolean): InteractionState {
    this.quietMode = Boolean(enabled);
    if (allowCritical !== undefined) {
      this.allowCriticalInQuiet = Boolean(allowCritical);
    }
    return this.interactionState;
  }

  /**
   * Apply server-owned device metadata (`paused`, `event_filters`) without
   * triggering local echo writes. Returns true if any value changed.
   */
  applyServerDeviceMeta(meta: {
    device_id?: string;
    device_paused?: boolean;
    paused?: boolean;
    event_filters?: string[];
  }): boolean {
    if (meta.device_id && this.deviceId && meta.device_id !== this.deviceId) {
      return false;
    }
    let changed = false;
    if (typeof meta.device_id === "string" && meta.device_id.trim().length > 0 && !this.deviceId) {
      this.deviceId = meta.device_id.trim();
    }
    const pausedValue =
      typeof meta.paused === "boolean"
        ? meta.paused
        : typeof meta.device_paused === "boolean"
          ? meta.device_paused
          : undefined;
    if (pausedValue !== undefined && this.paused !== pausedValue) {
      this.paused = pausedValue;
      changed = true;
    }
    if (Array.isArray(meta.event_filters)) {
      const normalized = normalizeEventFilters(meta.event_filters);
      const current = [...this.eventFilters].sort();
      if (
        normalized.length !== current.length ||
        normalized.some((val, idx) => val !== current[idx])
      ) {
        this.eventFilters = new Set(normalized);
        changed = true;
      }
    }
    return changed;
  }

  shouldNotify(event: SentinelEventPayload): boolean {
    if (!event || typeof event !== "object" || this.paused) return false;
    const type = String(event.type ?? "").trim().toLowerCase();
    const source = String(event.source ?? "").trim().toLowerCase();
    if (SILENT_EVENT_TYPES.has(type) || DECORATIVE_SOURCES.has(source) || Boolean(event.decorative)) {
      return false;
    }
    if (this.eventFilters.size === 0) return false;
    const category = String(event.category ?? "").trim().toLowerCase();
    if (category) {
      return this.eventFilters.has(category);
    }
    return true;
  }

  handleEvent(event: SentinelEventPayload): { state: CatState; notify: boolean } {
    if (!event || typeof event !== "object") {
      return { state: this.state, notify: false };
    }
    const type = String(event.type ?? "").trim().toLowerCase();
    const source = String(event.source ?? "").trim().toLowerCase();
    if (IGNORED_EVENT_TYPES.has(type) || DECORATIVE_SOURCES.has(source) || Boolean(event.decorative)) {
      return { state: this.state, notify: false };
    }

    if (type === "notification_ack") {
      return { state: this.state, notify: false };
    }

    if (type === "device_updated") {
      this.applyServerDeviceMeta(event);
      return { state: this.state, notify: false };
    }

    const msg = String(event.title || event.body || "");
    const link = String(event.link || "");

    if (typeof event.open_incidents === "number" && Number.isFinite(event.open_incidents)) {
      this.openIncidents = Math.max(0, Math.floor(event.open_incidents));
    }
    if (typeof event.projects === "number" && Number.isFinite(event.projects)) {
      this.projects = Math.max(0, Math.floor(event.projects));
    }

    if (type === "connected") {
      this.online = true;
      const target = coerceCatState(event.cat_state);
      if (target !== null && (!this.hasAuthoritativeState || this.state === "offline")) {
        this.transition(target, msg, link);
        this.hasAuthoritativeState = true;
      }
      return { state: this.state, notify: false };
    }

    if (type === "state") {
      if (event.online !== false) {
        this.online = true;
      }
      this.applyServerDeviceMeta(event);
      const target = coerceCatState(event.cat_state);
      if (target !== null) {
        this.transition(target, msg, link);
        this.hasAuthoritativeState = true;
        this.activityHint = null;
        if (URGENT_STATES.has(target)) {
          this.previewActivity = null;
        }
      } else {
        if (msg) this.lastMessage = msg;
        if (link) this.lastLink = link;
      }
      return { state: this.state, notify: false };
    }

    let target = coerceCatState(event.cat_state);
    if (target === null) {
      const severity = String(event.severity ?? "").trim().toLowerCase();
      const category = String(event.category ?? "").trim().toLowerCase();
      target = category === "investigation" ? "working" : (SEVERITY_TO_STATE[severity] ?? null);
    }

    if (target !== null) {
      this.transition(target, msg, link);
      this.hasAuthoritativeState = true;
      const category = String(event.category ?? "").trim().toLowerCase();
      if (target === "working" && (category === "investigation" || category === "agent_executing")) {
        this.activityHint = "investigating";
      } else if (type === "recovered") {
        this.activityHint = "excited";
      } else {
        this.activityHint = null;
      }
      if (URGENT_STATES.has(target)) {
        this.previewActivity = null;
      }
    } else {
      if (msg) this.lastMessage = msg;
      if (link) this.lastLink = link;
    }

    return { state: this.state, notify: this.shouldNotify(event) };
  }
}
