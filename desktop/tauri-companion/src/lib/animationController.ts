import { type CatState, type CatStateMachine } from "./stateMachine";
import { type CatActivity } from "./universe";

export interface AnimationFrame {
  pose: CatActivity;
  offsetX: number;
  offsetY: number;
  flipX: boolean;
  behavior: string;
}

export class AnimationController {
  private tick = 0;
  private blinkUntil = 0;
  private nextBlinkAt: number;
  private lookFlipUntil = 0;
  private nextLookAt: number;
  private glancePose: CatActivity | null = null;
  private glanceUntil = 0;
  private moveUntil = 0;
  private moveFacingLeft = false;
  private celebrateUntil = 0;
  private alertShakeUntil = 0;
  private thinkingRequest = false;
  private facingLeft = false;
  private lastState: CatState;
  private readonly clock: () => number;
  private readonly rand: () => number;

  constructor(
    private readonly machine: CatStateMachine,
    options?: { clock?: () => number; rand?: () => number },
  ) {
    this.clock = options?.clock ?? (() => performance.now());
    this.rand = options?.rand ?? Math.random;
    const now = this.clock();
    this.nextBlinkAt = now + 3600;
    this.nextLookAt = now + 9000;
    this.lastState = machine.state;
  }

  notifyMovement(dx: number, holdMs = 380): void {
    this.moveUntil = this.clock() + Math.max(120, holdMs);
    if (dx < 0) {
      this.moveFacingLeft = true;
      this.facingLeft = true;
    } else if (dx > 0) {
      this.moveFacingLeft = false;
      this.facingLeft = false;
    }
  }

  setThinkingRequest(active: boolean): void {
    this.thinkingRequest = Boolean(active);
  }

  onStateTransition(previous: CatState, current: CatState): void {
    if (previous === current) return;
    const now = this.clock();
    if (current === "critical" || current === "warning") {
      this.alertShakeUntil = now + (current === "critical" ? 2200 : 1400);
      this.celebrateUntil = 0;
      this.glancePose = null;
    } else if (current === "success") {
      this.celebrateUntil = now + 3500;
    } else if (current === "healthy" && (previous === "critical" || previous === "warning" || previous === "working")) {
      this.celebrateUntil = now + 2600;
    }
    this.lastState = current;
  }

  step(): AnimationFrame {
    const now = this.clock();
    this.tick = (this.tick + 1) % 10000;

    if (this.machine.state !== this.lastState) {
      this.onStateTransition(this.lastState, this.machine.state);
    }

    const reduced = this.machine.reducedMotion;
    const quiet = this.machine.quietMode;
    const allowCrit = this.machine.allowCriticalInQuiet;
    const state = this.machine.state;
    const moving = now < this.moveUntil;

    // 1. Critical alert always takes precedence (unless muted in quiet mode).
    if (state === "critical" && (!quiet || allowCrit)) {
      const shaking = !reduced && now < this.alertShakeUntil;
      return {
        pose: "alert",
        offsetX: shaking ? (this.tick % 4 < 2 ? -2 : 2) : 0,
        offsetY: reduced ? 0 : Math.floor(this.tick / 5) % 2 === 0 ? -1 : 0,
        flipX: false,
        behavior: "alert",
      };
    }

    // 2. Active user request inside interaction panel.
    if (this.thinkingRequest) {
      const pose: CatActivity = !reduced && Math.floor(this.tick / 10) % 4 === 3 ? "investigating" : "thinking";
      return {
        pose,
        offsetX: 0,
        offsetY: reduced ? 0 : Math.floor(this.tick / 8) % 2 === 0 ? -1 : 0,
        flipX: false,
        behavior: "thinking",
      };
    }

    // 3. Walking frames during window drag/reposition.
    if (moving && !quiet) {
      const pose: CatActivity = Math.floor(this.tick / 3) % 2 === 0 ? "walking" : "idle";
      return {
        pose,
        offsetX: 0,
        offsetY: reduced ? 0 : pose === "walking" ? -2 : 0,
        flipX: this.moveFacingLeft,
        behavior: "walking",
      };
    }

    // 4. Quiet mode puts Sentinel to calm sleep.
    if (quiet) {
      return {
        pose: "sleeping",
        offsetX: 0,
        offsetY: 0,
        flipX: false,
        behavior: "sleeping",
      };
    }

    // 5. Real operational states override idle quirks.
    if (state === "warning") {
      const shaking = !reduced && now < this.alertShakeUntil;
      const pose: CatActivity = !reduced && Math.floor(this.tick / 14) % 5 === 0 ? "alert" : "thinking";
      return {
        pose,
        offsetX: shaking ? (this.tick % 4 < 2 ? -1 : 1) : 0,
        offsetY: 0,
        flipX: false,
        behavior: "warning",
      };
    }

    if (state === "working") {
      let pose: CatActivity = this.machine.activityHint === "investigating" ? "investigating" : "working";
      if (!reduced && Math.floor(this.tick / 6) % 8 === 7) pose = "blink";
      return {
        pose,
        offsetX: 0,
        offsetY: reduced ? 0 : Math.floor(this.tick / 6) % 2 === 0 ? -1 : 0,
        flipX: false,
        behavior: "working",
      };
    }

    if (state === "offline") {
      return {
        pose: "sad",
        offsetX: 0,
        offsetY: 0,
        flipX: false,
        behavior: "disconnected",
      };
    }

    // 6. Transient celebration after success/recovery.
    if (state === "success" || now < this.celebrateUntil) {
      const pose: CatActivity = !reduced && Math.floor(this.tick / 5) % 2 === 0 ? "celebrating" : "happy";
      return {
        pose,
        offsetX: 0,
        offsetY: reduced ? 0 : pose === "celebrating" ? -3 : -1,
        flipX: false,
        behavior: "celebrating",
      };
    }

    // 7. Decorative preview (never mutates CatState).
    if (this.machine.previewActivity !== null) {
      return {
        pose: this.machine.previewActivity,
        offsetX: 0,
        offsetY: 0,
        flipX: false,
        behavior: this.machine.previewActivity,
      };
    }

    // 8. Restrained ambient idle/healthy behavior.
    if (reduced) {
      return { pose: "idle", offsetX: 0, offsetY: 0, flipX: false, behavior: "idle" };
    }

    if (now >= this.nextBlinkAt) {
      this.blinkUntil = now + 180;
      this.nextBlinkAt = now + 3200 + this.rand() * 2000;
    }

    if (now >= this.nextLookAt) {
      this.lookFlipUntil = now + 1600 + this.rand() * 1200;
      this.facingLeft = !this.facingLeft;
      if (this.rand() < 0.35) {
        this.glancePose = state === "healthy" ? "happy" : "investigating";
        this.glanceUntil = now + 1400;
      }
      this.nextLookAt = now + 8500 + this.rand() * 5500;
    }

    let pose: CatActivity = "idle";
    if (now < this.glanceUntil && this.glancePose) {
      pose = this.glancePose;
    } else if (now < this.blinkUntil) {
      pose = "blink";
    }

    return {
      pose,
      offsetX: 0,
      offsetY: Math.floor(this.tick / 16) % 2 === 0 ? -2 : 0,
      flipX: now < this.lookFlipUntil ? this.facingLeft : false,
      behavior: "idle",
    };
  }
}
