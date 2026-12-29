"use client";

import React, { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  ASTRONAUT_CATS,
  CAT_LIST,
  CatActivity,
  CatId,
  POSE_INDEX,
  mapSystemStateToActivity,
} from "@/lib/universe";

const FRAME_COUNT = 13;

interface AstronautCatProps {
  catId?: CatId;
  activity?: CatActivity;
  systemState?: string;
  size?: number;
  interactive?: boolean;
  showBadge?: boolean;
  onSelect?: (catId: CatId) => void;
  className?: string;
}

export function AstronautCat({
  catId = "sentinel",
  activity,
  systemState,
  size = 96,
  interactive = false,
  showBadge = false,
  onSelect,
  className = "",
}: AstronautCatProps) {
  const cat = ASTRONAUT_CATS[catId] || ASTRONAUT_CATS.sentinel;
  const resolvedActivity: CatActivity = activity || mapSystemStateToActivity(systemState);
  const [blinking, setBlinking] = useState(false);
  const [petBurst, setPetBurst] = useState(false);

  useEffect(() => {
    if (resolvedActivity !== "idle" && resolvedActivity !== "happy") {
      setBlinking(false);
      return;
    }
    const timer = setInterval(() => {
      setBlinking(true);
      setTimeout(() => setBlinking(false), 180);
    }, 3800);
    return () => clearInterval(timer);
  }, [resolvedActivity]);

  const activePose: CatActivity | "blink" =
    blinking && resolvedActivity === "idle" ? "blink" : resolvedActivity;
  const frameIndex = POSE_INDEX[activePose] ?? 0;

  const anim =
    petBurst || resolvedActivity === "celebrating" || resolvedActivity === "excited"
      ? { y: [0, -7, 0, -4, 0], transition: { duration: 0.9, repeat: petBurst ? 0 : Infinity, repeatDelay: 0.6 } }
      : resolvedActivity === "alert"
      ? { x: [0, -2, 2, -1, 0], transition: { duration: 0.45, repeat: Infinity, repeatDelay: 1.0 } }
      : resolvedActivity === "walking" || resolvedActivity === "running"
      ? {
          y: [0, -3, 0],
          x: resolvedActivity === "running" ? [-3, 3, -3] : [-1.5, 1.5, -1.5],
          transition: { duration: resolvedActivity === "running" ? 0.55 : 1.1, repeat: Infinity, ease: "easeInOut" as const },
        }
      : resolvedActivity === "sleeping"
      ? { scaleY: [1, 0.98, 1], transition: { duration: 2.8, repeat: Infinity, ease: "easeInOut" as const } }
      : { y: [0, -2.5, 0], transition: { duration: 3.0, repeat: Infinity, ease: "easeInOut" as const } };

  const handleClick = () => {
    if (interactive) {
      setPetBurst(true);
      setTimeout(() => setPetBurst(false), 950);
    }
    if (onSelect) onSelect(cat.id);
  };

  const bgPosX = (frameIndex / (FRAME_COUNT - 1)) * 100;

  return (
    <div className={`relative inline-flex flex-col items-center select-none ${className}`}>
      <motion.button
        type="button"
        onClick={handleClick}
        animate={anim}
        whileHover={interactive || onSelect ? { y: -4 } : undefined}
        className={`relative rounded-[8px] border border-transparent p-0.5 transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#69D7D2] ${
          interactive || onSelect ? "cursor-pointer" : "cursor-default pointer-events-none"
        }`}
        aria-label={`${cat.name} — ${cat.title} (${resolvedActivity})`}
        title={interactive ? `Click to pet ${cat.name}! (${resolvedActivity})` : `${cat.name}: ${cat.role}`}
      >
        <div
          className="pixelated shrink-0"
          style={{
            width: `${size}px`,
            height: `${size}px`,
            backgroundImage: `url(${cat.sheet})`,
            backgroundSize: `${FRAME_COUNT * 100}% 100%`,
            backgroundPosition: `${bgPosX}% 0%`,
            backgroundRepeat: "no-repeat",
          }}
        />
        <AnimatePresence>
          {petBurst && (
            <motion.span
              initial={{ opacity: 1, y: 0, scale: 0.7 }}
              animate={{ opacity: 0, y: -22, scale: 1.1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.85 }}
              className="pointer-events-none absolute -top-2 right-1 text-[16px] font-bold text-[#E77B99]"
              aria-hidden="true"
            >
              ♥
            </motion.span>
          )}
        </AnimatePresence>
      </motion.button>

      {showBadge && (
        <div
          className="mt-1.5 inline-flex items-center gap-1.5 rounded-[4px] border bg-[#12172E] px-2.5 py-0.5 text-[12px] font-semibold"
          style={{ borderColor: cat.trim, color: cat.trim }}
        >
          <span
            className="h-2 w-2 rounded-full animate-pixel-pulse"
            style={{ backgroundColor: cat.trim }}
          />
          <span>{cat.name}</span>
          <span className="text-[#A5AED4] font-normal">· {resolvedActivity}</span>
        </div>
      )}
    </div>
  );
}

interface CrewStripProps {
  selectedCat: CatId;
  onSelect: (catId: CatId) => void;
  activityOverride?: CatActivity;
}

export function AstronautCrewStrip({ selectedCat, onSelect, activityOverride }: CrewStripProps) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
      {CAT_LIST.map((cat) => {
        const active = selectedCat === cat.id;
        return (
          <button
            key={cat.id}
            type="button"
            onClick={() => onSelect(cat.id)}
            className={`group flex flex-col items-center rounded-[8px] border p-4 text-center transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#69D7D2] ${
              active
                ? "bg-[#22284F] shadow-cardHover"
                : "border-[#333A66] bg-[#1A2040] hover:border-[#69D7D2]"
            }`}
            style={{ borderColor: active ? cat.trim : undefined }}
          >
            <AstronautCat
              catId={cat.id}
              activity={active && activityOverride ? activityOverride : cat.id === "nova" ? "investigating" : cat.id === "pixel" ? "working" : cat.id === "byte" ? "thinking" : cat.id === "luna" ? "idle" : "happy"}
              size={72}
            />
            <div className="mt-2 text-[16px] font-semibold text-[#F5F7FF]">{cat.name}</div>
            <div className="text-[13px] font-medium" style={{ color: cat.trim }}>
              {cat.title}
            </div>
            <p className="mt-1 text-[13px] leading-snug text-[#A5AED4]">{cat.role}</p>
          </button>
        );
      })}
    </div>
  );
}
