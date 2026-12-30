import { describe, expect, it } from "vitest";
import { NotificationController } from "../lib/notificationController";

describe("NotificationController", () => {
  it("deduplicates, queues by severity, persists critical alerts, and handles quiet mode", () => {
    let now = 10000;
    const nc = new NotificationController({ clock: () => now, dedupWindowMs: 60000 });

    const info = nc.ingestEvent({ id: "i1", severity: "info", title: "All good" }, true);
    expect(info?.title).toBe("All good");
    expect(nc.ingestEvent({ id: "i1", severity: "info", title: "All good" }, true)).toBeNull();

    const crit = nc.ingestEvent(
      { id: "c1", severity: "critical", category: "incident", title: "429 spike" },
      true,
    );
    expect(crit?.persistent).toBe(true);
    expect(nc.active?.eventId).toBe("c1");
    expect(nc.queueSize).toBe(1);

    // Auto-dismiss cannot close critical alerts
    expect(nc.dismissCurrent(false)?.eventId).toBe("c1");

    // Warning queues ahead of displaced info
    expect(nc.ingestEvent({ id: "w1", severity: "warning", title: "Cost up" }, true)).toBeNull();
    expect(nc.dismissCurrent(true)?.eventId).toBe("w1");
    nc.dismissCurrent(true);
    nc.dismissCurrent(true);
    expect(nc.active).toBeNull();

    // Quiet mode suppresses non-essential bubbles while allowing critical
    nc.setQuietMode(true, true);
    expect(nc.ingestEvent({ id: "i2", severity: "info", title: "Muted" }, true)).toBeNull();
    expect(nc.history.some((h) => h.eventId === "i2")).toBe(true);
    expect(nc.ingestEvent({ id: "c2", severity: "critical", title: "Urgent" }, true)?.eventId).toBe("c2");

    // Connection notices fire strictly on state transitions
    nc.setQuietMode(false);
    nc.dismissCurrent(true);
    expect(nc.notifyConnectionChange(false)?.title).toBe("Disconnected from Sentinel");
    expect(nc.notifyConnectionChange(false)).toBeNull();
    now += 2000;
    expect(nc.notifyConnectionChange(true)?.title).toBe("Connected to Sentinel");
  });

  it("merges historical notifications without duplicating live alerts or popping old bubbles", () => {
    const nc = new NotificationController({ clock: () => 50000 });

    const live = nc.ingestEvent(
      {
        id: "n-live",
        severity: "critical",
        category: "incident",
        title: "Live outage",
        created_at: "2026-12-30T10:05:00Z",
      },
      true,
    );
    expect(live?.eventId).toBe("n-live");

    const merged = nc.mergeHistorical([
      {
        id: "n-live",
        severity: "critical",
        category: "incident",
        title: "Live outage",
        created_at: "2026-12-30T10:05:00Z",
      },
      {
        id: "n-old",
        severity: "warning",
        category: "cost",
        title: "Older spend notice",
        created_at: "2026-12-30T09:00:00Z",
      },
      {
        id: "n-ack",
        severity: "critical",
        category: "incident",
        title: "Previously resolved",
        created_at: "2026-12-30T08:00:00Z",
        acknowledged_at: "2026-12-30T08:05:00Z",
      },
    ]);

    expect(merged).toEqual({ added: 2, updated: 0 });
    expect(nc.history.map((h) => h.eventId)).toEqual(["n-live", "n-old", "n-ack"]);
    // Merging history does not push old items onto active bubble queue.
    expect(nc.queueSize).toBe(0);
    // Live WS redelivery of historical item is deduplicated.
    expect(nc.ingestEvent({ id: "n-old", severity: "warning", title: "Older spend notice" }, true)).toBeNull();
  });

  it("syncs acknowledgements across active bubble, queue, history, and historical merge", () => {
    const nc = new NotificationController({ clock: () => 90000 });

    nc.ingestEvent({ id: "c1", severity: "critical", title: "Primary outage" }, true);
    nc.ingestEvent({ id: "w1", severity: "warning", title: "Secondary warn" }, true);
    nc.ingestEvent({ id: "w2", severity: "warning", title: "Third warn" }, true);

    expect(nc.unacknowledgedCritical?.eventId).toBe("c1");
    expect(nc.queueSize).toBe(2);

    // Synced ack removes queued item without disturbing active bubble.
    expect(nc.acknowledgeById("w1", "2026-12-30T10:00:00Z")).toBe(true);
    expect(nc.queueSize).toBe(1);
    expect(nc.history.find((h) => h.eventId === "w1")?.acknowledgedAt).toBe("2026-12-30T10:00:00Z");

    // Synced ack of active critical bubble dismisses it and promotes next queued item.
    expect(nc.acknowledgeById("c1", "2026-12-30T10:01:00Z")).toBe(true);
    expect(nc.active?.eventId).toBe("w2");
    expect(nc.unacknowledgedCritical).toBeNull();

    // Historical merge updates already-present unacknowledged item if server marks it acked.
    const merged = nc.mergeHistorical([
      {
        id: "w2",
        severity: "warning",
        title: "Third warn",
        acknowledged_at: "2026-12-30T10:02:00Z",
      },
    ]);
    expect(merged.updated).toBe(1);
    expect(nc.active).toBeNull();
  });
});
