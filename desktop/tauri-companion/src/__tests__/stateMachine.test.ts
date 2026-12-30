import { describe, expect, it } from "vitest";
import { CatStateMachine } from "../lib/stateMachine";
import { FRAME_COUNT, POSE_ORDER, resolveCharacterId } from "../lib/universe";

describe("CatStateMachine", () => {
  it("matches all 13 sprite poses and resolves characters safely", () => {
    expect(POSE_ORDER.length).toBe(13);
    expect(FRAME_COUNT).toBe(13);
    expect(resolveCharacterId("NOVA")).toBe("nova");
    expect(resolveCharacterId("unknown")).toBe("sentinel");
  });

  it("ignores heartbeat and decorative events without overwriting real health", () => {
    const sm = new CatStateMachine({ state: "offline" });
    const res = sm.handleEvent({
      type: "state",
      cat_state: "critical",
      open_incidents: 3,
      projects: 2,
    });
    expect(res).toEqual({ state: "critical", notify: false });
    expect(sm.online).toBe(true);
    expect(sm.openIncidents).toBe(3);

    expect(sm.handleEvent({ type: "pong" })).toEqual({ state: "critical", notify: false });
    expect(sm.handleEvent({ type: "preview", cat_state: "healthy" })).toEqual({
      state: "critical",
      notify: false,
    });
    expect(sm.handleEvent({ type: "notification", cat_state: "healthy", decorative: true })).toEqual({
      state: "critical",
      notify: false,
    });
    expect(sm.handleEvent({ type: "connected", cat_state: "healthy" })).toEqual({
      state: "critical",
      notify: false,
    });
  });

  it("enforces pause, dragging-while-paused, and empty event filter suppression", () => {
    const sm = new CatStateMachine({ state: "healthy", eventFilters: ["incident", "approval"] });
    sm.setPaused(true);
    expect(sm.interactionState).toBe("paused");
    expect(sm.shouldNotify({ category: "incident", title: "Spike" })).toBe(false);

    sm.setDragging(true);
    expect(sm.interactionState).toBe("dragging");
    sm.setDragging(false);
    expect(sm.interactionState).toBe("paused");

    sm.setPaused(false);
    expect(sm.shouldNotify({ category: "INCIDENT", title: "Spike" })).toBe(true);
    expect(sm.shouldNotify({ category: "cost", title: "Spend" })).toBe(false);

    sm.eventFilters = new Set();
    expect(sm.shouldNotify({ category: "incident", title: "Spike" })).toBe(false);
  });

  it("clears decorative previews when urgent alerts arrive", () => {
    const sm = new CatStateMachine({ state: "healthy" });
    sm.setActivity("sleeping");
    expect(sm.activity).toBe("sleeping");
    const res = sm.handleEvent({
      type: "notification",
      category: "incident",
      severity: "critical",
      cat_state: "critical",
      title: "Outage",
    });
    expect(res).toEqual({ state: "critical", notify: true });
    expect(sm.previewActivity).toBeNull();
    expect(sm.activity).toBe("alert");
  });

  it("syncs device_updated metadata without echo loops or spurious alerts", () => {
    const sm = new CatStateMachine({ state: "healthy", deviceId: "dev_1" });

    // Mismatched device id is ignored.
    expect(
      sm.applyServerDeviceMeta({
        device_id: "dev_other",
        paused: true,
        event_filters: ["incident"],
      }),
    ).toBe(false);
    expect(sm.paused).toBe(false);

    // Matching device_updated updates paused + filters silently.
    const res = sm.handleEvent({
      type: "device_updated",
      device_id: "dev_1",
      paused: true,
      event_filters: ["cost", "INCIDENT"],
    });
    expect(res).toEqual({ state: "healthy", notify: false });
    expect(sm.paused).toBe(true);
    expect([...sm.eventFilters].sort()).toEqual(["cost", "incident"]);

    // Applying identical values returns false (no echo loop).
    expect(
      sm.applyServerDeviceMeta({
        device_id: "dev_1",
        paused: true,
        event_filters: ["incident", "cost"],
      }),
    ).toBe(false);

    // notification_ack is completely silent.
    expect(sm.handleEvent({ type: "notification_ack", id: "n1" })).toEqual({
      state: "healthy",
      notify: false,
    });

    // State event with explicit online: false does not prematurely mark online.
    sm.setOnline(false);
    sm.handleEvent({ type: "state", cat_state: "warning", online: false });
    expect(sm.online).toBe(false);
    expect(sm.state).toBe("warning");
  });
});
