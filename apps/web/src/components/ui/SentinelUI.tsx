"use client";

import React from "react";
import { motion } from "motion/react";
import Link from "next/link";
import { SENTINEL_TOKENS, type SentinelTone } from "@/lib/design-tokens";
import { SENTINEL_EASE, SENTINEL_VIEWPORT, markerSweepVariant } from "@/lib/motion";

/**
 * Crisp geometric pixel cat emblem representing Sentinel in nav/footer/sidebar.
 */
export function PixelLogoMark({ className = "h-7 w-7" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 16 16"
      className={`${className} pixelated shrink-0`}
      shapeRendering="crispEdges"
      aria-hidden="true"
    >
      {/* Ears */}
      <rect x="2" y="1" width="3" height="2" fill="#211C1D" />
      <rect x="11" y="1" width="3" height="2" fill="#211C1D" />
      <rect x="3" y="2" width="1" height="2" fill="#F2A8B8" />
      <rect x="12" y="2" width="1" height="2" fill="#F2A8B8" />
      {/* Helmet outer */}
      <rect x="1" y="3" width="14" height="10" fill="#211C1D" />
      <rect x="2" y="13" width="12" height="1" fill="#211C1D" />
      {/* Visor */}
      <rect x="3" y="5" width="10" height="6" fill="#F8FAF7" />
      {/* Eyes */}
      <rect x="4" y="7" width="2" height="2" fill="#211C1D" />
      <rect x="10" y="7" width="2" height="2" fill="#211C1D" />
      <rect x="4" y="7" width="1" height="1" fill="#FAE261" />
      <rect x="10" y="7" width="1" height="1" fill="#FAE261" />
      {/* Nose */}
      <rect x="7" y="9" width="2" height="1" fill="#CA4468" />
      {/* Collar highlight */}
      <rect x="3" y="12" width="10" height="1" fill="#FAE261" />
      {/* Antenna dot */}
      <rect x="7" y="0" width="2" height="2" fill="#0F8E62" />
    </svg>
  );
}

/**
 * Tiny crisp pixel sparkle diamond accent inspired by Teak's editorial sparkles.
 */
export function PixelSparkle({
  color = "#FAE261",
  size = 12,
  className = "",
}: {
  color?: string;
  size?: number;
  className?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 7 7"
      shapeRendering="crispEdges"
      className={`pixelated shrink-0 ${className}`}
      aria-hidden="true"
    >
      <rect x="3" y="0" width="1" height="7" fill={color} />
      <rect x="0" y="3" width="7" height="1" fill={color} />
      <rect x="2" y="2" width="3" height="3" fill={color} />
    </svg>
  );
}

/**
 * Small monospace technical eyebrow with optional 7x7 square color marker.
 */
export function MonoLabel({
  children,
  tone,
  className = "",
}: {
  children: React.ReactNode;
  tone?: SentinelTone;
  className?: string;
}) {
  const dotColor = tone ? SENTINEL_TOKENS.highlightMap[tone].dot : undefined;
  return (
    <span
      className={`mono-label inline-flex items-center gap-2 text-[11px] font-medium uppercase tracking-[0.06em] text-[#746D70] ${className}`}
    >
      {dotColor && (
        <span
          className="inline-block h-[7px] w-[7px] shrink-0 rounded-[1px]"
          style={{ backgroundColor: dotColor }}
          aria-hidden="true"
        />
      )}
      {children}
    </span>
  );
}

/**
 * Teak-inspired marker-style headline highlight that sweeps cleanly into place.
 */
export function HighlightMark({
  children,
  tone = "yellow",
  delay = 0.16,
  inView = false,
  className = "",
}: {
  children: React.ReactNode;
  tone?: SentinelTone;
  delay?: number;
  inView?: boolean;
  className?: string;
}) {
  const palette = SENTINEL_TOKENS.highlightMap[tone];
  return (
    <span className={`relative isolate inline-block px-1.5 -mx-0.5 ${className}`}>
      <motion.span
        aria-hidden="true"
        className="absolute inset-x-0 bottom-[0.04em] top-[0.08em] z-0 origin-left rounded-[3px]"
        style={{ backgroundColor: palette.bg }}
        variants={markerSweepVariant}
        initial="hidden"
        custom={delay}
        animate={inView ? undefined : "visible"}
        whileInView={inView ? "visible" : undefined}
        viewport={inView ? SENTINEL_VIEWPORT : undefined}
      />
      <span className="relative z-10 text-[#211C1D]">{children}</span>
    </span>
  );
}

