import React, { useRef } from "react";
import { type AnimationFrame } from "../lib/animationController";
import { ASTRONAUT_CATS, type CatId, FRAME_COUNT, POSE_INDEX } from "../lib/universe";

interface CompanionSpriteProps {
  catId: CatId;
  frame: AnimationFrame;
  scale: number;
  accentColor: string;
  quietOrPaused: boolean;
  label: string;
  onClick: () => void;
  onDragStart: (dx: number) => void;
  onDragMove: (dx: number) => void;
}

export function CompanionSprite({
  catId,
  frame,
  scale,
  accentColor,
  quietOrPaused,
  label,
  onClick,
  onDragStart,
  onDragMove,
}: CompanionSpriteProps) {
  const cat = ASTRONAUT_CATS[catId] ?? ASTRONAUT_CATS.sentinel;
  const px = 32 * scale;
  const frameIndex = POSE_INDEX[frame.pose] ?? 0;
  const bgPosX = (frameIndex / (FRAME_COUNT - 1)) * 100;

  const pointerRef = useRef<{
    active: boolean;
    dragged: boolean;
    startX: number;
    startY: number;
    lastX: number;
  }>({ active: false, dragged: false, startX: 0, startY: 0, lastX: 0 });

  const handlePointerDown = (e: React.PointerEvent<HTMLButtonElement>) => {
    if (e.button !== 0) return;
    pointerRef.current = {
      active: true,
      dragged: false,
      startX: e.screenX,
      startY: e.screenY,
      lastX: e.screenX,
    };
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLButtonElement>) => {
    const p = pointerRef.current;
    if (!p.active) return;
    const dx = e.screenX - p.lastX;
    p.lastX = e.screenX;
    const dist = Math.abs(e.screenX - p.startX) + Math.abs(e.screenY - p.startY);
    if (!p.dragged && dist >= 5) {
      p.dragged = true;
      onDragStart(dx);
    } else if (p.dragged && dx !== 0) {
      onDragMove(dx);
    }
  };

  const handlePointerUp = () => {
    const p = pointerRef.current;
    if (!p.active) return;
    const wasClick = !p.dragged;
    p.active = false;
    p.dragged = false;
    if (wasClick) {
      onClick();
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onClick();
    }
  };

  return (
    <button
      type="button"
      className="cat-button"
      aria-label={`${cat.name} (${cat.title}) — ${label}`}
      title={`${cat.name} (${cat.title}) — ${label}\nClick to interact · Drag to move`}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerCancel={handlePointerUp}
      onKeyDown={handleKeyDown}
      style={{ width: px + 8, height: px + 10 }}
    >
      <span className="cat-shadow" style={{ width: Math.max(44, px - 46) }} aria-hidden="true" />
      <div
        className="pixelated"
        style={{
          width: px,
          height: px,
          backgroundImage: `url(${cat.sheet})`,
          backgroundSize: `${FRAME_COUNT * 100}% 100%`,
          backgroundPosition: `${bgPosX}% 0%`,
          backgroundRepeat: "no-repeat",
          transform: `translate(${frame.offsetX}px, ${frame.offsetY}px) ${frame.flipX ? "scaleX(-1)" : ""}`,
        }}
      />
      <span
        className="cat-status-dot"
        style={{ backgroundColor: accentColor }}
        aria-hidden="true"
      >
        {quietOrPaused && (
          <span className="cat-pause-bars">
            <span />
            <span />
          </span>
        )}
      </span>
    </button>
  );
}
