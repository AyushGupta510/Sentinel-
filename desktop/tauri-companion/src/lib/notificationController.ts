import { DECORATIVE_SOURCES, IGNORED_EVENT_TYPES, type SentinelEventPayload } from "./stateMachine";

export type NotificationSeverity = "info" | "success" | "warning" | "critical";

export const SEVERITY_PRIORITY: Record<NotificationSeverity, number> = {
  info: 0,
  success: 1,
  warning: 2,
  critical: 3,
};

export interface BubbleItem {
  eventId: string;
  dedupKey: string;
  severity: NotificationSeverity;
  severityLabel: string;
  category: string;
  title: string;
  body: string;
  link: string;
  catState: string;
  persistent: boolean;
  durationMs: number;
  timestamp: string;
  acknowledgedAt: string | null;
}

function normalizeSeverity(raw: unknown, catState: string): NotificationSeverity {
  const s = String(raw ?? "").trim().toLowerCase();
  if (s === "critical" || s === "error") return "critical";
  if (s === "warning") return "warning";
  if (s === "success" || s === "resolved" || s === "improved") return "success";
  if (s === "info" || s === "healthy") return "info";
  if (catState === "critical") return "critical";
  if (catState === "warning") return "warning";
  if (catState === "success") return "success";
  return "info";
}

function severityLabel(sev: NotificationSeverity): string {
  if (sev === "critical") return "CRITICAL";
  if (sev === "warning") return "WARNING";
  if (sev === "success") return "RESOLVED";
  return "INFO";
}

function toTimestampMs(iso: string): number {
  const ms = Date.parse(iso);
  return Number.isFinite(ms) ? ms : 0;
}

export class NotificationController {
  infoDurationMs: number;
  warningDurationMs: number;
  successDurationMs: number;
  dedupWindowMs: number;
  maxQueue: number;
  maxHistory: number;
  quietMode = false;
  allowCriticalInQuiet = true;

  private activeItem: BubbleItem | null = null;
  private queue: BubbleItem[] = [];
  private seen = new Map<string, number>();
  private historyItems: BubbleItem[] = [];
  private wasOffline = false;
  private readonly clock: () => number;

  constructor(options?: {
    infoDurationMs?: number;
    warningDurationMs?: number;
    successDurationMs?: number;
    dedupWindowMs?: number;
    maxQueue?: number;
    maxHistory?: number;
    clock?: () => number;
  }) {
    this.infoDurationMs = Math.max(2000, options?.infoDurationMs ?? 5500);
    this.warningDurationMs = Math.max(3000, options?.warningDurationMs ?? 9000);
    this.successDurationMs = Math.max(2500, options?.successDurationMs ?? 6000);
    this.dedupWindowMs = Math.max(1000, options?.dedupWindowMs ?? 60000);
    this.maxQueue = Math.max(1, options?.maxQueue ?? 20);
    this.maxHistory = Math.max(5, options?.maxHistory ?? 50);
    this.clock = options?.clock ?? (() => Date.now());
  }

  get active(): BubbleItem | null {
    return this.activeItem;
  }

  get queueSize(): number {
    return this.queue.length;
  }

  get history(): BubbleItem[] {
    return [...this.historyItems];
  }

  /**
   * Returns the most urgent unacknowledged critical alert (active bubble first,
   * then newest unacknowledged critical item from history).
   */
  get unacknowledgedCritical(): BubbleItem | null {
    if (this.activeItem?.persistent && !this.activeItem.acknowledgedAt) {
      return this.activeItem;
    }
    return (
      this.historyItems.find((item) => item.severity === "critical" && !item.acknowledgedAt) ?? null
    );
  }

  setQuietMode(quiet: boolean, allowCritical?: boolean): void {
    this.quietMode = Boolean(quiet);
    if (allowCritical !== undefined) {
      this.allowCriticalInQuiet = Boolean(allowCritical);
    }
  }

  updateDurations(infoMs: number, warningMs: number): void {
    this.infoDurationMs = Math.max(2000, infoMs);
    this.warningDurationMs = Math.max(3000, warningMs);
  }

  clearHistory(): void {
    this.historyItems = [];
  }

