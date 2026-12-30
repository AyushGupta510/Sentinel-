# Sentinel Desktop Companion Architecture

Reconciled architecture reference for the PySide6 desktop companion (`desktop/companion/`).

## 1. Module Responsibilities

| Layer | Module | Responsibility |
|---|---|---|
| Application bootstrap | `desktop/companion/main.py` | Launches `QApplication`, initializes shared `CatStateMachine` and `SpriteRenderer`, creates `FloatingCatWidget`, lazy-initializes `SentinelCompanionWindow`, manages `QSystemTrayIcon`, shared context menu, thread-safe `EventBridge`, and graceful shutdown. |
| Communication | `desktop/companion/client.py` | Connects exclusively to Sentinel backend APIs (`GET /api/v1/desktop/state`, `WS /ws/notifications?token=<device_token>`), safely builds/encodes WS URLs, redacts token from `repr`, handles JSON validation, filters `ping`/`pong`, and reconnects with exponential backoff (1s → 30s) and interruptible shutdown. |
| State management | `desktop/companion/state_machine.py` | Pure stdlib canonical state contract separating operational health (`CatState`), 13-pose character animation (`CatActivity`), and user interaction (`InteractionState`). Handles notification category filtering, pause/resume, decorative preview isolation, and shared pose cycling (`resolve_animation_pose`). |
| Universe metadata | `desktop/companion/universe.py` | Pure stdlib loader for `design/sentinel_universe.json` with fallbacks, character resolution (`resolve_character_id`), `FRAME_COUNT` (13), `POSE_ORDER`, `POSE_INDEX`, and sprite path helpers. |
| Character rendering | `desktop/companion/sprite_renderer.py` | Single PySide6 sprite sheet and portrait cache enforcing nearest-neighbor scaling (`SmoothPixmapTransform=False`, `Qt.TransformationMode.FastTransformation`), alpha transparency, and 13-frame divisibility validation. |
| Floating companion | `desktop/companion/cat_widget.py` | Frameless, translucent, draggable, toggleable always-on-top `FloatingCatWidget` rendering the active astronaut cat sprite at native `128×128` (4× of `32×32`) plus a real operational health dot and optional right-click menu. |
| Universe window & settings | `desktop/companion/companion_window.py` | `SentinelCompanionWindow` (full moonlit Sentinel Universe view, telemetry, quick actions, activity preview chips) and `SettingsDialog` (character choice, pause, reduced motion, notification category filters), sharing the same `CatStateMachine` and `SpriteRenderer`. |
| World canvas | `desktop/companion/world_widget.py` | Interactive `SentinelWorldWidget` scene using the shared `SpriteRenderer` at exact integer multiples of `32` (`128×128` primary cat, `64×64` platform cats) with clickable hotspots and particles. |

## 2. Startup Sequence

1. `main.py` reads `SENTINEL_API_URL`, `SENTINEL_PUBLIC_WEB_URL`, and `SENTINEL_DEVICE_TOKEN`.
2. Creates `QApplication` (`setQuitOnLastWindowClosed(False)`).
3. Instantiates a single `CatStateMachine` (`CatState.IDLE` when unpaired, `CatState.OFFLINE` when a device token is configured until connected) and a single `SpriteRenderer`.
4. Instantiates `FloatingCatWidget` and attaches the shared `QMenu` (also attached to `QSystemTrayIcon`).
5. Shows `FloatingCatWidget` and `QSystemTrayIcon`. `SentinelCompanionWindow` is instantiated lazily when the user selects **Open Companion World** and returns to the floating cat via **Mini-Cat**.
6. Connects `EventBridge` Qt signals (`event_received`, `connection_changed`) so background client callbacks marshal safely onto the Qt main thread.
7. If `SENTINEL_DEVICE_TOKEN` is set, starts `SentinelDesktopClient`. On exit, calls `client.stop()`.

## 3. State-Management Contract

Three orthogonal enums prevent conflating health, animation, and UI state:

- **Operational state (`CatState` / `OperationalState`)**: `idle`, `working`, `healthy`, `warning`, `critical`, `success`, `offline` (exact match to `services/notifications/hub.py:VALID_CAT_STATES`).
- **Animation state (`CatActivity`)**: `idle`, `blink`, `walking`, `happy`, `thinking`, `sleeping`, `running`, `excited`, `sad`, `alert`, `working`, `investigating`, `celebrating` (1:1 match to `universe.POSE_ORDER`).
- **Interaction state (`InteractionState`)**: `normal`, `dragging`, `interacting`, `paused` (computed cleanly from `_dragging`, `paused`, and `_interacting`, so dragging while paused keeps notifications muted).

