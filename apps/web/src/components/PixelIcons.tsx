"use client";

import React from "react";

interface IconProps {
  className?: string;
}

export function PxLogo({ className = "h-6 w-6" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" aria-hidden="true">
      <rect x="2" y="1" width="12" height="1" fill="#69D7D2" />
      <rect x="1" y="2" width="14" height="6" fill="#211B38" />
      <rect x="1" y="2" width="1" height="6" fill="#69D7D2" />
      <rect x="14" y="2" width="1" height="6" fill="#69D7D2" />
      <rect x="3" y="4" width="3" height="2" fill="#69D7D2" />
      <rect x="10" y="4" width="3" height="2" fill="#69D7D2" />
      <rect x="7" y="4" width="2" height="1" fill="#FFC66B" />
      <rect x="2" y="8" width="12" height="3" fill="#39234D" />
      <rect x="3" y="11" width="10" height="2" fill="#A94B80" />
      <rect x="5" y="13" width="6" height="1" fill="#E77B99" />
      <rect x="7" y="14" width="2" height="1" fill="#FF9C61" />
    </svg>
  );
}

export function PxOverview({ className = "h-4 w-4" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true">
      <rect x="1" y="1" width="14" height="1" />
      <rect x="1" y="14" width="14" height="1" />
      <rect x="1" y="1" width="1" height="14" />
      <rect x="14" y="1" width="1" height="14" />
      <rect x="3" y="8" width="2" height="2" />
      <rect x="5" y="6" width="1" height="2" />
      <rect x="6" y="4" width="2" height="2" />
      <rect x="8" y="6" width="1" height="5" />
      <rect x="9" y="10" width="2" height="2" />
      <rect x="11" y="8" width="2" height="2" />
    </svg>
  );
}

export function PxCoins({ className = "h-4 w-4" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true">
      <rect x="5" y="2" width="6" height="1" />
      <rect x="3" y="3" width="10" height="2" />
      <rect x="3" y="6" width="10" height="2" opacity="0.85" />
      <rect x="3" y="9" width="10" height="2" opacity="0.7" />
      <rect x="4" y="12" width="8" height="2" opacity="0.55" />
      <rect x="7" y="3" width="2" height="1" fill="#171329" />
    </svg>
  );
}

export function PxSpark({ className = "h-4 w-4" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true">
      <rect x="7" y="1" width="2" height="4" />
      <rect x="7" y="11" width="2" height="4" />
      <rect x="1" y="7" width="4" height="2" />
      <rect x="11" y="7" width="4" height="2" />
      <rect x="5" y="5" width="6" height="6" />
      <rect x="6" y="6" width="4" height="4" fill="#FFC66B" />
      <rect x="3" y="3" width="2" height="2" opacity="0.7" />
      <rect x="11" y="3" width="2" height="2" opacity="0.7" />
      <rect x="3" y="11" width="2" height="2" opacity="0.7" />
      <rect x="11" y="11" width="2" height="2" opacity="0.7" />
    </svg>
  );
}

export function PxAlert({ className = "h-4 w-4" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true">
      <rect x="7" y="1" width="2" height="2" />
      <rect x="6" y="3" width="4" height="2" />
      <rect x="5" y="5" width="6" height="2" />
      <rect x="4" y="7" width="8" height="2" />
      <rect x="3" y="9" width="10" height="2" />
      <rect x="2" y="11" width="12" height="3" />
      <rect x="7" y="6" width="2" height="4" fill="#171329" />
      <rect x="7" y="11" width="2" height="2" fill="#171329" />
    </svg>
  );
}

export function PxRocket({ className = "h-4 w-4" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true">
      <rect x="7" y="1" width="2" height="2" />
      <rect x="6" y="3" width="4" height="2" />
      <rect x="5" y="5" width="6" height="6" />
      <rect x="7" y="6" width="2" height="2" fill="#171329" />
      <rect x="3" y="9" width="2" height="3" />
      <rect x="11" y="9" width="2" height="3" />
      <rect x="6" y="12" width="4" height="1" fill="#FF9C61" />
      <rect x="7" y="13" width="2" height="2" fill="#FFC66B" />
    </svg>
  );
}

export function PxShield({ className = "h-4 w-4" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true">
      <rect x="3" y="1" width="10" height="2" />
      <rect x="2" y="3" width="12" height="6" />
      <rect x="3" y="9" width="10" height="2" />
      <rect x="5" y="11" width="6" height="2" />
      <rect x="7" y="13" width="2" height="2" />
      <rect x="6" y="5" width="4" height="2" fill="#171329" />
      <rect x="7" y="7" width="2" height="3" fill="#171329" />
    </svg>
  );
}

export function PxFolder({ className = "h-4 w-4" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true">
      <rect x="1" y="3" width="6" height="2" />
      <rect x="1" y="5" width="14" height="9" />
      <rect x="3" y="7" width="10" height="1" fill="#171329" opacity="0.35" />
      <rect x="3" y="9" width="6" height="1" fill="#171329" opacity="0.35" />
    </svg>
  );
}

export function PxKey({ className = "h-4 w-4" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true">
      <rect x="2" y="4" width="5" height="6" />
      <rect x="3" y="6" width="2" height="2" fill="#171329" />
      <rect x="7" y="6" width="7" height="2" />
      <rect x="11" y="8" width="1" height="2" />
      <rect x="13" y="8" width="1" height="3" />
    </svg>
  );
}

export function PxTerminal({ className = "h-4 w-4" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true">
      <rect x="1" y="2" width="14" height="12" opacity="0.25" />
      <rect x="1" y="2" width="14" height="2" />
      <rect x="1" y="13" width="14" height="1" />
      <rect x="1" y="2" width="1" height="12" />
      <rect x="14" y="2" width="1" height="12" />
      <rect x="4" y="6" width="1" height="1" />
      <rect x="5" y="7" width="1" height="1" />
      <rect x="4" y="8" width="1" height="1" />
      <rect x="7" y="9" width="4" height="1" />
    </svg>
  );
}

export function PxBell({ className = "h-4 w-4" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true">
      <rect x="7" y="1" width="2" height="2" />
      <rect x="5" y="3" width="6" height="2" />
      <rect x="4" y="5" width="8" height="5" />
      <rect x="2" y="10" width="12" height="2" />
      <rect x="6" y="13" width="4" height="2" />
    </svg>
  );
}

export function PxClock({ className = "h-4 w-4" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true">
      <rect x="4" y="1" width="8" height="1" />
      <rect x="4" y="14" width="8" height="1" />
      <rect x="1" y="4" width="1" height="8" />
      <rect x="14" y="4" width="1" height="8" />
      <rect x="2" y="2" width="2" height="2" />
      <rect x="12" y="2" width="2" height="2" />
      <rect x="2" y="12" width="2" height="2" />
      <rect x="12" y="12" width="2" height="2" />
      <rect x="7" y="4" width="2" height="5" />
      <rect x="7" y="7" width="4" height="2" />
    </svg>
  );
}

export function PxSun({ className = "h-4 w-4" }: IconProps) {
  return (
    <svg viewBox="0 0 16 16" className={className} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true">
      <rect x="4" y="5" width="8" height="4" fill="#FFC66B" />
      <rect x="3" y="7" width="10" height="2" fill="#FF9C61" />
      <rect x="1" y="10" width="14" height="1" fill="#E77B99" />
      <rect x="3" y="12" width="10" height="1" fill="#A94B80" />
      <rect x="5" y="14" width="6" height="1" fill="#69D7D2" />
    </svg>
  );
}