  private buildBubbleItem(event: SentinelEventPayload): BubbleItem | null {
    if (!event || typeof event !== "object") return null;
    const type = String(event.type ?? "").trim().toLowerCase();
    const source = String(event.source ?? "").trim().toLowerCase();
    if (
      IGNORED_EVENT_TYPES.has(type) ||
      type === "connected" ||
      type === "state" ||
      type === "device_updated" ||
      type === "notification_ack"
    ) {
      return null;
    }
    if (DECORATIVE_SOURCES.has(source) || Boolean(event.decorative)) return null;

    const eventId = String(event.id ?? "").trim();
    const catState = String(event.cat_state ?? "").trim().toLowerCase();
    const category = String(event.category ?? "system").trim().toLowerCase();
    const severity = normalizeSeverity(event.severity, catState);
    let title = String(event.title ?? "").trim();
    let body = String(event.body ?? "").trim();
    if (!title && !body) return null;
    if (!title) {
      title = body.slice(0, 96);
      body = "";
    }
    const persistent = severity === "critical";
    const durationMs = persistent
      ? 0
      : severity === "warning"
        ? this.warningDurationMs
        : severity === "success"
          ? this.successDurationMs
          : this.infoDurationMs;
    const ackRaw = event.acknowledged_at;
    const acknowledgedAt =
      typeof ackRaw === "string" && ackRaw.trim().length > 0 ? ackRaw.trim() : null;

    return {
      eventId,
      dedupKey: eventId
        ? `id:${eventId}`
        : `${category}:${severity}:${title.toLowerCase()}:${body.slice(0, 60).toLowerCase()}`,
      severity,
      severityLabel: severityLabel(severity),
      category,
      title: title.slice(0, 140),
      body: body.slice(0, 260),
      link: String(event.link ?? "").trim(),
      catState,
      persistent,
      durationMs,
      timestamp: String(event.created_at ?? new Date().toISOString()),
      acknowledgedAt,
    };
  }

  private pruneSeen(now: number): void {
    const cutoff = now - this.dedupWindowMs;
    for (const [k, ts] of this.seen.entries()) {
      if (ts < cutoff) this.seen.delete(k);
    }
    if (this.seen.size > 200) {
      const oldest = [...this.seen.entries()].sort((a, b) => a[1] - b[1]).slice(0, this.seen.size - 200);
      for (const [k] of oldest) this.seen.delete(k);
    }
  }

  private isDuplicate(item: BubbleItem, now: number): boolean {
    this.pruneSeen(now);
    if (this.activeItem?.dedupKey === item.dedupKey) return true;
    if (this.queue.some((q) => q.dedupKey === item.dedupKey)) return true;
    return this.seen.has(item.dedupKey);
  }

  private insertQueue(item: BubbleItem): void {
    if (this.queue.length >= this.maxQueue) {
      const dropIdx = this.queue.findIndex((x) => !x.persistent);
      if (dropIdx === -1) return;
      this.queue.splice(dropIdx, 1);
    }
    const prio = SEVERITY_PRIORITY[item.severity];
    const insertAt = this.queue.findIndex((x) => prio > SEVERITY_PRIORITY[x.severity]);
    if (insertAt === -1) {
      this.queue.push(item);
    } else {
      this.queue.splice(insertAt, 0, item);
    }
  }

  private enqueue(item: BubbleItem): BubbleItem | null {
    const now = this.clock();
    if (this.isDuplicate(item, now)) return null;

    this.seen.set(item.dedupKey, now);
    this.historyItems.unshift(item);
    if (this.historyItems.length > this.maxHistory) {
      this.historyItems.length = this.maxHistory;
    }

    if (item.acknowledgedAt) {
      return null;
    }

    if (this.quietMode && !(item.persistent && this.allowCriticalInQuiet)) {
      return null;
    }

    if (!this.activeItem) {
      this.activeItem = item;
      return item;
    }

    if (item.persistent && !this.activeItem.persistent) {
      const displaced = this.activeItem;
      this.activeItem = item;
      this.insertQueue(displaced);
      return item;
    }

    this.insertQueue(item);
    return null;
  }

  ingestEvent(event: SentinelEventPayload, shouldPresent: boolean): BubbleItem | null {
    if (!event || !shouldPresent) return null;
    const item = this.buildBubbleItem(event);
    if (!item) return null;
    return this.enqueue(item);
  }