/**
 * Architectural folder-tabbed section frame with 1px hairline borders.
 */
export function FolderSection({
  tab,
  tabTone,
  id,
  children,
  className = "",
  bodyClassName = "",
}: {
  tab: string;
  tabTone?: SentinelTone;
  id?: string;
  children: React.ReactNode;
  className?: string;
  bodyClassName?: string;
}) {
  return (
    <section id={id} className={`relative ${className}`}>
      <div className="inline-flex items-center gap-2 rounded-t-[8px] border border-b-0 border-[#DEDCD6] bg-white px-4 py-2">
        <MonoLabel tone={tabTone}>{tab}</MonoLabel>
      </div>
      <div className={`rounded-b-[12px] rounded-tr-[12px] border border-[#DEDCD6] bg-white ${bodyClassName}`}>
        {children}
      </div>
    </section>
  );
}

type TactileVariant = "yellow" | "dark" | "outline" | "mint";

interface TactileButtonProps {
  children: React.ReactNode;
  variant?: TactileVariant;
  href?: string;
  onClick?: () => void;
  type?: "button" | "submit" | "reset";
  disabled?: boolean;
  className?: string;
  size?: "sm" | "md" | "lg";
}

/**
 * Tactile pill button with offset #211C1D arcade-press lip that collapses on hover/press.
 */
export function TactileButton({
  children,
  variant = "yellow",
  href,
  onClick,
  type = "button",
  disabled = false,
  className = "",
  size = "md",
}: TactileButtonProps) {
  const sizeCls =
    size === "sm"
      ? "px-3.5 py-1.5 text-[11px]"
      : size === "lg"
      ? "px-6 py-3.5 text-[13px]"
      : "px-5 py-2.5 text-[12px]";

  const variantCls: Record<TactileVariant, string> = {
    yellow:
      "border-[#211C1D] bg-[#FAE261] text-[#211C1D] shadow-tactile hover:translate-x-[-2px] hover:translate-y-[2px] hover:shadow-none active:translate-x-[-2px] active:translate-y-[2px]",
    mint:
      "border-[#211C1D] bg-[#B9E7D5] text-[#211C1D] shadow-tactile hover:translate-x-[-2px] hover:translate-y-[2px] hover:shadow-none active:translate-x-[-2px] active:translate-y-[2px]",
    dark:
      "border-[#211C1D] bg-[#211C1D] text-[#F8FAF7] hover:bg-[#3A3234]",
    outline:
      "border-[#DEDCD6] bg-white text-[#211C1D] hover:border-[#211C1D] hover:bg-[#F0F2ED]",
  };

  const cls = `mono-label inline-flex items-center justify-center gap-2 rounded-full border font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#211C1D] focus-visible:ring-offset-2 focus-visible:ring-offset-[#F8FAF7] disabled:pointer-events-none disabled:opacity-50 ${sizeCls} ${variantCls[variant]} ${className}`;

  if (href) {
    return (
      <Link href={href} className={cls}>
        {children}
      </Link>
    );
  }
  return (
    <button type={type} onClick={onClick} disabled={disabled} className={cls}>
      {children}
    </button>
  );
}

const BADGE_STYLES: Record<string, { bg: string; border: string; text: string; dot: string }> = {
  healthy: { bg: "#E3F6EE", border: "#9AD8C0", text: "#0A583D", dot: "#0F8E62" },
  ok: { bg: "#E3F6EE", border: "#9AD8C0", text: "#0A583D", dot: "#0F8E62" },
  resolved: { bg: "#E3F6EE", border: "#9AD8C0", text: "#0A583D", dot: "#0F8E62" },
  succeeded: { bg: "#E3F6EE", border: "#9AD8C0", text: "#0A583D", dot: "#0F8E62" },
  warning: { bg: "#FDF3B6", border: "#E5C63B", text: "#6E5200", dot: "#C79C08" },
  pending: { bg: "#FDF3B6", border: "#E5C63B", text: "#6E5200", dot: "#C79C08" },
  critical: { bg: "#FCE6EB", border: "#EB97AB", text: "#6C1630", dot: "#CA4468" },
  error: { bg: "#FCE6EB", border: "#EB97AB", text: "#6C1630", dot: "#CA4468" },
  failed: { bg: "#FCE6EB", border: "#EB97AB", text: "#6C1630", dot: "#CA4468" },
  working: { bg: "#E8F6FC", border: "#9ED0E6", text: "#0D415A", dot: "#1E78A3" },
  investigating: { bg: "#F1ECFE", border: "#C4B1F6", text: "#311C6E", dot: "#6242C4" },
  idle: { bg: "#F0F2ED", border: "#DEDCD6", text: "#564F51", dot: "#746D70" },
};

