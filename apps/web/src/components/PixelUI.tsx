"use client";

import React from "react";
import { motion } from "motion/react";

type AccentTone = "cyan" | "mint" | "sunset" | "gold" | "coral" | "blue" | "magenta" | "purple";

const ACCENT_HEX: Record<AccentTone, string> = {
  cyan: "#69D7D2",
  mint: "#85E3C3",
  sunset: "#FF9C61",
  gold: "#FFC66B",
  coral: "#ff9bb5",
  blue: "#85a8ff",
  magenta: "#f3a8d1",
  purple: "#b28fff",
};

interface PixelPanelProps {
  children: React.ReactNode;
  className?: string;
  accent?: AccentTone;
  hover?: boolean;
  delay?: number;
  title?: string;
  rightHeader?: React.ReactNode;
}

export function PixelPanel({
  children,
  className = "",
  accent,
  hover = false,
  delay = 0,
  title,
  rightHeader,
}: PixelPanelProps) {
  const accentHex = accent ? ACCENT_HEX[accent] : undefined;

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22, delay, ease: "easeOut" }}
      className={`pixel-panel ${hover ? "pixel-panel-hover" : ""} overflow-hidden ${className}`}
    >
      {accentHex && (
        <div
          className="h-[3px] w-full"
          style={{ backgroundColor: accentHex }}
        />
      )}
      {title && (
        <div className="pixel-terminal-bar flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="inline-flex shrink-0 gap-1.5" aria-hidden="true">
              <span className="h-2.5 w-2.5 rounded-[2px] bg-[#E77B99]" />
              <span className="h-2.5 w-2.5 rounded-[2px] bg-[#FFC66B]" />
              <span className="h-2.5 w-2.5 rounded-[2px] bg-[#69D7D2]" />
            </span>
            <h2 className="truncate text-[16px] font-semibold leading-snug text-[#f8f6ff]">
              {title}
            </h2>
          </div>
          {rightHeader && <div className="shrink-0">{rightHeader}</div>}
        </div>
      )}
      {children}
    </motion.div>
  );
}

interface PixelStatCardProps {
  label: string;
  value: string | number;
  sublabel?: string;
  accent?: AccentTone;
  icon?: React.ReactNode;
  delay?: number;
  pulse?: boolean;
}

export function PixelStatCard({
  label,
  value,
  sublabel,
  accent = "cyan",
  icon,
  delay = 0,
  pulse = false,
}: PixelStatCardProps) {
  const hex = ACCENT_HEX[accent];

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22, delay, ease: "easeOut" }}
      className="pixel-panel pixel-panel-hover relative overflow-hidden p-5"
    >
      <div
        className="absolute inset-x-0 top-0 h-[3px]"
        style={{ backgroundColor: hex }}
      />
      <div className="mb-3 flex items-center justify-between gap-2">
        <span className="text-[14px] font-medium text-[#dcd4ee]">
          {label}
        </span>
        <div className="flex shrink-0 items-center gap-2">
          {pulse && (
            <span
              className="h-2.5 w-2.5 rounded-full animate-pixel-pulse"
              style={{ backgroundColor: hex }}
            />
          )}
          {icon && (
            <span style={{ color: hex }} className="flex items-center">
              {icon}
            </span>
          )}
        </div>
      </div>
      <div className="font-mono text-[30px] font-semibold leading-none tracking-tight text-white tabular-nums">
        {value}
      </div>
      {sublabel && (
        <div className="mt-2.5 truncate text-[14px] text-[#b8acd4]">
          {sublabel}
        </div>
      )}
    </motion.div>
  );
}

type BadgeVariant =
  | "healthy"
  | "warning"
  | "critical"
  | "working"
  | "idle"
  | "cyan"
  | "mint"
  | "gold"
  | "sunset"
  | "magenta"
  | "blue"
  | "coral";

const BADGE_CLASSES: Record<BadgeVariant, string> = {
  healthy: "bg-[#85E3C3]/15 text-[#9ef0d4] border-[#85E3C3]/70",
  mint: "bg-[#85E3C3]/15 text-[#9ef0d4] border-[#85E3C3]/70",
  warning: "bg-[#FFC66B]/15 text-[#ffd48a] border-[#FFC66B]/70",
  gold: "bg-[#FFC66B]/15 text-[#ffd48a] border-[#FFC66B]/70",
  sunset: "bg-[#FF9C61]/15 text-[#ffb485] border-[#FF9C61]/70",
  critical: "bg-[#E77B99]/20 text-[#ffb0c6] border-[#E77B99]/80",
  coral: "bg-[#E77B99]/20 text-[#ffb0c6] border-[#E77B99]/80",
  magenta: "bg-[#A94B80]/25 text-[#f7b8da] border-[#c4689c]",
  working: "bg-[#85a8ff]/20 text-[#aec4ff] border-[#85a8ff]/80",
  blue: "bg-[#85a8ff]/20 text-[#aec4ff] border-[#85a8ff]/80",
  cyan: "bg-[#69D7D2]/15 text-[#8ce6e2] border-[#69D7D2]/70",
  idle: "bg-[#3d305c]/70 text-[#dcd4ee] border-[#6b5794]",
};

