# Sentinel — The Living AI Universe Design System

Unified frontend & desktop companion design reference for **Sentinel — The AI Production Guardian**.

## 1. Unified Color Palette

| Role | Color | Hex |
|---|---|---|
| Base background | Midnight navy | `#10182B` |
| Shell / sidebar / header | Deep indigo | `#171B38` |
| Accent horizon / surface | Dark purple | `#251B42` |
| Primary card surface | Slate indigo | `#1A2040` |
| Elevated surface | Elevated indigo | `#22284F` |
| Input surface | Deep navy | `#12172E` |
| Primary tech accent | Electric cyan | `#69D7D2` |
| Live / active highlight | Neon turquoise | `#54E6D0` |
| Investigation / working | Electric blue | `#779CFF` |
| Warning / telemetry | Sunset orange | `#FF9C61` |
| Recommendations / gold | Golden yellow | `#FFC66B` |
| Critical / alert | Coral pink | `#E77B99` |
| Analysis / RAG | Violet | `#A779EF` |
| Healthy / resolved | Soft mint | `#85E3C3` |
| Primary ink | Near-white | `#F5F7FF` |
| Secondary ink | Soft lavender-white | `#D4DAF2` |
| Muted metadata | Crisp slate-blue | `#A5AED4` |

## 2. Typography System

- **UI / Headings / Body / Tables / Forms:** `Inter` (`30–36px` main headings, `21–24px` section headings, `17–19px` card titles, `15–16px` body, `14–16px` navigation, `13–14px` chart labels).
- **Metrics / IDs / Timestamps / Code:** `JetBrains Mono` with `tabular-nums` (`30–38px` KPI values).
- **Decorative accents only:** `Press Start 2P` (wordmark) and `Silkscreen` (tiny eyebrow accents). Never used on body copy, metrics, forms, or tables.

## 3. Astronaut Cat Character Collection

Generated deterministically from [`design/sentinel_universe.json`](../design/sentinel_universe.json) via [`design/generate_assets.py`](../design/generate_assets.py) into shared transparent PNG portraits and 13-frame sprite sheets (`apps/web/public/sprites/` and `desktop/companion/assets/sprites/`):

| ID | Name | Title | Role | Trim | Eye | Collar |
|---|---|---|---|---|---|---|
| `sentinel` | Sentinel | The Guardian | Overall protection & system health (Overview) | `#69D7D2` | `#69D7D2` | `#FF9C61` |
| `nova` | Nova | The Explorer | Investigations & discovery (Incidents / Agents) | `#779CFF` | `#54E6D0` | `#A779EF` |
| `pixel` | Pixel | The Engineer | Monitoring, telemetry & costs (Costs) | `#FF9C61` | `#54E6D0` | `#FFC66B` |
| `luna` | Luna | The Observer | Deployments, traces & watch (Deploys) | `#85E3C3` | `#85E3C3` | `#779CFF` |
| `byte` | Byte | The Researcher | Model intelligence & evals (Model Advisor) | `#FFC66B` | `#FFC66B` | `#E77B99` |

## 4. 12 Animation States & Sprite Sheet Frame Order

Each `<cat_id>_sheet.png` contains 13 crisp `128×128` nearest-neighbor frames (scaled from `32×32`):

`0: idle` · `1: blink` · `2: walking` · `3: happy` · `4: thinking` · `5: sleeping` · `6: running` · `7: excited` · `8: sad` · `9: alert` · `10: working` · `11: investigating` · `12: celebrating`

## 5. Event-to-Character Mapping (Web & PySide6)

| System Event | `CatState` | Astronaut Cat Activity |
|---|---|---|
| Systems healthy | `healthy` | `happy` |
| Idle / awaiting telemetry | `idle` | `idle` |
| Model unavailable / API error | `critical` | `alert` |
| High token consumption / eval running | `warning` | `thinking` |
| Agent executing / incident workflow | `working` | `working` / `investigating` |
| System recovered / fix verified | `success` | `celebrating` / `excited` |
| Disconnected / no activity | `offline` | `sleeping` |

Decorative activity previews in the desktop companion **never** overwrite `CatState` (real Sentinel health).

## 6. Architecture Boundaries (Frontend & UI Only)

- **Protected (zero edits):** `apps/api/**`, `apps/worker/**`, `packages/**`, `services/**`, `integrations/**`, `migrations/**`, `infra/**`, `sdks/**`, `examples/**`, `.env*`, `tests/**`, `desktop/companion/client.py`.
- **Web App (`apps/web/`):** Next.js 15 + React 19 + Tailwind CSS + Recharts + Framer Motion (`motion`) + Three.js (`UniverseScene.tsx`, full DPR antialiased with clickable Lighthouse, Terminal, Spire, and Model Observatory + crisp Canvas2D fallback).
- **Desktop Companion (`desktop/companion/`):** Native Python PySide6 preserved — `SentinelCompanionWindow` (`companion_window.py`), `SentinelWorldWidget` (`world_widget.py`), upgraded `FloatingCatWidget` (`cat_widget.py`), `universe.py`, extended backwards-compatible `state_machine.py`, and preserved tray/event bridge in `main.py`.