Default operational-to-animation mapping (`STATE_TO_ACTIVITY`):

| `CatState` | Default `CatActivity` |
|---|---|
| `healthy` | `happy` |
| `idle` | `idle` |
| `working` | `working` (`investigating` when event category is `investigation`/`agent_executing`) |
| `warning` | `thinking` |
| `critical` | `alert` |
| `success` | `celebrating` |
| `offline` | `sleeping` |

Invariants:
- `pet()`, `feed_treat()`, `play()`, `toggle_sleep()`, and `set_activity(...)` modify only `preview_activity` / interaction state — never `CatState`.
- `ping`, `pong`, `preview`, `decorative`, and `source in {"preview", "simulated", "decorative"}` events are ignored and never overwrite `CatState`.
- `connected` handshakes never clobber an already-known authoritative state.
- `state` sync events update `CatState`, `open_incidents`, and `projects` silently without firing tray popups.
- Urgent `notification` / `state` transitions (`critical`, `warning`) clear any stale `preview_activity` so real incidents are immediately visible.
- Empty `event_filters` (`set()`) suppresses notifications on both backend (`NotificationHub`) and desktop client (`CatStateMachine`).

## 4. Backend & Notification Flow

1. **Pairing (web dashboard / API)**: `POST /api/v1/desktop/pair` (user JWT) creates a `DesktopDevice` storing only the SHA-256 hash of `cat_<token>` and returns `pairing_token` once for `SENTINEL_DEVICE_TOKEN`.
2. **State sync**: On start and reconnect, `SentinelDesktopClient.fetch_state()` calls `GET /api/v1/desktop/state` with `X-Sentinel-Device-Token`. The backend computes real health via `_compute_org_health(db, org_id)` and returns `cat_state`, `open_incidents`, `projects`, `paused`, `event_filters`, `dashboard_url`, and `updated_at`.
3. **Real-time push**: Client connects to `WS /ws/notifications?token=<device_token>`. On connect, backend sends `{"type": "connected", "org_id", "cat_state", "open_incidents"}` using the same `_compute_org_health()` helper.
4. **Notification dispatch**: API routers (`ingest.py`, `observability.py`) call `create_notification()` + `hub.broadcast()`. `NotificationHub` enforces `enabled`, `paused`, and `event_filters` (including explicit empty `[]`). Abnormal WS disconnects clean up via `finally: await hub.disconnect(...)`.
5. **Reconnection**: On disconnect or HTTP error, client marks connection offline (`CatState.OFFLINE`) and retries with exponential backoff (1s → 30s), waking immediately on `stop()`.

## 5. Character Rendering

All desktop character visuals use the original transparent sprite sheets generated by `design/generate_assets.py` into `desktop/companion/assets/sprites/` (byte-identical to `design/sprites/` and `apps/web/public/sprites/`).

- Default identity: `sentinel` (*Sentinel — The Guardian*).
- Extensible across all five characters (`sentinel`, `nova`, `pixel`, `luna`, `byte`).
- Sheet geometry: `1664×128` RGBA (`13` horizontal frames of `128×128`, 4× nearest-neighbor scale of `32×32`).
- Portrait geometry: `192×192` RGBA (6× nearest-neighbor scale of `32×32`).
- Scaling rule: `SpriteRenderer.draw_pose()` disables `SmoothPixmapTransform` and `Antialiasing`; widgets draw at exact integer multiples of `32` (`128×128` primary cat, `64×64` platform cats and panel avatar).

## 6. Known Limitations

- `GET /api/v1/notifications` still requires a user JWT (`get_current_user`), not a desktop device token; live desktop delivery uses `WS /ws/notifications` and current state uses `GET /api/v1/desktop/state`.
- `apps/worker/main.py` runs in a separate process from the API's in-process `NotificationHub`, so background worker-created incidents/anomalies do not broadcast live WebSocket notifications today.
- `ingest_litellm` and `otlp_traces` endpoints do not currently emit `Notification` rows when thresholds are crossed (only `POST /api/v1/ingest/events`, investigation completion, and approval execution do).
- Device preference updates via `PATCH /api/v1/desktop/devices/{id}` take effect on the server immediately for new WS connections, not dynamically pushed into already-open WS sockets.
- `WS /ws/notifications` authenticates via `?token=...` query param (matching the existing browser/desktop contract); `SentinelDesktopClient` never logs or displays the token, and `client.device_token` is masked in `repr()`.
- Wayland compositors may restrict `WindowStaysOnTopHint` and programmatic window positioning compared to X11.
- Legacy unused web components `AstronautCat.tsx` and `SentinelGuardian.tsx` remain untouched per the constraint not to modify the Next.js web dashboard.