  /**
   * Merge historical notifications fetched from GET /api/v1/desktop/notifications
   * on connect/reconnect without duplicating live alerts or re-popping old bubbles.
   */
  mergeHistorical(events: SentinelEventPayload[]): { added: number; updated: number } {
    const now = this.clock();
    let added = 0;
    let updated = 0;

    for (const ev of events) {
      const item = this.buildBubbleItem(ev);
      if (!item) continue;

      const existingIdx = this.historyItems.findIndex((h) => h.dedupKey === item.dedupKey);
      if (existingIdx !== -1) {
        const existing = this.historyItems[existingIdx];
        if (item.acknowledgedAt && !existing.acknowledgedAt) {
          this.historyItems[existingIdx] = { ...existing, acknowledgedAt: item.acknowledgedAt };
          updated += 1;
          if (this.activeItem?.dedupKey === item.dedupKey) {
            this.activeItem = this.queue.shift() ?? null;
          }
          this.queue = this.queue.filter((q) => q.dedupKey !== item.dedupKey);
        }
        continue;
      }

      // Mark key seen so an overlapping WS redelivery doesn't duplicate it.
      this.seen.set(item.dedupKey, now);
      this.historyItems.push(item);
      added += 1;
    }

    if (added > 0) {
      this.historyItems.sort((a, b) => toTimestampMs(b.timestamp) - toTimestampMs(a.timestamp));
      if (this.historyItems.length > this.maxHistory) {
        this.historyItems.length = this.maxHistory;
      }
    }

    return { added, updated };
  }

  /**
   * Mark a notification acknowledged locally (either from user click or synced
   * `notification_ack` WS event). Dismisses matching active bubble & removes from queue.
   */
  acknowledgeById(notificationId: string, acknowledgedAt?: string): boolean {
    const id = String(notificationId ?? "").trim();
    if (!id) return false;
    const ackTs =
      typeof acknowledgedAt === "string" && acknowledgedAt.trim().length > 0
        ? acknowledgedAt.trim()
        : new Date(this.clock()).toISOString();

    let changed = false;

    for (let i = 0; i < this.historyItems.length; i += 1) {
      const item = this.historyItems[i];
      if (item.eventId === id && !item.acknowledgedAt) {
        this.historyItems[i] = { ...item, acknowledgedAt: ackTs };
        changed = true;
      }
    }

    const beforeQueueLen = this.queue.length;
    this.queue = this.queue.filter((q) => q.eventId !== id);
    if (this.queue.length !== beforeQueueLen) {
      changed = true;
    }

    if (this.activeItem?.eventId === id) {
      this.activeItem = this.queue.shift() ?? null;
      changed = true;
    }

    return changed;
  }

  notifyConnectionChange(online: boolean): BubbleItem | null {
    if (!online) {
      if (this.wasOffline) return null;
      this.wasOffline = true;
      return this.enqueue({
        eventId: "",
        dedupKey: "connection:offline",
        severity: "warning",
        severityLabel: "WARNING",
        category: "connection",
        title: "Disconnected from Sentinel",
        body: "Reconnecting to backend monitoring in the background…",
        link: "",
        catState: "offline",
        persistent: false,
        durationMs: this.warningDurationMs,
        timestamp: new Date().toISOString(),
        acknowledgedAt: null,
      });
    }

    if (this.wasOffline) {
      this.wasOffline = false;
      this.seen.delete("connection:offline");
      if (this.activeItem?.category === "connection") {
        this.activeItem = null;
      }
      return this.enqueue({
        eventId: "",
        dedupKey: `connection:online:${Math.floor(this.clock() / 1000)}`,
        severity: "success",
        severityLabel: "RESOLVED",
        category: "connection",
        title: "Connected to Sentinel",
        body: "Live monitoring connection restored.",
        link: "",
        catState: "healthy",
        persistent: false,
        durationMs: 4500,
        timestamp: new Date().toISOString(),
        acknowledgedAt: null,
      });
    }
    return null;
  }

  dismissCurrent(userInitiated: boolean): BubbleItem | null {
    if (!this.activeItem) return null;
    if (this.activeItem.persistent && !userInitiated) {
      return this.activeItem;
    }
    this.activeItem = this.queue.shift() ?? null;
    return this.activeItem;
  }
}
