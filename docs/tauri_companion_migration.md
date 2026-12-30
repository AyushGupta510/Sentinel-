# Sentinel Desktop Companion — PySide6 to Tauri 2 Migration Guide

Tauri 2 + React + TypeScript + Framer Motion is the official desktop companion architecture at [`desktop/tauri-companion/`](../desktop/tauri-companion/). The existing Python AI backend (`apps/api/`, `apps/worker/`, `services/`, `packages/`), Next.js dashboard (`apps/web/`), and original sprite assets (`design/sprites/`) remain unchanged.

The legacy PySide6 companion (`desktop/companion/`) is **preserved intact during migration** and has not been deleted.

---

## 1. PySide6 → Tauri 2 Responsibility Mapping

| Legacy PySide6 module | Legacy responsibility | Tauri 2 + React + TypeScript replacement | Layer |
|---|---|---|---|
| `desktop/companion/main.py` | Bootstrap, `QSystemTrayIcon`, menu actions, lifecycle, `EventBridge`, single-client wiring | `src-tauri/src/lib.rs` (native tray, menu events, window lifecycle) + `src/App.tsx` (event wiring, single client, dynamic resize) | Rust + React |
| `desktop/companion/client.py` | `GET /api/v1/desktop/state`, `WS /ws/notifications?token=…`, backoff reconnect, JSON/pong guards, token redaction | `src/lib/desktopClient.ts` (`fetch` + `WebSocket`, exponential backoff `1s → 30s`, `401` handling, `ping`/`pong` filter) | TypeScript |
| `desktop/companion/state_machine.py` | `CatState`, `CatActivity`, `InteractionState`, `quiet_mode`, event filters, preview isolation | `src/lib/stateMachine.ts` (1:1 orthogonal state contract) | TypeScript |
| `desktop/companion/animation_controller.py` | Priority-ordered expressions (idle breathing/blink/look-around, walking on drag, thinking, working, alert, celebrating, sleeping, disconnected `sad`) | `src/lib/animationController.ts` | TypeScript |
| `desktop/companion/notification_controller.py` | Speech-bubble queue, deduplication, severity priority, persistent critical alerts, quiet mode, bounded history | `src/lib/notificationController.ts` | TypeScript |
| `desktop/companion/settings.py` | Atomic JSON persistence (`~/.config/sentinel/companion.json`, no secrets) | `src-tauri/src/lib.rs` (`load_settings` / `save_settings`) + `src/lib/settings.ts` (same schema) | Rust + TypeScript |
| `desktop/companion/sprite_renderer.py` | Nearest-neighbor 13-frame sheet loading, `flip_x`, exact integer scaling | `src/components/CompanionSprite.tsx` + `.pixelated` CSS (`image-rendering: pixelated`) | React + CSS |
| `desktop/companion/cat_widget.py` | Frameless translucent draggable always-on-top character | `src-tauri/tauri.conf.json` + `src/components/CompanionSprite.tsx` + native `startDragging()` | Rust + React |
| `desktop/companion/speech_bubble.py` | Pixel-inspired speech bubble with pointer, fade animation, queue badge, critical Acknowledge | `src/components/SpeechBubble.tsx` (`framer-motion` `AnimatePresence`) | React |
| `desktop/companion/interaction_panel.py` | Compact floating panel (`Ask Sentinel`, `Notifications`, quick status, quick actions) | `src/components/InteractionPanel.tsx` + `src/lib/groundedAnswers.ts` | React + TypeScript |
| `desktop/companion/companion_window.py` (`SettingsDialog`) | Character selector, scale, quiet mode, always-on-top, reduced motion, event filters | `src/components/SettingsView.tsx` (inline inside compact panel — no large separate window) | React |
| `desktop/companion/companion_window.py` / `world_widget.py` (full Universe canvas) | Optional standalone moonlit world scene | Intentionally **not** recreated inside the floating companion; remains in `apps/web/` (`UniverseScene`) and legacy `desktop/companion/` | Kept out of floating app |
| `desktop/companion/universe.py` | Palette, 5 astronaut cat specs, 13 poses, `POSE_INDEX` | `src/lib/universe.ts` | TypeScript |

---

