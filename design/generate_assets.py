#!/usr/bin/env python3
"""Generate crisp, shared transparent pixel-art PNG sprites & sprite sheets for Sentinel's 5 astronaut cats.

Outputs:
- design/sprites/<cat_id>.png              (192x192 crisp portrait scaled 6x from 32x32)
- design/sprites/<cat_id>_sheet.png        (12 poses + blink frame, 128x128 per frame, nearest-neighbor)
- design/sprites/character_sheet.png       (overview showcase sheet of all 5 astronaut cats)
- Copied into apps/web/public/sprites/ and desktop/companion/assets/sprites/
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SPEC_PATH = ROOT / "design" / "sentinel_universe.json"
OUT_DESIGN = ROOT / "design" / "sprites"
OUT_WEB = ROOT / "apps" / "web" / "public" / "sprites"
OUT_DESKTOP = ROOT / "desktop" / "companion" / "assets" / "sprites"

# Exact pose index ordering shared by Web & PySide6 sprite sheet renderers
POSES = [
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


def hex_rgba(h: str, a: int = 255) -> tuple[int, int, int, int]:
    s = h.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), a)


def px(img: Image.Image, x: int, y: int, w: int, h: int, color: tuple[int, int, int, int]) -> None:
    if w <= 0 or h <= 0:
        return
    draw = ImageDraw.Draw(img)
    draw.rectangle([x, y, x + w - 1, y + h - 1], fill=color)


def draw_pointed_ear(
    img: Image.Image,
    x: int,
    y: int,
    side: str,
    outline: tuple[int, int, int, int],
    suit: tuple[int, int, int, int],
    inner: tuple[int, int, int, int],
) -> None:
    """Crisp triangular pointed cat ear integrated onto the astronaut helmet."""
    if side == "left":
        px(img, x + 0, y + 0, 2, 1, outline)
        px(img, x + 0, y + 1, 3, 1, outline)
        px(img, x + 0, y + 2, 4, 1, outline)
        px(img, x + 0, y + 3, 5, 2, outline)
        px(img, x + 1, y + 1, 1, 4, suit)
        px(img, x + 2, y + 2, 2, 3, suit)
        px(img, x + 2, y + 3, 1, 2, inner)
    else:
        px(img, x + 3, y + 0, 2, 1, outline)
        px(img, x + 2, y + 1, 3, 1, outline)
        px(img, x + 1, y + 2, 4, 1, outline)
        px(img, x + 0, y + 3, 5, 2, outline)
        px(img, x + 3, y + 1, 1, 4, suit)
        px(img, x + 1, y + 2, 2, 3, suit)
        px(img, x + 2, y + 3, 1, 2, inner)


def draw_cat(cat: dict, pose: str = "idle") -> Image.Image:
    """Hand-crafted 32x32 pixel-art astronaut cat sprite with pointed cat ears, visor, & curved tail."""
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))

    outline = hex_rgba("#0B0F1F")
    suit = hex_rgba(cat["suit"])
    suit_sh = hex_rgba(cat["suitShadow"])
    trim = hex_rgba(cat["trim"])
    visor = hex_rgba(cat["visor"])
    eye = hex_rgba(cat["eye"])
    collar = hex_rgba(cat["collar"])
    ear_in = hex_rgba(cat["earInner"])
    white_hi = (255, 255, 255, 225)
    gold = hex_rgba("#FFC66B")
    pink = hex_rgba("#E77B99")
    orange = hex_rgba("#FF9C61")
    cyan = hex_rgba("#54E6D0")
    violet = hex_rgba("#A779EF")
    blue = hex_rgba("#779CFF")

    y_off = 0
    if pose in ("happy", "excited", "celebrating"):
        y_off = -1
    elif pose == "sad":
        y_off = 1

    # --- Sleeping curled-up pose ---
    if pose == "sleeping":
        # Curled tail wrapping front
        px(img, 5, 24, 6, 3, outline)
        px(img, 6, 25, 4, 1, trim)
        px(img, 5, 22, 2, 3, outline)
        px(img, 6, 23, 1, 1, collar)
        # Body capsule
        px(img, 7, 19, 18, 9, outline)
        px(img, 8, 20, 16, 7, suit)
        px(img, 8, 25, 16, 2, suit_sh)
        px(img, 16, 20, 2, 7, collar)
        # Helmet resting on paws
        px(img, 7, 14, 12, 10, outline)
        px(img, 8, 15, 10, 8, suit)
        px(img, 9, 16, 8, 6, visor)
        px(img, 10, 19, 2, 1, eye)
        px(img, 14, 19, 2, 1, eye)
        draw_pointed_ear(img, 7, 10, "left", outline, suit, ear_in)
        draw_pointed_ear(img, 14, 10, "right", outline, suit, ear_in)
        # Floating Z pixels
        px(img, 21, 9, 4, 1, blue)
        px(img, 23, 10, 1, 1, blue)
        px(img, 22, 11, 1, 1, blue)
        px(img, 21, 12, 4, 1, blue)
        px(img, 25, 5, 3, 1, cyan)
        px(img, 26, 6, 1, 1, cyan)
        px(img, 25, 7, 3, 1, cyan)
        return img

    # --- Backpack / life-support unit behind torso ---
    px(img, 6, 18 + y_off, 4, 8, outline)
    px(img, 7, 19 + y_off, 2, 6, suit_sh)
    px(img, 7, 20 + y_off, 1, 2, trim)

    # --- Expressive curved astronaut cat tail ---
    if pose == "sad":
        # Droopy low tail
        px(img, 22, 23 + y_off, 5, 2, outline)
        px(img, 23, 24 + y_off, 4, 1, trim)
        px(img, 26, 25 + y_off, 2, 3, outline)
        px(img, 27, 26 + y_off, 1, 1, collar)
    elif pose in ("excited", "celebrating", "happy", "alert"):
        # High energetic curved S-tail
        px(img, 22, 22 + y_off, 3, 2, outline)
        px(img, 24, 19 + y_off, 3, 4, outline)
        px(img, 25, 16 + y_off, 3, 4, outline)
        px(img, 24, 14 + y_off, 3, 3, outline)
        px(img, 23, 23 + y_off, 2, 1, suit)
        px(img, 25, 20 + y_off, 1, 3, trim)
        px(img, 26, 17 + y_off, 1, 3, suit)
        px(img, 25, 15 + y_off, 1, 1, collar)
    else:
        # Classic playful curved cat tail
        px(img, 22, 22 + y_off, 4, 2, outline)
        px(img, 25, 18 + y_off, 3, 5, outline)
        px(img, 26, 16 + y_off, 3, 3, outline)
        px(img, 23, 23 + y_off, 2, 1, suit)
        px(img, 26, 19 + y_off, 1, 3, trim)
        px(img, 27, 17 + y_off, 1, 1, collar)

    # --- Legs / boots ---
    l_shift = -2 if pose == "running" else (-1 if pose == "walking" else 0)
    r_shift = 2 if pose == "running" else (1 if pose == "walking" else 0)
    # Left leg
    px(img, 10 + l_shift, 25 + y_off, 5, 5, outline)
    px(img, 11 + l_shift, 25 + y_off, 3, 3, suit)
    px(img, 10 + l_shift, 28 + y_off, 5, 2, trim)
    # Right leg
    px(img, 17 + r_shift, 25 + y_off, 5, 5, outline)
    px(img, 18 + r_shift, 25 + y_off, 3, 3, suit_sh)
    px(img, 17 + r_shift, 28 + y_off, 5, 2, trim)

    # --- Torso spacesuit ---
    px(img, 9, 17 + y_off, 14, 9, outline)
    px(img, 10, 18 + y_off, 12, 7, suit)
    px(img, 10, 23 + y_off, 12, 2, suit_sh)
    # Chest control badge
    px(img, 13, 20 + y_off, 6, 3, visor)
    px(img, 14, 21 + y_off, 2, 1, eye)
    px(img, 17, 21 + y_off, 1, 1, gold)
    # Collar / scarf ring
    px(img, 9, 17 + y_off, 14, 2, collar)
    px(img, 10, 17 + y_off, 12, 1, trim)

    # --- Arms & props ---
    if pose == "working":
        px(img, 7, 19 + y_off, 3, 4, outline)
        px(img, 8, 20 + y_off, 1, 2, suit)
        # Mini cyan hologram laptop
        px(img, 3, 20 + y_off, 7, 5, visor)
        px(img, 4, 21 + y_off, 5, 3, cyan)
        px(img, 5, 22 + y_off, 2, 1, white_hi)
        px(img, 22, 19 + y_off, 3, 4, outline)
        px(img, 23, 20 + y_off, 1, 2, suit)
    elif pose == "investigating":
        px(img, 7, 19 + y_off, 3, 4, outline)
        px(img, 8, 20 + y_off, 1, 2, suit)
        # Floating holographic scanner ring
        px(img, 21, 16 + y_off, 6, 6, visor)
        px(img, 22, 17 + y_off, 4, 4, violet)
        px(img, 23, 18 + y_off, 2, 2, cyan)
    elif pose in ("happy", "excited", "celebrating"):
        # Raised cheering paws
        px(img, 6, 15 + y_off, 3, 5, outline)
        px(img, 7, 16 + y_off, 1, 3, suit)
        px(img, 23, 15 + y_off, 3, 5, outline)
        px(img, 24, 16 + y_off, 1, 3, suit)
    else:
        px(img, 7, 19 + y_off, 3, 5, outline)
        px(img, 8, 20 + y_off, 1, 3, suit)
        px(img, 22, 19 + y_off, 3, 5, outline)
        px(img, 23, 20 + y_off, 1, 3, suit)

    # --- Pointed Cat Ears poking through helmet dome ---
    draw_pointed_ear(img, 6, 2 + y_off, "left", outline, suit, ear_in)
    draw_pointed_ear(img, 21, 2 + y_off, "right", outline, suit, ear_in)

    # --- Unique head crest accessory per character ---
    if cat["id"] == "sentinel":
        px(img, 15, 2 + y_off, 2, 4, outline)
        px(img, 15, 2 + y_off, 2, 2, cyan)
    elif cat["id"] == "nova":
        px(img, 15, 1 + y_off, 2, 5, outline)
        px(img, 14, 1 + y_off, 4, 2, violet)
        px(img, 15, 2 + y_off, 2, 1, cyan)
    elif cat["id"] == "pixel":
        px(img, 14, 2 + y_off, 4, 3, outline)
        px(img, 15, 2 + y_off, 2, 2, orange)
    elif cat["id"] == "luna":
        px(img, 14, 1 + y_off, 4, 3, cyan)
        px(img, 16, 1 + y_off, 2, 2, hex_rgba("#10182B"))
    else:  # byte
        px(img, 15, 1 + y_off, 2, 4, outline)
        px(img, 14, 2 + y_off, 4, 2, gold)

    # --- Astronaut Helmet Dome ---
    px(img, 8, 6 + y_off, 16, 1, outline)
    px(img, 6, 7 + y_off, 20, 10, outline)
    px(img, 8, 17 + y_off, 16, 1, outline)

    px(img, 8, 7 + y_off, 16, 10, suit)
    px(img, 7, 8 + y_off, 18, 8, suit)
    px(img, 8, 15 + y_off, 16, 2, suit_sh)
    # Specular sheen on helmet
    px(img, 11, 7 + y_off, 5, 1, white_hi)
    # Helmet ear radio discs
    px(img, 5, 10 + y_off, 2, 4, trim)
    px(img, 25, 10 + y_off, 2, 4, trim)

    # --- Glowing Glass Visor ---
    px(img, 9, 9 + y_off, 14, 6, visor)
    px(img, 10, 8 + y_off, 12, 7, visor)
    px(img, 10, 9 + y_off, 2, 1, white_hi)
    px(img, 10, 10 + y_off, 1, 1, white_hi)

    # --- Expressive Eyes ---
    if pose == "blink":
        px(img, 11, 11 + y_off, 3, 1, eye)
        px(img, 18, 11 + y_off, 3, 1, eye)
    elif pose in ("happy", "excited", "celebrating"):
        px(img, 11, 11 + y_off, 1, 1, eye)
        px(img, 12, 10 + y_off, 1, 1, eye)
        px(img, 13, 11 + y_off, 1, 1, eye)
        px(img, 18, 11 + y_off, 1, 1, eye)
        px(img, 19, 10 + y_off, 1, 1, eye)
        px(img, 20, 11 + y_off, 1, 1, eye)
    elif pose == "sad":
        px(img, 11, 11 + y_off, 3, 2, blue)
        px(img, 18, 11 + y_off, 3, 2, blue)
        px(img, 12, 13 + y_off, 1, 2, cyan)  # tiny tear glint
    elif pose == "alert":
        px(img, 11, 9 + y_off, 3, 4, orange)
        px(img, 18, 9 + y_off, 3, 4, orange)
        px(img, 12, 10 + y_off, 1, 2, visor)
        px(img, 19, 10 + y_off, 1, 2, visor)
    elif pose in ("thinking", "investigating"):
        px(img, 11, 10 + y_off, 3, 2, eye)
        px(img, 18, 10 + y_off, 3, 2, eye)
        px(img, 12, 9 + y_off, 1, 1, white_hi)
        px(img, 19, 9 + y_off, 1, 1, white_hi)
    else:
        px(img, 11, 10 + y_off, 3, 3, eye)
        px(img, 18, 10 + y_off, 3, 3, eye)
        px(img, 11, 10 + y_off, 1, 1, white_hi)
        px(img, 18, 10 + y_off, 1, 1, white_hi)

    # Cat nose & whisker blush
    px(img, 15, 13 + y_off, 2, 1, pink)
    px(img, 10, 13 + y_off, 1, 1, pink)
    px(img, 21, 13 + y_off, 1, 1, pink)

    # Pose floating indicator symbols
    if pose == "alert":
        px(img, 25, 0, 4, 6, outline)
        px(img, 26, 1, 2, 2, orange)
        px(img, 26, 4, 2, 1, orange)
    elif pose == "thinking":
        px(img, 26, 1, 4, 4, violet)
        px(img, 27, 2, 2, 2, white_hi)
        px(img, 24, 5, 2, 2, violet)
    elif pose in ("celebrating", "excited", "happy"):
        px(img, 26, 1, 3, 1, gold)
        px(img, 27, 0, 1, 3, gold)
        px(img, 2, 3, 3, 1, cyan)
        px(img, 3, 2, 1, 3, cyan)

    return img


def main() -> None:
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    cats = spec["characters"]

    for d in (OUT_DESIGN, OUT_WEB, OUT_DESKTOP):
        d.mkdir(parents=True, exist_ok=True)

    cell_w, cell_h = 160, 210
    sheet = Image.new("RGBA", (cell_w * len(cats) + 40, cell_h + 74), hex_rgba("#10182B"))
    sd = ImageDraw.Draw(sheet)
    try:
        font_title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
        font_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13)
    except Exception:
        font_title = ImageFont.load_default()
        font_sub = font_title

    sd.text((22, 18), "SENTINEL — ASTRONAUT CAT GUARDIAN COLLECTION", fill=hex_rgba("#F5F7FF"), font=font_title)

    for idx, cat in enumerate(cats):
        base = draw_cat(cat, "idle")
        portrait = base.resize((192, 192), resample=Image.Resampling.NEAREST)
        portrait_path = OUT_DESIGN / f"{cat['id']}.png"
        portrait.save(portrait_path)

        # Build 13-frame sprite sheet (idle, blink + 11 remaining activities)
        sprite_row = Image.new("RGBA", (32 * len(POSES), 32), (0, 0, 0, 0))
        for p_idx, pose in enumerate(POSES):
            frame = draw_cat(cat, pose)
            sprite_row.paste(frame, (p_idx * 32, 0))
        sprite_row_scaled = sprite_row.resize(
            (32 * len(POSES) * 4, 32 * 4), resample=Image.Resampling.NEAREST
        )
        sheet_path = OUT_DESIGN / f"{cat['id']}_sheet.png"
        sprite_row_scaled.save(sheet_path)

        for dest in (OUT_WEB, OUT_DESKTOP):
            shutil.copy2(portrait_path, dest / portrait_path.name)
            shutil.copy2(sheet_path, dest / sheet_path.name)

        x0 = 20 + idx * cell_w
        y0 = 58
        sd.rectangle(
            [x0 + 6, y0, x0 + cell_w - 6, y0 + cell_h - 10],
            fill=hex_rgba("#1A2040"),
            outline=hex_rgba(cat["trim"]),
            width=2,
        )
        thumb = base.resize((128, 128), resample=Image.Resampling.NEAREST)
        sheet.paste(thumb, (x0 + 16, y0 + 10), thumb)
        sd.text((x0 + 18, y0 + 144), cat["name"], fill=hex_rgba("#F5F7FF"), font=font_title)
        sd.text((x0 + 18, y0 + 168), cat["title"], fill=hex_rgba(cat["trim"]), font=font_sub)

    showcase_path = OUT_DESIGN / "character_sheet.png"
    sheet.save(showcase_path)
    print(f"Generated {len(cats)} pointed-ear astronaut cats x {len(POSES)} poses + {showcase_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
