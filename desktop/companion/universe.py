from __future__ import annotations

import json
from pathlib import Path
from typing import Any

COMPANION_DIR = Path(__file__).resolve().parent
SPRITES_DIR = COMPANION_DIR / "assets" / "sprites"
SPEC_PATH = COMPANION_DIR.parent.parent / "design" / "sentinel_universe.json"

POSE_ORDER: list[str] = [
    "idle",
    "blink",
    "walking",
    "happy",
    "thinking",
    "sleeping",
    "running",
    "excited",
    "sad",
    "alert",
    "working",
    "investigating",
    "celebrating",
]

POSE_INDEX: dict[str, int] = {name: idx for idx, name in enumerate(POSE_ORDER)}
FRAME_COUNT: int = len(POSE_ORDER)

FALLBACK_COLORS: dict[str, str] = {
    "midnightNavy": "#10182B",
    "deepIndigo": "#171B38",
    "darkPurple": "#251B42",
    "surfaceCard": "#1A2040",
    "surfaceElevated": "#22284F",
    "surfaceInput": "#12172E",
    "borderSubtle": "#333A66",
    "borderStrong": "#4A5288",
    "electricCyan": "#69D7D2",
    "neonTurquoise": "#54E6D0",
    "electricBlue": "#779CFF",
    "sunsetOrange": "#FF9C61",
    "goldenYellow": "#FFC66B",
    "coralPink": "#E77B99",
    "violet": "#A779EF",
    "softMint": "#85E3C3",
    "inkPrimary": "#F5F7FF",
    "inkSecondary": "#D4DAF2",
    "inkMuted": "#A5AED4",
}

FALLBACK_CHARACTERS: list[dict[str, Any]] = [
    {
        "id": "sentinel",
        "name": "Sentinel",
        "title": "The Guardian",
        "role": "Overall protection & system health",
        "trim": "#69D7D2",
        "eye": "#69D7D2",
        "collar": "#FF9C61",
    },
    {
        "id": "nova",
        "name": "Nova",
        "title": "The Explorer",
        "role": "Investigations & discovery",
        "trim": "#779CFF",
        "eye": "#54E6D0",
        "collar": "#A779EF",
    },
    {
        "id": "pixel",
        "name": "Pixel",
        "title": "The Engineer",
        "role": "Monitoring & cost analysis",
        "trim": "#FF9C61",
        "eye": "#54E6D0",
        "collar": "#FFC66B",
    },
    {
        "id": "luna",
        "name": "Luna",
        "title": "The Observer",
        "role": "Deployments & continuous watch",
        "trim": "#85E3C3",
        "eye": "#85E3C3",
        "collar": "#779CFF",
    },
    {
        "id": "byte",
        "name": "Byte",
        "title": "The Researcher",
        "role": "Model intelligence & evals",
        "trim": "#FFC66B",
        "eye": "#FFC66B",
        "collar": "#E77B99",
    },
]

FALLBACK_ACTIVITIES: list[dict[str, Any]] = [
    {"id": "idle", "label": "Idle", "mood": "Calm", "accent": "#69D7D2"},
    {"id": "walking", "label": "Walking", "mood": "Patrolling", "accent": "#779CFF"},
    {"id": "happy", "label": "Happy", "mood": "Cheerful", "accent": "#85E3C3"},
    {"id": "thinking", "label": "Thinking", "mood": "Analyzing", "accent": "#A779EF"},
    {"id": "sleeping", "label": "Sleeping", "mood": "Resting", "accent": "#779CFF"},
    {"id": "running", "label": "Running", "mood": "Active", "accent": "#54E6D0"},
    {"id": "excited", "label": "Excited", "mood": "Energized", "accent": "#FFC66B"},
    {"id": "sad", "label": "Sad", "mood": "Subdued", "accent": "#779CFF"},
    {"id": "alert", "label": "Alert", "mood": "Attentive", "accent": "#FF9C61"},
    {"id": "working", "label": "Working", "mood": "Focused", "accent": "#54E6D0"},
    {"id": "investigating", "label": "Investigating", "mood": "Scanning", "accent": "#A779EF"},
    {"id": "celebrating", "label": "Celebrating", "mood": "Delighted", "accent": "#FFC66B"},
]


def load_universe_spec() -> dict[str, Any]:
    if SPEC_PATH.exists():
        try:
            return json.loads(SPEC_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "colors": FALLBACK_COLORS,
        "characters": FALLBACK_CHARACTERS,
        "activities": FALLBACK_ACTIVITIES,
    }


UNIVERSE_SPEC: dict[str, Any] = load_universe_spec()
COLORS: dict[str, str] = {**FALLBACK_COLORS, **UNIVERSE_SPEC.get("colors", {})}
CHARACTERS: list[dict[str, Any]] = UNIVERSE_SPEC.get("characters", FALLBACK_CHARACTERS)
CHARACTER_MAP: dict[str, dict[str, Any]] = {c["id"]: c for c in CHARACTERS}
ACTIVITIES: list[dict[str, Any]] = UNIVERSE_SPEC.get("activities", FALLBACK_ACTIVITIES)
ACTIVITY_MAP: dict[str, dict[str, Any]] = {a["id"]: a for a in ACTIVITIES}


def resolve_character_id(cat_id: str | None) -> str:
    candidate = str(cat_id or "").strip().lower()
    if candidate in CHARACTER_MAP:
        return candidate
    return "sentinel"


def sprite_sheet_path(cat_id: str) -> Path:
    resolved = resolve_character_id(cat_id)
    p = SPRITES_DIR / f"{resolved}_sheet.png"
    if p.exists():
        return p
    return SPRITES_DIR / "sentinel_sheet.png"


def portrait_path(cat_id: str) -> Path:
    resolved = resolve_character_id(cat_id)
    p = SPRITES_DIR / f"{resolved}.png"
    if p.exists():
        return p
    return SPRITES_DIR / "sentinel.png"