export function PixelBadge({
  children,
  variant = "cyan",
  pulse = false,
  className = "",
}: {
  children: React.ReactNode;
  variant?: BadgeVariant;
  pulse?: boolean;
  className?: string;
}) {
  return (
    <span className={`badge ${BADGE_CLASSES[variant] || BADGE_CLASSES.cyan} ${className}`}>
      {pulse && <span className="h-2 w-2 rounded-full bg-current animate-pixel-pulse" />}
      {children}
    </span>
  );
}

export function healthToBadge(status?: string): BadgeVariant {
  switch ((status || "").toLowerCase()) {
    case "healthy":
    case "ok":
    case "succeeded":
    case "improved":
    case "resolved":
    case "executed":
      return "healthy";
    case "warning":
    case "awaiting_approval":
    case "pending":
      return "warning";
    case "critical":
    case "error":
    case "failed":
    case "denied":
    case "rejected":
      return "critical";
    case "investigating":
    case "working":
    case "running":
      return "working";
    default:
      return "idle";
  }
}

export function PixelProgressBar({
  value,
  max = 100,
  segments = 10,
  accent = "cyan",
  className = "",
}: {
  value: number;
  max?: number;
  segments?: number;
  accent?: AccentTone;
  className?: string;
}) {
  const ratio = Math.max(0, Math.min(1, max > 0 ? value / max : 0));
  const activeCount = Math.round(ratio * segments);
  const hex = ACCENT_HEX[accent];

  return (
    <div className={`inline-flex items-center gap-[3px] ${className}`} aria-label={`${Math.round(ratio * 100)}%`}>
      {Array.from({ length: segments }).map((_, i) => (
        <span
          key={i}
          className="h-3 w-2 rounded-[1px] transition-colors"
          style={{
            backgroundColor: i < activeCount ? hex : "#342852",
          }}
        />
      ))}
    </div>
  );
}

export function PixelPageHeader({
  eyebrow,
  title,
  subtitle,
  actions,
}: {
  eyebrow: string;
  title: string;
  subtitle: string;
  actions?: React.ReactNode;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: -4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="mb-8 flex flex-wrap items-end justify-between gap-4 border-b border-[#3d2f5c] pb-5"
    >
      <div className="min-w-0">
        <div className="mb-2 flex items-center gap-2 font-pixLabel text-[11px] uppercase tracking-[0.12em] text-[#FFC66B]">
          <span className="inline-block h-2 w-2 rounded-[1px] bg-[#FF9C61]" />
          {eyebrow}
        </div>
        <h1 className="text-[28px] font-bold leading-tight tracking-tight text-white sm:text-[32px]">
          {title}
        </h1>
        <p className="mt-2 max-w-2xl text-[15px] leading-relaxed text-[#dcd4ee]">{subtitle}</p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-3">{actions}</div>}
    </motion.div>
  );
}

export function PixelLoader({ label = "Loading Sentinel..." }: { label?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-4 py-16 text-center">
      <div className="flex items-center gap-2" aria-hidden="true">
        {["#69D7D2", "#85E3C3", "#FFC66B", "#FF9C61", "#E77B99"].map((color, i) => (
          <motion.span
            key={color}
            className="h-3.5 w-3.5 rounded-[2px]"
            style={{ backgroundColor: color }}
            animate={{ y: [0, -7, 0] }}
            transition={{ duration: 0.75, delay: i * 0.1, repeat: Infinity, ease: "easeInOut" }}
          />
        ))}
      </div>
      <div className="text-[14px] font-medium text-[#dcd4ee]">{label}</div>
    </div>
  );
}

export function PixelEmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
  icon?: React.ReactNode;
}) {
  return (
    <div className="pixel-panel flex flex-col items-center justify-center px-8 py-14 text-center">
      {icon && <div className="mb-4">{icon}</div>}
      <h3 className="text-[18px] font-semibold text-[#f8f6ff]">{title}</h3>
      <p className="mt-2 max-w-md text-[15px] leading-relaxed text-[#dcd4ee]">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function PixelChartTooltip({ active, payload, label, formatter }: any) {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="rounded-[6px] border border-[#69D7D2] bg-[#161128] px-3.5 py-2.5 text-[13px] shadow-popover">
      {label !== undefined && (
        <div className="mb-1.5 border-b border-[#3d2f5c] pb-1 font-medium text-[#FFC66B]">
          {String(label).length > 16 && String(label).includes("T")
            ? String(label).slice(11, 16)
            : String(label)}
        </div>
      )}
      <div className="space-y-1">
        {payload.map((entry: any, i: number) => (
          <div key={i} className="flex items-center justify-between gap-5">
            <span className="flex items-center gap-2 text-[#dcd4ee]">
              <span
                className="inline-block h-2.5 w-2.5 rounded-[2px]"
                style={{ backgroundColor: entry.color || "#69D7D2" }}
              />
              {entry.name}
            </span>
            <span className="font-mono font-semibold text-white tabular-nums">
              {formatter ? formatter(entry.value, entry.name) : Number(entry.value ?? 0).toLocaleString()}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
