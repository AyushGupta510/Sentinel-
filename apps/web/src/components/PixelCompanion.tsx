"use client";

import React, { useEffect, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import Link from "next/link";
import { X } from "lucide-react";
import { ASTRONAUT_CATS, CatId, POSE_INDEX } from "@/lib/universe";
import { SENTINEL_EASE } from "@/lib/motion";

const FRAME_COUNT = 13;

export type CompanionState =
  | "idle"
  | "walking"
  | "working"
  | "thinking"
  | "monitoring"
  | "alert"
  | "success";

export const COMPANION_STATES: {
  id: CompanionState;
  label: string;
  caption: string;
  dot: string;
  bg: string;
}[] = [
  { id: "idle", label: "Idle", caption: "Breathing & blinking on standby", dot: "#746D70", bg: "#F0F2ED" },
  { id: "walking", label: "Walking", caption: "Patrolling production routes", dot: "#1E78A3", bg: "#E8F6FC" },
  { id: "working", label: "Working", caption: "Typing inside telemetry terminal", dot: "#0F8E62", bg: "#E3F6EE" },
  { id: "thinking", label: "Thinking", caption: "Comparing models & eval scores", dot: "#6242C4", bg: "#F1ECFE" },
  { id: "monitoring", label: "Monitoring", caption: "Watching live latency & spend", dot: "#C79C08", bg: "#FDF3B6" },
  { id: "alert", label: "Alert", caption: "Flagging a retry spike anomaly", dot: "#CA4468", bg: "#FCE6EB" },
  { id: "success", label: "Success", caption: "Post-fix verification passed", dot: "#0F8E62", bg: "#B9E7D5" },
];

export function mapRawStateToCompanion(raw?: string): CompanionState {
  switch ((raw || "").toLowerCase()) {
    case "healthy":
    case "ok":
    case "monitoring":
      return "monitoring";
    case "warning":
    case "thinking":
    case "evaluation_running":
    case "high_token_usage":
    case "awaiting_approval":
    case "pending":
      return "thinking";
    case "critical":
    case "error":
    case "failed":
    case "alert":
    case "api_error":
    case "model_unavailable":
      return "alert";
    case "working":
    case "running":
    case "investigating":
    case "agent_executing":
      return "working";
    case "walking":
      return "walking";
    case "success":
    case "resolved":
    case "improved":
    case "recovered":
    case "celebrating":
    case "excited":
      return "success";
    default:
      return "idle";
  }
}

interface PixelCompanionProps {
  catId?: CatId;
  state?: CompanionState;
  systemState?: string;
  size?: number;
  interactive?: boolean;
  showProp?: boolean;
  showCaption?: boolean;
  flipX?: boolean;
  className?: string;
  onStateReact?: (state: CompanionState) => void;
}

/**
 * Crisp integer-scaled pixel-art terminal, monitor, thought, alert, and sparkle props
 * built with shapeRendering="crispEdges" so every pixel boundary stays razor sharp.
 */
function PixelProp({
  state,
  tick,
  scale,
}: {
  state: CompanionState;
  tick: number;
  scale: number;
}) {
  if (state === "working") {
    const lineW1 = 4 + ((tick * 2) % 6);
    const lineW2 = 2 + (((tick + 1) * 3) % 7);
    return (
      <svg
        width={Math.round(scale * 0.48)}
        height={Math.round(scale * 0.42)}
        viewBox="0 0 16 14"
        shapeRendering="crispEdges"
        className="pixelated pointer-events-none shrink-0"
        aria-hidden="true"
      >
        {/* Outer frame */}
        <rect x="0" y="0" width="16" height="11" fill="#211C1D" />
        <rect x="1" y="1" width="14" height="9" fill="#172420" />
        {/* Typing bars */}
        <rect x="2" y="2" width="3" height="1" fill="#FAE261" />
        <rect x="2" y="4" width={lineW1} height="1" fill="#B9E7D5" />
        <rect x="2" y="6" width={lineW2} height="1" fill="#F2A8B8" />
        {/* Blinking cursor */}
        {tick % 2 === 0 && <rect x={2 + lineW2 + 1} y="6" width="1" height="1" fill="#F8FAF7" />}
        {/* Stand & keyboard */}
        <rect x="6" y="11" width="4" height="1" fill="#211C1D" />
        <rect x="3" y="12" width="10" height="2" fill="#211C1D" />
        <rect x="4" y="12" width="8" height="1" fill="#746D70" />
      </svg>
    );
  }

  if (state === "monitoring") {
    const scanX = 2 + (tick % 10);
    const h1 = 2 + (tick % 3);
    const h2 = 4 - (tick % 2);
    const h3 = 2 + ((tick + 2) % 4);
    return (
      <svg
        width={Math.round(scale * 0.46)}
        height={Math.round(scale * 0.4)}
        viewBox="0 0 16 14"
        shapeRendering="crispEdges"
        className="pixelated pointer-events-none shrink-0"
        aria-hidden="true"
      >
        <rect x="0" y="0" width="16" height="11" fill="#211C1D" />
        <rect x="1" y="1" width="14" height="9" fill="#F8FAF7" />
        {/* Scan line */}
        <rect x={scanX} y="1" width="1" height="9" fill="#C5E7F5" />
        {/* Live bar chart */}
        <rect x="2" y={9 - h1} width="2" height={h1} fill="#0F8E62" />
        <rect x="5" y={9 - h2} width="2" height={h2} fill="#1E78A3" />
        <rect x="8" y={9 - h3} width="2" height={h3} fill="#FAE261" />
        <rect x="11" y="4" width="2" height="5" fill="#0F8E62" />
        {/* Base */}
        <rect x="5" y="11" width="6" height="1" fill="#211C1D" />
        <rect x="3" y="12" width="10" height="1" fill="#211C1D" />
      </svg>
    );
  }

  if (state === "thinking") {
    const showTop = tick % 3 >= 1;
    const showBubble = tick % 3 === 2 || tick % 4 === 0;
    return (
      <svg
        width={Math.round(scale * 0.36)}
        height={Math.round(scale * 0.36)}
        viewBox="0 0 12 12"
        shapeRendering="crispEdges"
        className="pixelated pointer-events-none shrink-0"
        aria-hidden="true"
      >
        <rect x="1" y="9" width="2" height="2" fill="#211C1D" />
        <rect x="2" y="9" width="1" height="1" fill="#DCD1FA" />
        {showTop && (
          <>
            <rect x="3" y="6" width="3" height="3" fill="#211C1D" />
            <rect x="4" y="7" width="1" height="1" fill="#DCD1FA" />
          </>
        )}
        {showBubble && (
          <>
            <rect x="5" y="0" width="7" height="5" fill="#211C1D" />
            <rect x="6" y="1" width="5" height="3" fill="#FAE261" />
            <rect x="7" y="2" width="1" height="1" fill="#211C1D" />
            <rect x="9" y="2" width="1" height="1" fill="#211C1D" />
          </>
        )}
      </svg>
    );
  }

  if (state === "alert") {
    const hot = tick % 2 === 0;
    return (
      <svg
        width={Math.round(scale * 0.34)}
        height={Math.round(scale * 0.38)}
        viewBox="0 0 11 13"
        shapeRendering="crispEdges"
        className="pixelated pointer-events-none shrink-0"
        aria-hidden="true"
      >
        <rect x="1" y="1" width="9" height="9" fill="#211C1D" />
        <rect x="2" y="2" width="7" height="7" fill={hot ? "#F2A8B8" : "#FAE261"} />
        <rect x="5" y="3" width="1" height="3" fill="#211C1D" />
        <rect x="5" y="7" width="1" height="1" fill="#211C1D" />
        <rect x="4" y="10" width="3" height="1" fill="#211C1D" />
        <rect x="5" y="11" width="1" height="1" fill="#211C1D" />
      </svg>
    );
  }

  if (state === "success") {
    const alt = tick % 2 === 0;
    return (
      <svg
        width={Math.round(scale * 0.4)}
        height={Math.round(scale * 0.4)}
        viewBox="0 0 12 12"
        shapeRendering="crispEdges"
        className="pixelated pointer-events-none shrink-0"
        aria-hidden="true"
      >
        <rect x="2" y={alt ? 1 : 2} width="3" height="1" fill="#FAE261" />
        <rect x="3" y={alt ? 0 : 1} width="1" height="3" fill="#FAE261" />
        <rect x="8" y={alt ? 3 : 2} width="3" height="1" fill="#0F8E62" />
        <rect x="9" y={alt ? 2 : 1} width="1" height="3" fill="#0F8E62" />
        <rect x="5" y={alt ? 7 : 6} width="2" height="2" fill="#F2A8B8" />
        <rect x="1" y="7" width="1" height="1" fill="#211C1D" />
      </svg>
    );
  }

  return null;
}

export function PixelCompanion({
  catId = "sentinel",
  state,
  systemState,
  size = 76,
  interactive = true,
  showProp = true,
  showCaption = false,
  flipX = false,
  className = "",
  onStateReact,
}: PixelCompanionProps) {
  const cat = ASTRONAUT_CATS[catId] || ASTRONAUT_CATS.sentinel;
  const reduced = useReducedMotion();
  const baseState = state ?? mapRawStateToCompanion(systemState);

  const [tick, setTick] = useState(0);
  const [blinking, setBlinking] = useState(false);
  const [petting, setPetting] = useState(false);

  const activeState: CompanionState = petting ? "success" : baseState;

  // Frame timer for multi-frame pixel animations (walking stride, terminal typing, monitor scan, blink)
  useEffect(() => {
    if (reduced) return;
    const intervalMs =
      activeState === "walking"
        ? 220
        : activeState === "working"
        ? 260
        : activeState === "alert"
        ? 300
        : activeState === "success"
        ? 280
        : activeState === "monitoring"
        ? 420
        : activeState === "thinking"
        ? 520
        : 650;

    const timer = window.setInterval(() => {
      setTick((t) => (t + 1) % 120);
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [activeState, reduced]);

  // Natural idle / monitoring blink cycle
  useEffect(() => {
    if (reduced || (activeState !== "idle" && activeState !== "monitoring")) {
      setBlinking(false);
      return;
    }
    const timer = window.setInterval(() => {
      setBlinking(true);
      window.setTimeout(() => setBlinking(false), 160);
    }, 3600);
    return () => window.clearInterval(timer);
  }, [activeState, reduced]);

  // Resolve exact spritesheet frame index for crisp pixel-frame animation
  let frameIndex = POSE_INDEX.idle;
  switch (activeState) {
    case "idle":
      frameIndex = blinking ? POSE_INDEX.blink : POSE_INDEX.idle;
      break;
    case "walking": {
      const cycle = [POSE_INDEX.walking, POSE_INDEX.idle, POSE_INDEX.running, POSE_INDEX.idle];
      frameIndex = cycle[tick % cycle.length];
      break;
    }
    case "working":
      frameIndex = tick % 4 === 3 ? POSE_INDEX.blink : POSE_INDEX.working;
      break;
    case "thinking":
      frameIndex = tick % 3 === 2 ? POSE_INDEX.investigating : POSE_INDEX.thinking;
      break;
    case "monitoring":
      frameIndex = blinking ? POSE_INDEX.blink : tick % 5 === 4 ? POSE_INDEX.investigating : POSE_INDEX.idle;
      break;
    case "alert":
      frameIndex = POSE_INDEX.alert;
      break;
    case "success":
      frameIndex = tick % 2 === 0 ? POSE_INDEX.celebrating : POSE_INDEX.happy;
      break;
  }

  const bgPosX = (frameIndex / (FRAME_COUNT - 1)) * 100;

  // Discrete pixel-friendly transform motion (avoids repeatDelay / whileTap compositor conflicts)
  const motionAnimate = reduced
    ? undefined
    : activeState === "alert"
    ? { x: [0, -2, 2, -1, 0, 0, 0], y: [0, -2, 0, 0, 0, 0, 0] }
    : activeState === "success"
    ? { y: [0, -6, 0, -3, 0, 0] }
    : activeState === "walking"
    ? { y: [0, -2, 0] }
    : activeState === "working"
    ? { y: [0, -1, 0] }
    : { y: [0, -2, 0] };

  const motionTransition = reduced
    ? undefined
    : activeState === "alert"
    ? { duration: 1.4, repeat: Infinity, ease: "easeInOut" as const }
    : activeState === "success"
    ? { duration: 1.35, repeat: Infinity, ease: SENTINEL_EASE }
    : activeState === "walking"
    ? { duration: 0.44, repeat: Infinity, ease: "linear" as const }
    : { duration: 2.8, repeat: Infinity, ease: "easeInOut" as const };

  const handleClick = () => {
    if (!interactive) return;
    setPetting(true);
    onStateReact?.("success");
    window.setTimeout(() => setPetting(false), 1100);
  };

  const stateMeta = COMPANION_STATES.find((s) => s.id === activeState) || COMPANION_STATES[0];

  return (
    <div className={`relative inline-flex flex-col items-center select-none ${className}`}>
      <div className="relative inline-flex items-end gap-1.5">
        <motion.button
          type="button"
          onClick={handleClick}
          animate={motionAnimate}
          transition={motionTransition}
          className={`relative rounded-[8px] transition-transform duration-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#211C1D] focus-visible:ring-offset-2 ${
            interactive ? "cursor-pointer active:scale-95" : "cursor-default pointer-events-none"
          }`}
          aria-label={`${cat.name} (${cat.title}) — ${activeState} state`}
          title={interactive ? `${cat.name} · Click to say hi!` : `${cat.name}: ${cat.role}`}
        >
          {/* Ground pixel shadow */}
          <span
            className="pointer-events-none absolute -bottom-0.5 left-1/2 h-[4px] -translate-x-1/2 rounded-full bg-[#211C1D]/15"
            style={{ width: `${Math.round(size * 0.62)}px` }}
            aria-hidden="true"
          />

          <div
            className="pixelated relative shrink-0"
            style={{
              width: `${size}px`,
              height: `${size}px`,
              backgroundImage: `url(${cat.sheet})`,
              backgroundSize: `${FRAME_COUNT * 100}% 100%`,
              backgroundPosition: `${bgPosX}% 0%`,
              backgroundRepeat: "no-repeat",
              transform: flipX ? "scaleX(-1)" : undefined,
            }}
          />

          {/* Tiny crisp heart burst on click */}
          <AnimatePresence>
            {petting && (
              <motion.span
                initial={{ opacity: 1, y: 0, scale: 0.7 }}
                animate={{ opacity: 0, y: -22, scale: 1.05 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.9, ease: SENTINEL_EASE }}
                className="pointer-events-none absolute -top-2 right-0"
                aria-hidden="true"
              >
                <svg width="14" height="12" viewBox="0 0 7 6" shapeRendering="crispEdges">
                  <rect x="1" y="0" width="2" height="1" fill="#CA4468" />
                  <rect x="4" y="0" width="2" height="1" fill="#CA4468" />
                  <rect x="0" y="1" width="7" height="2" fill="#F2A8B8" />
                  <rect x="1" y="3" width="5" height="1" fill="#F2A8B8" />
                  <rect x="2" y="4" width="3" height="1" fill="#CA4468" />
                  <rect x="3" y="5" width="1" height="1" fill="#211C1D" />
                </svg>
              </motion.span>
            )}
          </AnimatePresence>
        </motion.button>

        {/* Crisp pixel prop anchored to state */}
        {showProp && (activeState === "working" || activeState === "monitoring") && (
          <div className="mb-1">
            <PixelProp state={activeState} tick={tick} scale={size} />
          </div>
        )}

        {/* Overhead pixel prop for thinking / alert / success */}
        {showProp && (activeState === "thinking" || activeState === "alert" || activeState === "success") && (
          <div className="pointer-events-none absolute -right-4 -top-2">
            <PixelProp state={activeState} tick={tick} scale={size} />
          </div>
        )}
      </div>

      {showCaption && (
        <div
          className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-[#DEDCD6] px-2.5 py-0.5 font-mono text-[10px] font-medium uppercase tracking-wider text-[#211C1D]"
          style={{ backgroundColor: stateMeta.bg }}
        >
          <span className="h-1.5 w-1.5 rounded-[1px]" style={{ backgroundColor: stateMeta.dot }} />
          <span>{cat.name}</span>
          <span className="text-[#746D70]">· {stateMeta.label}</span>
        </div>
      )}
    </div>
  );
}

/**
 * Discreet floating pixel companion pinned near the bottom-right corner.
 * Expands into a compact status card with quick state testing or project link.
 */
export function FloatingCompanion({
  catId = "sentinel",
  systemState = "monitoring",
  label,
  href,
}: {
  catId?: CatId;
  systemState?: string;
  label?: string;
  href?: string;
}) {
  const [open, setOpen] = useState(false);
  const [dismissed, setDismissed] = useState(false);
  const [previewState, setPreviewState] = useState<CompanionState | null>(null);
  const resolved = previewState ?? mapRawStateToCompanion(systemState);
  const cat = ASTRONAUT_CATS[catId] || ASTRONAUT_CATS.sentinel;

  if (dismissed) return null;

  return (
    <div className="fixed bottom-4 right-4 z-40 flex flex-col items-end gap-2">
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: 10, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 8, scale: 0.96 }}
            transition={{ duration: 0.22, ease: SENTINEL_EASE }}
            className="w-64 rounded-[12px] border border-[#211C1D] bg-white p-3.5 shadow-tactile"
          >
            <div className="mb-2 flex items-start justify-between gap-2">
              <div>
                <div className="font-mono text-[10px] uppercase tracking-wider text-[#746D70]">
                  Companion · {cat.title}
                </div>
                <div className="font-display text-sm font-semibold text-[#211C1D]">
                  {cat.name}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setDismissed(true)}
                className="rounded p-1 text-[#746D70] transition hover:bg-[#F0F2ED] hover:text-[#211C1D]"
                aria-label="Hide floating companion"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
            <p className="mb-2.5 text-xs leading-relaxed text-[#564F51]">
              {label || cat.role}
            </p>
            <div className="mb-2.5 flex flex-wrap gap-1">
              {(["monitoring", "working", "thinking", "alert", "success"] as CompanionState[]).map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => setPreviewState(s === previewState ? null : s)}
                  className={`rounded-[4px] border px-1.5 py-0.5 font-mono text-[10px] transition ${
                    resolved === s
                      ? "border-[#211C1D] bg-[#FAE261] text-[#211C1D]"
                      : "border-[#DEDCD6] bg-[#F8FAF7] text-[#564F51] hover:border-[#211C1D]"
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
            {href && (
              <Link
                href={href}
                onClick={() => setOpen(false)}
                className="inline-flex font-mono text-[11px] font-medium text-[#211C1D] underline decoration-[#FAE261] decoration-2 underline-offset-4 hover:decoration-[#211C1D]"
              >
                Open {cat.route} →
              </Link>
            )}
          </motion.div>
        )}
      </AnimatePresence>

      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.55, duration: 0.36, ease: SENTINEL_EASE }}
        className="group flex items-center gap-1.5 rounded-full border border-[#211C1D]/20 bg-white/95 p-1 shadow-float backdrop-blur-md transition hover:border-[#211C1D]"
      >
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="hidden items-center gap-1.5 rounded-full pl-2.5 pr-1 font-mono text-[10px] text-[#211C1D] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#211C1D] sm:group-hover:inline-flex"
          aria-expanded={open}
          aria-label={`Toggle ${cat.name} companion status`}
        >
          <span className="h-1.5 w-1.5 rounded-[1px] bg-[#0F8E62]" />
          <span>
            {cat.name.toLowerCase()} · {resolved}
          </span>
        </button>
        <div className="relative">
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            className="flex h-10 w-10 items-center justify-center rounded-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#211C1D]"
            aria-expanded={open}
            aria-label={`Toggle ${cat.name} companion status`}
            title={`${cat.name} (${resolved}) — click to inspect`}
          >
            <div
              className="pixelated h-9 w-9 bg-contain bg-center bg-no-repeat"
              style={{ backgroundImage: `url(${cat.portrait})` }}
              aria-hidden="true"
            />
          </button>
          <span
            className="pointer-events-none absolute right-0 top-0 h-2.5 w-2.5 rounded-full border border-white bg-[#0F8E62]"
            aria-hidden="true"
          />
        </div>
      </motion.div>
    </div>
  );
}
