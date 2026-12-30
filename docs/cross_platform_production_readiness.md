# Cross-Platform Production Readiness Guide

This document describes the unified two-client Sentinel architecture (Web + Desktop), pairing and security guarantees, settings ownership, shared notification lifecycle, honest OS and browser compatibility boundaries, packaging instructions, and the safe retirement criteria for the legacy PySide6 desktop companion.

---

## 1. Two-Client Unified Architecture

Both clients connect to the same FastAPI backend, database models, LangGraph investigation records, and `NotificationHub`. Neither client embeds duplicate business logic or mock AI responses.

```mermaid
flowchart LR
  Web["Sentinel Web (apps/web, Next.js 15)"]
  Desktop["Sentinel Desktop (desktop/tauri-companion, Tauri 2 + React + TS)"]
  API["FastAPI Backend (apps/api)"]
  Hub["NotificationHub (services/notifications/hub.py)"]
  DB["SQLite / PostgreSQL (packages/core/models.py)"]
  AI["LangGraph / Evidence (services/investigator)"]

  Web -->|"JWT REST + WS /ws/notifications"| API
  Desktop -->|"Device Token REST + WS /ws/notifications"| API
  API --> Hub
  API --> DB
  API --> AI
  Hub -->|"Shared events, notification_ack, device_updated"| Web
  Hub -->|"Shared events, notification_ack, device_updated"| Desktop
```

### Key Architectural Properties

