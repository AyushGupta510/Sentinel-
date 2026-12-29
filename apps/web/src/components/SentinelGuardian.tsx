"use client";

import React from "react";
import { motion } from "motion/react";

export type GuardianState =
  | "healthy"
  | "warning"
  | "critical"
  | "working"
  | "success"
  | "idle"
  | "offline";

interface SentinelGuardianProps {
  state?: string;
  variant?: "avatar" | "desk";
  size?: "sm" | "md" | "lg" | "xl";
  className?: string;
  showLabel?: boolean;
}

const STATE_META: Record<
  GuardianState,
  { eye: string; accent: string; screen: string; label: string; badge: string }
> = {
  healthy: {
    eye: "#69D7D2",
    accent: "#85E3C3",
    screen: "#69D7D2",
    label: "WATCHING",
    badge: "NORMAL OPS",
  },
  working: {
    eye: "#779CFF",
    accent: "#69D7D2",
    screen: "#779CFF",
    label: "SCANNING",
    badge: "ACTIVE RUN",
  },
  warning: {
    eye: "#FFC66B",
    accent: "#FF9C61",
    screen: "#FFC66B",
    label: "ALERT!",
    badge: "ATTENTION",
  },
  critical: {
    eye: "#E77B99",
    accent: "#FF5E7E",
    screen: "#FF5E7E",
    label: "CRITICAL",
    badge: "ACTION REQ",
  },
  success: {
    eye: "#85E3C3",
    accent: "#FFC66B",
    screen: "#85E3C3",
    label: "VERIFIED",
    badge: "RESOLVED",
  },
  idle: {
    eye: "#8e80ab",
    accent: "#69D7D2",
    screen: "#493669",
    label: "STANDBY",
    badge: "AWAITING",
  },
  offline: {
    eye: "#453363",
    accent: "#453363",
    screen: "#282047",
    label: "OFFLINE",
    badge: "PAUSED",
  },
};

function normalizeState(raw?: string): GuardianState {
  if (!raw) return "healthy";
  const key = raw.toLowerCase();
  if (key in STATE_META) return key as GuardianState;
  if (key === "investigating" || key === "awaiting_approval") return "working";
  if (key === "degraded") return "warning";
  return "healthy";
}

const AVATAR_SIZES = {
  sm: "w-9 h-9",
  md: "w-12 h-12",
  lg: "w-16 h-16",
  xl: "w-24 h-24",
};

const DESK_SIZES = {
  sm: "w-32 h-24",
  md: "w-44 h-32",
  lg: "w-60 h-44",
  xl: "w-72 h-52",
};

