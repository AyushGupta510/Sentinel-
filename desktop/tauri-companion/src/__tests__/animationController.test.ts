import { describe, expect, it } from "vitest";
import { AnimationController } from "../lib/animationController";
import { CatStateMachine } from "../lib/stateMachine";

describe("AnimationController", () => {
  it("prioritizes critical alerts, thinking, walking, quiet sleep, and disconnected sad pose", () => {
    let now = 1000;
    const sm = new CatStateMachine({ state: "idle" });
    const ctrl = new AnimationController(sm, { clock: () => now, rand: () => 0.5 });

    expect(ctrl.step().behavior).toBe("idle");

    now += 6000;
    expect(ctrl.step().pose).toBe("blink");

    ctrl.notifyMovement(-10, 500);
    const walk = ctrl.step();
    expect(walk.behavior).toBe("walking");
    expect(walk.flipX).toBe(true);

    now += 1000;
    ctrl.setThinkingRequest(true);
    expect(ctrl.step().behavior).toBe("thinking");
    ctrl.setThinkingRequest(false);

    sm.transition("working");
    expect(ctrl.step().pose).toBe("working");

    sm.transition("healthy");
    sm.setQuietMode(true, true);
    expect(ctrl.step().pose).toBe("sleeping");

    sm.transition("critical");
    ctrl.setThinkingRequest(true);
    ctrl.notifyMovement(-5);
    expect(ctrl.step().pose).toBe("alert");
    ctrl.setThinkingRequest(false);

    now += 1000;
    sm.setQuietMode(false);
    sm.setOnline(false);
    const disc = ctrl.step();
    expect(disc.behavior).toBe("disconnected");
    expect(disc.pose).toBe("sad");

    sm.online = true;
    sm.transition("success");
    expect(ctrl.step().behavior).toBe("celebrating");
  });
});