export function StatusBadge({
  status,
  label,
  pulse = false,
  className = "",
}: {
  status?: string;
  label?: string;
  pulse?: boolean;
  className?: string;
}) {
  const key = (status || "idle").toLowerCase();
  const s = BADGE_STYLES[key] || BADGE_STYLES.idle;
  return (
    <span
      className={`badge uppercase ${className}`}
      style={{ backgroundColor: s.bg, borderColor: s.border, color: s.text }}
    >
      <span
        className={`h-1.5 w-1.5 rounded-[1px] ${pulse ? "animate-pulse" : ""}`}
        style={{ backgroundColor: s.dot }}
        aria-hidden="true"
      />
      {label || status || "idle"}
    </span>
  );
}

/**
 * Cohesive dashboard page header with mono eyebrow, display heading, and optional companion.
 */
export function DashboardPageHeader({
  eyebrow,
  tone = "mint",
  title,
  highlight,
  subtitle,
  actions,
  rightVisual,
}: {
  eyebrow: string;
  tone?: SentinelTone;
  title: string;
  highlight?: string;
  subtitle: string;
  actions?: React.ReactNode;
  rightVisual?: React.ReactNode;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, ease: SENTINEL_EASE }}
      className="mb-7 flex flex-wrap items-end justify-between gap-4 border-b border-[#DEDCD6] pb-5"
    >
      <div className="min-w-0 max-w-2xl">
        <MonoLabel tone={tone} className="mb-2">
          {eyebrow}
        </MonoLabel>
        <h1 className="font-display text-2xl font-semibold tracking-tight text-[#211C1D] sm:text-[32px] sm:leading-[1.1]">
          {title}{" "}
          {highlight && (
            <HighlightMark tone={tone} delay={0.12}>
              {highlight}
            </HighlightMark>
          )}
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-[#564F51]">{subtitle}</p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {rightVisual}
        {actions}
      </div>
    </motion.div>
  );
}

/**
 * Clean light-theme Recharts tooltip matching Sentinel's editorial palette.
 */
export function SentinelChartTooltip({
  active,
  payload,
  label,
  formatter,
}: {
  active?: boolean;
  payload?: Array<{ color?: string; name?: string; value?: number | string }>;
  label?: string;
  formatter?: (val: number | string | undefined, name: string | undefined) => string;
}) {
  if (!active || !payload || payload.length === 0) return null;
  const formattedLabel =
    label && String(label).includes("T") && String(label).length >= 16
      ? String(label).slice(11, 16)
      : String(label ?? "");

  return (
    <div className="rounded-[8px] border border-[#211C1D] bg-white px-3 py-2 shadow-tactile-sm">
      {formattedLabel && (
        <div className="mono-label mb-1.5 border-b border-[#DEDCD6] pb-1 text-[10px] font-medium text-[#746D70]">
          {formattedLabel}
        </div>
      )}
      <div className="space-y-1">
        {payload.map((entry, idx) => (
          <div key={idx} className="flex items-center justify-between gap-4 text-xs">
            <span className="flex items-center gap-1.5 text-[#564F51]">
              <span
                className="inline-block h-2 w-2 rounded-[1px]"
                style={{ backgroundColor: entry.color || "#211C1D" }}
              />
              {entry.name}
            </span>
            <span className="font-mono font-semibold tabular-nums text-[#211C1D]">
              {formatter ? formatter(entry.value, entry.name) : String(entry.value ?? 0)}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