export function SentinelGuardian({
  state,
  variant = "avatar",
  size = "md",
  className = "",
  showLabel = false,
}: SentinelGuardianProps) {
  const s = normalizeState(state);
  const m = STATE_META[s];

  const isCritical = s === "critical";
  const isWarning = s === "warning";
  const isWorking = s === "working";
  const isSuccess = s === "success";

  if (variant === "avatar") {
    return (
      <motion.div
        className={`relative inline-flex flex-col items-center ${className}`}
        animate={
          isCritical
            ? { x: [0, -1.5, 1.5, -1, 0] }
            : isSuccess
            ? { y: [0, -4, 0] }
            : { y: [0, -2, 0] }
        }
        transition={
          isCritical
            ? { duration: 0.55, repeat: Infinity, repeatDelay: 0.8 }
            : isSuccess
            ? { duration: 1.6, repeat: Infinity, ease: "easeInOut" }
            : { duration: 3.4, repeat: Infinity, ease: "easeInOut" }
        }
      >
        <svg
          viewBox="0 0 20 20"
          className={`${AVATAR_SIZES[size]} pixelated`}
          shapeRendering="crispEdges"
          role="img"
          aria-label={`Sentinel Guardian robot (${s})`}
        >
          {/* Glow halo */}
          <rect x="3" y="4" width="14" height="12" fill={m.eye} opacity="0.12" />
          {/* Antenna */}
          <rect x="9" y="1" width="2" height="2" fill={m.accent} className={isCritical || isWarning ? "animate-pixel-pulse" : ""} />
          <rect x="9" y="3" width="2" height="2" fill="#8e80ab" />
          {/* Side ears */}
          <rect x="2" y="8" width="1" height="4" fill="#A94B80" />
          <rect x="17" y="8" width="1" height="4" fill="#A94B80" />
          {/* Head chassis */}
          <rect x="4" y="5" width="12" height="1" fill="#c9bedf" />
          <rect x="3" y="6" width="14" height="8" fill="#2c214a" />
          <rect x="3" y="6" width="1" height="8" fill="#6d5699" />
          <rect x="16" y="6" width="1" height="8" fill="#171329" />
          <rect x="4" y="14" width="12" height="1" fill="#171329" />
          {/* Visor screen */}
          <rect x="5" y="7" width="10" height="5" fill="#130e24" />
          {/* Eyes by state */}
          {s === "success" ? (
            <g fill={m.eye}>
              <rect x="6" y="9" width="1" height="1" />
              <rect x="7" y="8" width="1" height="1" />
              <rect x="8" y="9" width="1" height="1" />
              <rect x="11" y="9" width="1" height="1" />
              <rect x="12" y="8" width="1" height="1" />
              <rect x="13" y="9" width="1" height="1" />
            </g>
          ) : s === "warning" ? (
            <g fill={m.eye}>
              <rect x="6" y="8" width="3" height="2" />
              <rect x="11" y="8" width="3" height="2" />
              <rect x="9" y="10" width="2" height="1" fill="#FF9C61" />
            </g>
          ) : s === "critical" ? (
            <g fill={m.eye} className="animate-pixel-pulse">
              <rect x="6" y="8" width="3" height="3" />
              <rect x="11" y="8" width="3" height="3" />
              <rect x="7" y="9" width="1" height="1" fill="#130e24" />
              <rect x="12" y="9" width="1" height="1" fill="#130e24" />
            </g>
          ) : s === "idle" ? (
            <g fill={m.eye}>
              <rect x="6" y="10" width="3" height="1" />
              <rect x="11" y="10" width="3" height="1" />
            </g>
          ) : (
            <g fill={m.eye} className={s === "healthy" ? "animate-pixel-blink" : ""}>
              <rect x="6" y="8" width="3" height="3" />
              <rect x="11" y="8" width="3" height="3" />
              <rect x="6" y="8" width="1" height="1" fill="#ffffff" opacity="0.65" />
              <rect x="11" y="8" width="1" height="1" fill="#ffffff" opacity="0.65" />
            </g>
          )}
          {/* Working scanner sweep */}
          {isWorking && (
            <rect x="5" y="11" width="10" height="1" fill="#69D7D2" opacity="0.7" className="animate-pixel-pulse" />
          )}
          {/* Neck & scarf sunset stripe */}
          <rect x="6" y="15" width="8" height="2" fill="#39234D" />
          <rect x="5" y="17" width="10" height="2" fill="#FF9C61" />
          <rect x="5" y="18" width="10" height="1" fill="#E77B99" />
          {/* Floating alert beacon */}
          {(isWarning || isCritical) && (
            <g className="animate-pixel-pulse">
              <rect x="15" y="1" width="4" height="5" fill={m.accent} />
              <rect x="16" y="2" width="2" height="2" fill="#171329" />
              <rect x="16" y="5" width="2" height="1" fill="#171329" />
            </g>
          )}
        </svg>
        {showLabel && (
          <span
            className="mt-1.5 font-pixLabel text-[11px] uppercase tracking-wider"
            style={{ color: m.eye }}
          >
            {m.label}
          </span>
        )}
      </motion.div>
    );
  }

  // Full "desk" variant: pixel robot sitting at a glowing retro monitoring terminal on a sunset ledge
  return (
    <div className={`relative inline-flex flex-col items-center select-none ${className}`}>
      <svg
        viewBox="0 0 88 64"
        className={`${DESK_SIZES[size]} pixelated overflow-visible`}
        shapeRendering="crispEdges"
        role="img"
        aria-label={`Sentinel Guardian working at monitoring terminal (${s})`}
      >
        {/* Ambient glow behind terminal & robot */}
        <rect x="14" y="14" width="60" height="36" fill={m.screen} opacity="0.09" />
        <rect x="30" y="10" width="26" height="24" fill={m.eye} opacity="0.1" />

        {/* Wooden cliffside terrace / desk deck */}
        <rect x="4" y="52" width="80" height="4" fill="#39234D" />
        <rect x="4" y="52" width="80" height="1" fill="#A94B80" />
        <rect x="2" y="56" width="84" height="6" fill="#211B38" />
        <rect x="6" y="58" width="76" height="4" fill="#171329" />

        {/* Small sunset-lit potted pixel plant */}
        <rect x="10" y="47" width="6" height="5" fill="#A94B80" />
        <rect x="9" y="46" width="8" height="2" fill="#E77B99" />
        <rect x="11" y="42" width="2" height="4" fill="#85E3C3" />
        <rect x="13" y="40" width="2" height="6" fill="#69D7D2" />
        <rect x="9" y="43" width="2" height="2" fill="#85E3C3" />

        {/* Retro Monitoring Computer CRT on the left-center */}
        <rect x="20" y="25" width="26" height="21" fill="#39234D" />
        <rect x="19" y="24" width="28" height="2" fill="#8e80ab" />
        <rect x="20" y="44" width="26" height="2" fill="#171329" />
        <rect x="27" y="46" width="12" height="3" fill="#211B38" />
        <rect x="23" y="49" width="20" height="3" fill="#493669" />
        {/* Screen glass */}
        <rect x="22" y="27" width="22" height="15" fill="#130e24" />
        {/* Glowing animated telemetry bars on screen */}
        <rect x="24" y="29" width="8" height="2" fill={m.screen} opacity="0.9" />
        <rect x="34" y="29" width="8" height="2" fill="#FFC66B" opacity="0.7" />
        <rect x="24" y="37" width="3" height="3" fill={m.screen} className="animate-pixel-pulse" />
        <rect x="28" y="35" width="3" height="5" fill="#85E3C3" />
        <rect x="32" y="33" width="3" height="7" fill={m.accent} />
        <rect x="36" y="36" width="3" height="4" fill={m.screen} />
        <rect x="40" y="32" width="2" height="8" fill="#779CFF" className="animate-pixel-pulse" />
        {/* Keyboard glow */}
        <rect x="44" y="49" width="14" height="3" fill="#2c214a" />
        <rect x="46" y="50" width="2" height="1" fill="#69D7D2" />
        <rect x="49" y="50" width="2" height="1" fill="#FFC66B" />
        <rect x="52" y="50" width="4" height="1" fill="#85E3C3" />

        {/* Desk chair */}
        <rect x="66" y="38" width="4" height="14" fill="#39234D" />
        <rect x="56" y="46" width="14" height="3" fill="#493669" />
        <rect x="62" y="49" width="3" height="3" fill="#211B38" />

        {/* Floating pixel guardian body */}
        <g>
          {/* Floating data sparks while working / healthy */}
          {(isWorking || isSuccess) && (
            <motion.g
              animate={{ y: [0, -6, 0], opacity: [0.2, 1, 0.2] }}
              transition={{ duration: 1.8, repeat: Infinity }}
            >
              <rect x="31" y="18" width="2" height="2" fill={m.accent} />
              <rect x="41" y="15" width="2" height="2" fill="#FFC66B" />
              <rect x="25" y="19" width="2" height="2" fill="#69D7D2" />
            </motion.g>
          )}

          {/* Animated upper robot torso & head */}
          <motion.g
            animate={
              isCritical
                ? { x: [0, -1, 1, 0], y: [0, -1, 0] }
                : isWorking
                ? { y: [0, -1, 0, -1, 0] }
                : { y: [0, -2, 0] }
            }
            transition={{
              duration: isCritical ? 0.45 : isWorking ? 1.1 : 3.2,
              repeat: Infinity,
              ease: "easeInOut",
            }}
          >
            {/* Antenna */}
            <rect x="58" y="8" width="3" height="3" fill={m.accent} className={isCritical || isWarning ? "animate-pixel-pulse" : ""} />
            <rect x="59" y="11" width="1" height="4" fill="#c9bedf" />

            {/* Robot Head */}
            <rect x="51" y="15" width="17" height="1" fill="#e7dff7" />
            <rect x="50" y="16" width="19" height="13" fill="#322554" />
            <rect x="50" y="16" width="1" height="13" fill="#7761a8" />
            <rect x="68" y="16" width="1" height="13" fill="#171329" />
            <rect x="51" y="29" width="17" height="1" fill="#171329" />
            {/* Side ear cap */}
            <rect x="69" y="20" width="2" height="5" fill="#A94B80" />
            {/* Visor face facing terminal */}
            <rect x="52" y="19" width="13" height="7" fill="#120d21" />
            {/* Glowing cyan eyes */}
            {s === "success" ? (
              <g fill={m.eye}>
                <rect x="54" y="22" width="1" height="1" />
                <rect x="55" y="21" width="1" height="1" />
                <rect x="56" y="22" width="1" height="1" />
                <rect x="59" y="22" width="1" height="1" />
                <rect x="60" y="21" width="1" height="1" />
                <rect x="61" y="22" width="1" height="1" />
              </g>
            ) : s === "idle" ? (
              <g fill={m.eye}>
                <rect x="54" y="23" width="3" height="1" />
                <rect x="59" y="23" width="3" height="1" />
              </g>
            ) : (
              <g fill={m.eye} className={s === "healthy" ? "animate-pixel-blink" : isCritical ? "animate-pixel-pulse" : ""}>
                <rect x="54" y="21" width="3" height="3" />
                <rect x="59" y="21" width="3" height="3" />
                <rect x="54" y="21" width="1" height="1" fill="#ffffff" opacity="0.65" />
                <rect x="59" y="21" width="1" height="1" fill="#ffffff" opacity="0.65" />
              </g>
            )}
            {/* Warm sunset rim highlight on head */}
            <rect x="51" y="16" width="5" height="1" fill="#FFC66B" opacity="0.55" />

            {/* Robot scarf (matches sunset palette) */}
            <rect x="52" y="30" width="15" height="3" fill="#FF9C61" />
            <rect x="52" y="32" width="15" height="1" fill="#E77B99" />
            <rect x="66" y="32" width="4" height="3" fill="#E77B99" />
            <rect x="68" y="35" width="3" height="2" fill="#A94B80" />

            {/* Robot torso */}
            <rect x="54" y="33" width="12" height="12" fill="#2c214a" />
            <rect x="56" y="36" width="6" height="4" fill="#171329" />
            <rect x="57" y="37" width="4" height="2" fill={m.eye} className="animate-pixel-pulse" />

            {/* Typing arm reaching toward keyboard */}
            <motion.g
              animate={isWorking ? { y: [0, 1.5, 0, -1, 0] } : { y: [0, 0.5, 0] }}
              transition={{ duration: isWorking ? 0.35 : 2.5, repeat: Infinity }}
            >
              <rect x="46" y="42" width="9" height="3" fill="#8e80ab" />
              <rect x="44" y="45" width="4" height="4" fill="#69D7D2" />
            </motion.g>
          </motion.g>

          {/* Legs */}
          <rect x="56" y="45" width="4" height="5" fill="#211B38" />
          <rect x="53" y="48" width="4" height="4" fill="#39234D" />

          {/* Status bubble above head for warning / critical / success / idle */}
          {(isWarning || isCritical) && (
            <motion.g
              animate={{ y: [0, -3, 0] }}
              transition={{ duration: 0.7, repeat: Infinity }}
            >
              <rect x="70" y="6" width="12" height="10" fill={m.accent} />
              <rect x="71" y="7" width="10" height="8" fill="#171329" />
              <rect x="75" y="8" width="2" height="4" fill={m.accent} />
              <rect x="75" y="13" width="2" height="1" fill={m.accent} />
            </motion.g>
          )}

          {isSuccess && (
            <motion.g
              animate={{ y: [0, -4, 0], opacity: [0.6, 1, 0.6] }}
              transition={{ duration: 1.5, repeat: Infinity }}
            >
              <rect x="71" y="7" width="10" height="8" fill="#85E3C3" />
              <rect x="72" y="8" width="8" height="6" fill="#171329" />
              <rect x="73" y="11" width="2" height="1" fill="#85E3C3" />
              <rect x="75" y="12" width="1" height="1" fill="#85E3C3" />
              <rect x="76" y="10" width="2" height="2" fill="#85E3C3" />
              <rect x="78" y="9" width="1" height="1" fill="#85E3C3" />
            </motion.g>
          )}

          {s === "idle" && (
            <motion.g
              animate={{ y: [0, -4, 0], opacity: [0.3, 0.9, 0.3] }}
              transition={{ duration: 2.8, repeat: Infinity }}
              fill="#c9bedf"
            >
              <rect x="71" y="10" width="4" height="1" />
              <rect x="73" y="11" width="1" height="1" />
              <rect x="72" y="12" width="1" height="1" />
              <rect x="71" y="13" width="4" height="1" />
              <rect x="76" y="6" width="3" height="1" />
              <rect x="77" y="7" width="1" height="1" />
              <rect x="76" y="8" width="3" height="1" />
            </motion.g>
          )}
        </g>

        {/* Steam cup next to terminal */}
        <rect x="18" y="49" width="3" height="3" fill="#FFC66B" />
        <motion.rect
          x="19"
          y="46"
          width="1"
          height="2"
          fill="#f6f1ff"
          animate={{ y: [0, -3], opacity: [0.7, 0] }}
          transition={{ duration: 1.8, repeat: Infinity }}
        />
      </svg>

      {showLabel && (
        <div
          className="mt-2 inline-flex items-center gap-2 rounded-[4px] border border-[#523e75] bg-[#161128] px-3 py-1 font-pixLabel text-[11px] uppercase tracking-wider"
          style={{ color: m.eye }}
        >
          <span
            className="inline-block h-2 w-2 rounded-[1px] animate-pixel-pulse"
            style={{ backgroundColor: m.eye }}
          />
          {m.label} · {m.badge}
        </div>
      )}
    </div>
  );
}
