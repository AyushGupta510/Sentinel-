import { KeyRound, LogOut } from "lucide-react";
import { type CompanionSettings, MAX_SPRITE_SCALE, MIN_SPRITE_SCALE } from "../lib/settings";
import { CAT_LIST, type CatId } from "../lib/universe";

const ALL_CATEGORIES = ["incident", "cost", "approval", "verification"] as const;

interface SettingsViewProps {
  settings: CompanionSettings;
  paired: boolean;
  devicePaused: boolean;
  deviceName: string;
  authError: string | null;
  apiUrl: string;
  dashboardUrl: string;
  sessionType: string;
  isWayland: boolean;
  onChange: (next: CompanionSettings) => void;
  onTogglePaused: (paused: boolean) => void;
  onStartRepair: () => void;
  onSignOut: () => void;
}

export function SettingsView({
  settings,
  paired,
  devicePaused,
  deviceName,
  authError,
  apiUrl,
  dashboardUrl,
  sessionType,
  isWayland,
  onChange,
  onTogglePaused,
  onStartRepair,
  onSignOut,
}: SettingsViewProps) {
  const toggleFilter = (cat: string) => {
    const exists = settings.event_filters.includes(cat);
    const next = exists
      ? settings.event_filters.filter((c) => c !== cat)
      : [...settings.event_filters, cat].sort();
    onChange({ ...settings, event_filters: next });
  };

  const pairingStatusLabel = authError
    ? "RE-PAIR REQUIRED"
    : paired
      ? "PAIRED"
      : "UNPAIRED";

  return (
    <div className="scroll-area">
      <div className="settings-group">
        <span className="settings-label">Device Pairing</span>
        <div className="pairing-status-row">
          <span
            className={`pairing-badge ${authError ? "warn" : paired ? "ok" : "idle"}`}
          >
            {pairingStatusLabel}
          </span>
          {deviceName && paired && (
            <span className="pairing-device-name" title={deviceName}>
              {deviceName}
            </span>
          )}
        </div>
        <div className="chip-row">
          {paired && !authError ? (
            <>
              <button type="button" className="su-btn" onClick={onStartRepair}>
                <KeyRound size={11} /> Re-pair
              </button>
              <button type="button" className="su-btn danger" onClick={onSignOut}>
                <LogOut size={11} /> Sign out device
              </button>
            </>
          ) : (
            <button type="button" className="su-btn primary" onClick={onStartRepair}>
              <KeyRound size={11} /> Pair with code
            </button>
          )}
        </div>
      </div>

      <div className="settings-group">
        <span className="settings-label">
          Account-Synced Settings{paired ? " (live)" : " (offline)"}
        </span>
        <label className="settings-check">
          <input
            type="checkbox"
            checked={devicePaused}
            onChange={(e) => onTogglePaused(e.target.checked)}
          />
          Pause device alerts (synced with web dashboard)
        </label>
        <div className="chip-row">
          {ALL_CATEGORIES.map((cat) => (
            <button
              key={cat}
              type="button"
              className={`su-btn ${settings.event_filters.includes(cat) ? "active" : ""}`}
              onClick={() => toggleFilter(cat)}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      <div className="settings-group">
        <span className="settings-label">Guardian Character (local)</span>
        <select
          className="su-select"
          value={settings.active_character}
          onChange={(e) => onChange({ ...settings, active_character: e.target.value as CatId })}
        >
          {CAT_LIST.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} — {c.title}
            </option>
          ))}
        </select>
      </div>

      <div className="settings-group">
        <span className="settings-label">Pixel Scale ({32 * settings.sprite_scale}px, local)</span>
        <div className="chip-row">
          {Array.from(
            { length: MAX_SPRITE_SCALE - MIN_SPRITE_SCALE + 1 },
            (_, i) => MIN_SPRITE_SCALE + i,
          ).map((sc) => (
            <button
              key={sc}
              type="button"
              className={`su-btn ${settings.sprite_scale === sc ? "active" : ""}`}
              onClick={() => onChange({ ...settings, sprite_scale: sc })}
            >
              {sc}×
            </button>
          ))}
        </div>
      </div>

      <div className="settings-group">
        <span className="settings-label">Local Behaviour</span>
        <label className="settings-check">
          <input
            type="checkbox"
            checked={settings.quiet_mode}
            onChange={(e) => onChange({ ...settings, quiet_mode: e.target.checked })}
          />
          Quiet mode (sleep &amp; suppress non-essential bubbles)
        </label>
        <label className="settings-check">
          <input
            type="checkbox"
            checked={settings.allow_critical_in_quiet}
            onChange={(e) => onChange({ ...settings, allow_critical_in_quiet: e.target.checked })}
          />
          Show critical alerts during quiet mode
        </label>
        <label className="settings-check">
          <input
            type="checkbox"
            checked={settings.always_on_top}
            onChange={(e) => onChange({ ...settings, always_on_top: e.target.checked })}
          />
          Always on top
        </label>
        <label className="settings-check">
          <input
            type="checkbox"
            checked={settings.reduced_motion}
            onChange={(e) => onChange({ ...settings, reduced_motion: e.target.checked })}
          />
          Reduced motion
        </label>
      </div>

      <div className="platform-note">
        API: {apiUrl}
        <br />
        Web: {dashboardUrl}
        <br />
        Session: {sessionType}
        {isWayland && " (compositor manages global placement; launch with GDK_BACKEND=x11 if strict pin/coordinates are needed)"}
      </div>
    </div>
  );
}