- **Single source of truth**: Operational health (`cat_state`), open incidents, project status, notifications, acknowledgements, and device preferences originate from `apps/api/` and `packages/core/models.py`.
- **No desktop code in the web app**: `apps/web/` contains zero Tauri or native desktop imports.
- **Grounded desktop assistant**: `GET /api/v1/desktop/summary` and `POST /api/v1/desktop/ask` return responses derived strictly from live DB state and existing `InvestigationRun`, `VerificationRecord`, and `ModelRecommendation` records, tagged with `source` (`sentinel_live_state`, `existing_investigation`, or `dashboard_redirect`). When unpaired or offline, the desktop falls back to local state summary without fabricating LLM output.
- **Known multi-process limitation**: `apps/worker/main.py` runs in a separate process from the API's in-process `NotificationHub`. Worker-created incidents do not currently push live WebSocket events until a shared pub/sub broker (e.g., Redis Pub/Sub) bridges worker events to the API process.
- **Legacy companion status**: `desktop/companion/` (PySide6) remains intact as a fallback reference during migration. See [Section 7](#7-pyside6-desktopcompanion-safe-retirement-criteria).

---

## 2. Web-to-Desktop Pairing Flow & Security Guarantees

Normal users pair the desktop companion with a short-lived code generated in the web dashboard—no manual environment variables are required.

```mermaid
sequenceDiagram
  participant User
  participant Web as Sentinel Web (JWT)
  participant API as FastAPI Backend
  participant Desktop as Sentinel Desktop (Tauri 2)
  participant Store as OS Credential Store

  User->>Web: Settings -> Desktop Companion -> Pair New Desktop
  Web->>API: POST /api/v1/desktop/pair/start (JWT)
  API-->>Web: 201 { pairing_code: "SNT-XXXX-XXXX", expires_at, ... }
  Note over API: Stored as SHA-256 hash in DesktopPairingSession (10 min TTL, single-use)
  User->>Desktop: Enter API URL + SNT-XXXX-XXXX
  Desktop->>API: POST /api/v1/desktop/pair/claim { pairing_code, device_name, platform }
  API-->>Desktop: 201 { device_id, pairing_token: "cat_...", enabled, paused, event_filters, expires_at, ... }
  Desktop->>Store: store_device_token(pairing_token)
  Desktop->>Desktop: Clear pairing code from UI state & connect WS immediately
```

### Security Guarantees

| Control | Implementation |
|---|---|
| **Short-lived, single-use pairing codes** | `POST /api/v1/desktop/pair/start` generates `SNT-XXXX-XXXX` with a 10-minute TTL, stored only as a SHA-256 hash in `DesktopPairingSession`. Expired, already-used, or invalid codes are rejected (`400`/`401`). |
| **Hashed device tokens** | `pairing_token` (`cat_...`) is returned once at claim time. Only the SHA-256 hash is persisted in `DesktopDevice`. List endpoints (`GET /api/v1/desktop/devices`) never return raw tokens. |
| **OS-native credential storage** | Rust commands (`store_device_token`, `load_device_token`, `clear_device_token` in `desktop/tauri-companion/src-tauri/src/lib.rs`) store tokens in: Linux `secret-tool` (libsecret) with fallback to `~/.config/sentinel/.device_credential` (`0600` permissions); macOS Keychain (`security` CLI, service `ai.sentinel.companion`); Windows DPAPI encrypted blob (`%APPDATA%\sentinel\.device_credential.dpapi`). |
| **No tokens in `companion.json` or `localStorage`** | `companion.json` stores only non-secret UI/display preferences. The React frontend never persists `pairing_token` in `localStorage` or `sessionStorage`. |
| **Token expiry & revocation** | `token_expires_at`, `revoked_at`, and `enabled` are enforced on every REST call (`401`) and WebSocket handshake (`4401`). Deleting a device (`DELETE /api/v1/desktop/devices/{id}`) or disabling it (`PATCH` with `enabled: false`) disconnects live sockets immediately via `hub.disconnect_device(device_id)`. |
| **No secret leakage in logs or UI** | Tokens are redacted from Rust error strings and `Debug` output; pairing codes are cleared from React state immediately after claim. |
| **External URL & process safety** | `open_external` validates strictly `http://` and `https://` prefixes and reaps child processes cleanly (avoiding Linux zombies). |
| **Minimal Tauri capabilities & CSP** | `capabilities/default.json` scopes permissions strictly to window `"companion"`; `tauri.conf.json` sets an explicit Content Security Policy (`default-src 'self'`, `connect-src 'self' http: https: ws: wss:`). |
| **Developer & legacy compatibility** | `SENTINEL_DEVICE_TOKEN` remains supported for local dev overrides. Legacy `POST /api/v1/desktop/pair` remains available under an optional advanced section in web Settings. |

> [!WARNING]
> **Transport security caveat**: `WS /ws/notifications?token=<device_token>` authenticates via query string to match the existing browser and desktop WebSocket contract. Production deployments **must** enforce HTTPS/WSS TLS termination and configure reverse proxies to redact query parameters from access logs.

---

## 3. Settings Ownership Table

Clear ownership prevents split-brain state and PATCH/WebSocket echo loops.

| Setting | Owner | Storage | Synced over WS / REST | Notes |
|---|---|---|---|---|
| `device_name` | Server (account/device) | `DesktopDevice` | `GET`/`PATCH /api/v1/desktop/devices/{id}` | Displayed in web Connected Devices list and desktop state. |
| `platform` | Server (device metadata) | `DesktopDevice` | Set on `pair/claim` | `linux`, `windows`, `macos`, etc. |
| `enabled` | Server (account/device) | `DesktopDevice` | `PATCH /api/v1/desktop/devices/{id}` → `device_updated` | Disabling disconnects live desktop WS immediately. |
| `paused` | Server (account/device) | `DesktopDevice` | `PATCH /api/v1/desktop/devices/{id}` & `PATCH /api/v1/desktop/me` → `device_updated` | Pauses alert delivery for this device on both server and client. |
| `event_filters` | Server (account/device) | `DesktopDevice` | `PATCH /api/v1/desktop/devices/{id}` & `PATCH /api/v1/desktop/me` → `device_updated` | Allowed categories: `incident`, `cost`, `approval`, `verification`. Empty array suppresses notifications on both sides. |
| `online`, `last_seen_at` | Server (presence) | In-memory `NotificationHub` + DB | `GET /api/v1/desktop/devices` | Derived from active WS sockets; not client-writable. |
| `expires_at`, `revoked_at` | Server (security) | `DesktopDevice` | Read-only in API responses | Managed on pairing and revocation. |
| `pos_x`, `pos_y` | Local device only | `~/.config/sentinel/companion.json` | Never synced | Physical window coordinates; ignored on Wayland Mutter. |
| `sprite_scale` | Local device only | `~/.config/sentinel/companion.json` | Never synced | Clamped integer scale (`2`–`6`). |
| `active_character` | Local device only | `~/.config/sentinel/companion.json` | Never synced | One of `sentinel`, `nova`, `pixel`, `luna`, `byte`. |
| `quiet_mode`, `allow_critical_in_quiet` | Local device only | `~/.config/sentinel/companion.json` | Never synced | Local speech-bubble suppression; does not mutate server `paused`. |
| `reduced_motion` | Local device only | `~/.config/sentinel/companion.json` | Never synced | Drives Framer Motion `<MotionConfig reducedMotion>`. |
| `always_on_top` | Local device only | `~/.config/sentinel/companion.json` | Never synced | Native pin hint (strict on X11/Windows/macOS; hint on Wayland). |
| `bubble_duration_ms`, `warning_duration_ms` | Local device only | `~/.config/sentinel/companion.json` | Never synced | Auto-dismiss timers for non-critical bubbles. |
| `pairing_token` (`cat_...`) | Local secret | OS credential store | Never returned in lists | Stored via `store_device_token`; never in `companion.json`. |

**Echo-loop prevention**: When the desktop receives `state` or `device_updated` from the server, it updates local UI state with a `fromServer` guard so it never sends a redundant `PATCH /api/v1/desktop/me`.

---

## 4. Shared Notification Lifecycle & Acknowledgement Sync

1. **Creation & persistence**: API endpoints (`POST /api/v1/ingest/events`, investigation completion, approval execution) persist a `Notification` row (with `acknowledged_at = null`, `acknowledged_by_type = null`) and invoke `NotificationHub.broadcast()`.
2. **Scoped dispatch**:
   - Web clients (`JWT`) receive notifications scoped to their authorized `org_id`.
   - Desktop clients (`device_token`) receive notifications scoped to `dev.org_id` only when `enabled === true`, `paused === false`, and the event category matches `event_filters` (explicit empty `[]` suppresses all category alerts).
3. **Separate REST vs WebSocket status**: The desktop client tracks `apiReachable` separately from `wsConnected` and reports connected strictly on `socket.onopen` (preventing status flicker when REST succeeds but WS fails). Both clients reconnect with exponential backoff (`1s → 30s`), filter `ping`/`pong`, and clean up sockets on unmount/logout. On `401`/`4401`, desktop stops aggressive retries and prompts re-pairing.
4. **Historical recovery without duplication**:
   - **Web**: Loads `GET /api/v1/notifications?limit=50` on mount and merges incoming WS `notification` events.
   - **Desktop**: Loads `GET /api/v1/desktop/notifications?limit=30&offset=0` on connect and every reconnect, deduplicating against live WS items by notification ID.
5. **Cross-client acknowledgement sync**:
   - **From Desktop**: `POST /api/v1/desktop/notifications/{id}/acknowledge` records `acknowledged_at` and `acknowledged_by_type: "desktop"`, then broadcasts `{ type: "notification_ack", id, acknowledged_at, acknowledged_by_type: "desktop" }`.
   - **From Web**: `POST /api/v1/notifications/{id}/acknowledge` records `acknowledged_at` and `acknowledged_by_type: "user"`, then broadcasts `{ type: "notification_ack", id, acknowledged_at, acknowledged_by_type: "user" }`.
   - **Effect**: Both endpoints are idempotent (`already_acknowledged`). Receiving clients immediately dismiss any active speech bubble and mark the item acknowledged in notification history.
6. **Critical alert visibility & native fallback**:
   - While the desktop `InteractionPanel` is open, unacknowledged critical alerts remain pinned at the top of the panel with **Acknowledge** and **Open** actions.
   - Desktop exposes `send_native_notification(title, body, critical)` (`notify-send` on Linux, `osascript` on macOS, PowerShell toast on Windows) as a graceful no-op fallback if OS tooling is unavailable.

---

## 5. OS Compatibility Matrix & Packaging Commands

Headless CI validates **compilation, unit tests, and installer bundling only**—not live GUI windowing, transparency, tray icons, or OS keyring prompts. Statuses below distinguish CI build targets from manual live-session checks.

| OS / Session | CI Build Target | Expected Live Window / Tray Behaviour | Known Limitations & Mitigations | Live GUI Runtime Verified? |
|---|---|---|---|---|
| **Windows 10 / 11** | `windows-latest` (`nsis`, `msi`) | WebView2 frameless translucent window, `always_on_top`, saved coordinates, system tray, DPAPI credential storage, PowerShell toast fallback | Requires WebView2 runtime (built into Windows 11 and most updated Windows 10 systems). Unsigned installers trigger SmartScreen warnings until Authenticode signing is configured. | **Not yet run on Windows** |
| **Ubuntu GNOME (Wayland)** | `ubuntu-latest` (`appimage`, `deb`) | GTK3 + WebKitGTK 4.1 transparent window, `xdg_toplevel_move` dragging, tray via `libayatana-appindicator3`, `secret-tool` (libsecret) + `0600` fallback | Mutter ignores arbitrary `setPosition` on Wayland (`xdg-shell`) and treats `always_on_top` as a hint only. For strict pin and saved position, launch with `GDK_BACKEND=x11`. For GPU flicker, try `WEBKIT_DISABLE_DMABUF_RENDERER=1`. | **Pending live check** |
| **Ubuntu GNOME (X11 / XWayland)** | `ubuntu-latest` (`appimage`, `deb`) | Full `setPosition`, strict `_NET_WM_STATE_ABOVE` `always_on_top`, tray via AppIndicator, mixed-DPI clamping | Requires `libayatana-appindicator3` and GNOME AppIndicator shell extension enabled if hidden. | **Pending live check** |
| **Other Linux (KDE Plasma, Sway, etc.)** | `ubuntu-latest` (`appimage`, `deb`) | Transparent window and tray vary by compositor and XDG portal support | Dynamic Wayland/compositor behavior differs (e.g., KDE Wayland supports more hints than Mutter; tiling WMs may force borders/floating rules). `.AppImage` requires FUSE 2 or `APPIMAGE_EXTRACT_AND_RUN=1`. | **Not yet tested** |
| **macOS (Intel & Apple Silicon)** | `macos-latest` (`app`, `dmg`) | WKWebView frameless transparent window, menu bar tray icon, Keychain (`security` CLI), `osascript` notification fallback | `src-tauri/icons/` currently contains PNG and `.ico` assets (no `.icns` yet)—generate `.icns` via `npx tauri icon` for complete bundle icon styling. Public distribution requires Apple Developer ID signing + notarization to avoid Gatekeeper blocks. | **Not yet run on macOS** |

### Multi-Monitor & Resize Positioning Rules

- `restore_companion_position` uses `PhysicalPosition` consistently (without dividing physical monitor coordinates by `scale_factor()`), handling mixed-DPI monitors, negative origins, non-zero origins, and disconnected monitors via `clamp_position_to_monitors`.
- Programmatic anchor resizes (`resize_companion_window`) set an atomic guard so resize-induced `onMoved` events never overwrite the user's saved collapsed position.

### Packaging Commands

#### Linux (`.deb` + `.AppImage`)

```bash
sudo apt-get update && sudo apt-get install -y \
  libwebkit2gtk-4.1-dev \
  libgtk-3-dev \
  libayatana-appindicator3-dev \
  librsvg2-dev \
  libssl-dev \
  pkg-config \
  patchelf \
  file

cd desktop/tauri-companion
npm ci
npm test
npm run build
APPIMAGE_EXTRACT_AND_RUN=1 npx tauri build --bundles appimage,deb
```

Outputs:
- `desktop/tauri-companion/src-tauri/target/release/bundle/appimage/*.AppImage`
- `desktop/tauri-companion/src-tauri/target/release/bundle/deb/*.deb`

#### Windows (NSIS + MSI)

Prerequisites: Rust stable (MSVC toolchain), Node 22+, WebView2 runtime, Visual Studio Build Tools (C++ workload).

```powershell
cd desktop/tauri-companion
npm ci
npm test
npm run build
npx tauri build --bundles nsis,msi
```

Outputs:
- `desktop/tauri-companion/src-tauri/target/release/bundle/nsis/*.exe`
- `desktop/tauri-companion/src-tauri/target/release/bundle/msi/*.msi`

#### macOS (`.app` + `.dmg`)

Prerequisites: Rust stable, Node 22+, Xcode Command Line Tools.

```bash
cd desktop/tauri-companion
npm ci
npm test
npm run build
npx tauri build --bundles app,dmg
```

Outputs:
- `desktop/tauri-companion/src-tauri/target/release/bundle/macos/*.app`
- `desktop/tauri-companion/src-tauri/target/release/bundle/dmg/*.dmg`

---

## 6. Browser Compatibility Notes (`apps/web`)

| Browser | Status / Notes |
|---|---|
| **Chrome / Chromium (desktop & Android)** | Full dashboard, WebSocket live sync with `1s → 30s` backoff, feature-detected Browser Notification API when permission granted. |
| **Microsoft Edge** | Same Chromium engine support as Chrome; responsive layout and live sync supported. |
| **Firefox (desktop & Android)** | Full dashboard and WebSocket sync; Browser Notification API requires explicit user gesture/permission and behaves according to Firefox privacy settings. |
| **Safari (macOS)** | Full dashboard and WebSocket sync; Notification API strictly feature-detected (`typeof window !== "undefined" && "Notification" in window`) so denied/unavailable states never throw. |
| **Mobile browsers (iOS Safari / Android Chrome)** | Responsive mobile drawer, header, Settings device cards, and NotificationCenter without horizontal overflow. On iOS Safari, web notifications require Add to Home Screen (standalone Web App) and background push is not provided by in-page WebSockets. |

Additional web resilience notes:
- Expired JWT `401` responses in `apiFetch` clear stale auth state gracefully and surface clear errors.
- Logout tears down the active WebSocket connection and clears stored auth tokens.

---

## 7. PySide6 (`desktop/companion/`) Safe Retirement Criteria

> [!IMPORTANT]
> Do **not** delete `desktop/companion/` until all applicable criteria below are verified on live systems.

1. **GitHub Actions CI green across jobs**: `backend`, `web`, `tauri-frontend`, and `tauri-native` (`ubuntu-latest`, `windows-latest`, `macos-latest`) pass cleanly, confirming native bundling works on every target OS.
2. **Live Ubuntu runtime check (Wayland & `GDK_BACKEND=x11`)**: Confirm transparent frameless launch, drag behavior, system tray menu actions (`Show`, `Hide`, `Quiet Mode`, `Always on Top`, `Open Sentinel Dashboard`, `Settings…`, `Quit Sentinel`), position persistence under X11, and OS keyring / `0600` credential file storage.
3. **End-to-end live pairing & sync check**: Pair a real device from `apps/web` (`POST /api/v1/desktop/pair/start` → `pair/claim`), verify `Online` badge, receive a live alert on both Web and Desktop, acknowledge from Desktop and verify Web updates live (and vice versa), disconnect/reconnect without duplicate alerts, test `paused`/`event_filters` sync, revoke device and confirm WS disconnects (`4401`), and verify `/desktop/summary` + `/desktop/ask` return grounded data.
4. **Target OS sign-off**: Run live GUI checks on Windows 10/11 and macOS (or formally document any deferred OS before release), and resolve distribution prerequisites (macOS `.icns` icon asset, Authenticode / Developer ID code signing & notarization).
5. **Test & build cleanup (only after items 1–4 pass)**:
   - Migrate or remove PySide6-only references in `tests/unit/test_core_engines.py`, `tests/unit/test_desktop_companion.py`, and `tests/unit/test_phase2_companion.py`.
   - Update `Makefile` `desktop` target to launch Tauri (`desktop/tauri-companion`).
   - Remove the `desktop` (`PySide6>=6.8.0`) optional extra from `pyproject.toml`.
   - Delete `desktop/companion/`, leaving `apps/api/`, `apps/worker/`, `packages/`, `services/`, `integrations/`, `apps/web/`, and `design/` intact.

---

## 8. CI vs Live Verification Boundaries

| Check Type | Verified Automatically in `.github/workflows/ci.yml` | Requires Manual / Live OS Session |
|---|---|---|
| Python lint (`ruff`) & tests (`pytest -v`) | Yes (`backend`) | — |
| Next.js production build & TS check | Yes (`web`) | Mobile viewport feel, Safari/Firefox notification permission prompts |
| Tauri React/TS tests (`vitest`) & Vite build | Yes (`tauri-frontend`) | — |
| Rust unit tests (`cargo test`) & native installer builds (`.AppImage`, `.deb`, NSIS, MSI, `.app`, `.dmg`) | Yes (`tauri-native`) | Transparency, borders, drag smoothness, Wayland vs X11 placement, mixed-DPI dragging, tray menu rendering, OS keyring prompts, native toast delivery, SmartScreen/Gatekeeper signing UX |