## 2. Linux X11 vs Wayland Compatibility (Ubuntu GNOME)

| Capability | Ubuntu X11 / XWayland (`GDK_BACKEND=x11`) | Native Wayland (`wayland-0`) | Mitigation / Behaviour |
|---|---|---|---|
| Frameless & transparent window | Supported | Supported (GTK3 + WebKitGTK 4.1) | `decorations: false`, `transparent: true`, `shadow: false`, `background: transparent`. |
| Native window dragging | Supported | Supported (`xdg_toplevel_move`) | `getCurrentWindow().startDragging()` triggered after `5 px` pointer drag threshold. |
| System tray icon & menu | Supported | Supported via `libayatana-appindicator3` | Built into Tauri 2 `tray-icon` feature; Ubuntu GNOME AppIndicator extension displays menu. |
| Arbitrary `setPosition` / saved coordinates | Supported | **Ignored by Mutter (`xdg-shell`)** | `restore_companion_position` & bottom-right anchor resize guard on `is_wayland` and document the limit inline in Settings. |
| Strict `always_on_top` | Supported (`_NET_WM_STATE_ABOVE`) | **Hint only on Mutter** | Native hint is always sent; users needing strict pin on Ubuntu GNOME can run `GDK_BACKEND=x11 ./sentinel-tauri-companion`. |
| Avoiding invisible click-blocking areas | Dynamic tight window resize | Dynamic tight window resize | Window resizes tightly between cat-only (`168×164`), cat+bubble (`324×306`), and cat+panel (`516×474`). |
| Multi-monitor clamping | Supported via `available_monitors()` | Supported for monitor enumeration; global placement compositor-controlled | Clamped before `set_position` on X11/macOS/Windows. |

### Optional Linux Environment Flags
- Strict always-on-top & saved pixel coordinates on Ubuntu GNOME Wayland: `GDK_BACKEND=x11`
- If a specific GPU driver shows WebKitGTK surface flicker/black frames: `WEBKIT_DISABLE_DMABUF_RENDERER=1`

---

## 3. Running the Tauri Companion

```bash
cd desktop/tauri-companion
npm install
npm test          # Vitest unit tests
npm run build     # TypeScript check + Vite production bundle

# Launch against Sentinel API (defaults: :8000 API, :3000 dashboard)
export SENTINEL_API_URL="http://localhost:8000"
export SENTINEL_PUBLIC_WEB_URL="http://localhost:3000"
export SENTINEL_DEVICE_TOKEN="cat_..."
npm run tauri:dev
```

For production bundle:

```bash
cd desktop/tauri-companion
npm run tauri:build
```

---

## 4. Safe Retirement Checklist for PySide6 (`desktop/companion/`)

Do **not** delete `desktop/companion/` until every item below passes on the target Ubuntu session:

1. Verify `sentinel-tauri-companion` launches transparently without borders or dashboard window under both Wayland and `GDK_BACKEND=x11`.
2. Verify tray icon, `Show`, `Hide`, `Quiet Mode`, `Always on Top`, `Open Sentinel Dashboard`, `Settings…`, and `Quit Sentinel` all behave correctly on Ubuntu GNOME.
3. Pair a real desktop token via `POST /api/v1/desktop/pair` (web Settings page) and verify live `GET /api/v1/desktop/state` + `WS /ws/notifications` events render speech bubbles and trigger animations (including persistent `CRITICAL` alerts and disconnect/reconnect recovery).
4. Verify position persistence after restart under X11/XWayland.
5. Verify `npm test`, `npm run build`, and `cargo check` / `tauri build` pass in CI.
6. Migrate or remove PySide6-only unit tests in `tests/unit/test_core_engines.py` (line referencing `desktop.companion.state_machine`) and `tests/unit/test_desktop_companion.py` / `tests/unit/test_phase2_companion.py`, update `Makefile` `desktop` target to run Tauri, and remove the `desktop` (`PySide6>=6.8.0`) optional dependency from `pyproject.toml`.
7. Only then remove `desktop/companion/` — leaving `apps/api/`, `apps/worker/`, `packages/`, `services/`, `integrations/`, `apps/web/`, and `design/` completely untouched.
