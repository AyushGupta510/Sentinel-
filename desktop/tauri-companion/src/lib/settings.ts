import { DEFAULT_EVENT_FILTERS } from "./stateMachine";
import { type CatId, resolveCharacterId } from "./universe";

export const MIN_SPRITE_SCALE = 2;
export const MAX_SPRITE_SCALE = 6;
export const DEFAULT_SPRITE_SCALE = 4;

export interface CompanionSettings {
  pos_x: number | null;
  pos_y: number | null;
  always_on_top: boolean;
  quiet_mode: boolean;
  allow_critical_in_quiet: boolean;
  reduced_motion: boolean;
  active_character: CatId;
  event_filters: string[];
  bubble_duration_ms: number;
  warning_duration_ms: number;
  sprite_scale: number;
}

export const DEFAULT_SETTINGS: CompanionSettings = {
  pos_x: null,
  pos_y: null,
  always_on_top: true,
  quiet_mode: false,
  allow_critical_in_quiet: true,
  reduced_motion: false,
  active_character: "sentinel",
  event_filters: [...DEFAULT_EVENT_FILTERS].sort(),
  bubble_duration_ms: 6000,
  warning_duration_ms: 9000,
  sprite_scale: DEFAULT_SPRITE_SCALE,
};

export function sanitizeSettings(raw: Partial<CompanionSettings> | null | undefined): CompanionSettings {
  const input = raw ?? {};
  const scale = Math.max(
    MIN_SPRITE_SCALE,
    Math.min(MAX_SPRITE_SCALE, Math.floor(Number(input.sprite_scale ?? DEFAULT_SPRITE_SCALE))),
  );
  const bubbleMs = Math.max(2000, Math.min(30000, Math.floor(Number(input.bubble_duration_ms ?? 6000))));
  const warnMs = Math.max(3000, Math.min(60000, Math.floor(Number(input.warning_duration_ms ?? 9000))));
  const filters = Array.isArray(input.event_filters)
    ? [...new Set(input.event_filters.map((f) => String(f).trim().toLowerCase()).filter(Boolean))].sort()
    : [...DEFAULT_EVENT_FILTERS].sort();

  return {
    pos_x: typeof input.pos_x === "number" && Number.isFinite(input.pos_x) ? Math.floor(input.pos_x) : null,
    pos_y: typeof input.pos_y === "number" && Number.isFinite(input.pos_y) ? Math.floor(input.pos_y) : null,
    always_on_top: input.always_on_top ?? true,
    quiet_mode: Boolean(input.quiet_mode),
    allow_critical_in_quiet: input.allow_critical_in_quiet ?? true,
    reduced_motion: Boolean(input.reduced_motion),
    active_character: resolveCharacterId(input.active_character),
    event_filters: filters,
    bubble_duration_ms: bubbleMs,
    warning_duration_ms: warnMs,
    sprite_scale: scale,
  };
}
