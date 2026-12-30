import React, { useState } from "react";
import { ExternalLink, KeyRound, Link2 } from "lucide-react";
import { type PairClaimResponse, SentinelDesktopClient } from "../lib/desktopClient";

interface PairingViewProps {
  defaultApiUrl: string;
  dashboardUrl: string;
  platform: string;
  authError: string | null;
  onPaired: (claim: PairClaimResponse, resolvedApiUrl: string) => Promise<void> | void;
  onOpenDashboard: () => void;
}

export function PairingView({
  defaultApiUrl,
  dashboardUrl,
  platform,
  authError,
  onPaired,
  onOpenDashboard,
}: PairingViewProps) {
  const [apiUrl, setApiUrl] = useState(defaultApiUrl || "http://localhost:8000");
  const [deviceName, setDeviceName] = useState("Sentinel Desktop");
  const [pairingCode, setPairingCode] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);

    const trimmedUrl = apiUrl.trim().replace(/\/+$/, "");
    const trimmedCode = pairingCode.trim().toUpperCase();
    if (!trimmedUrl.startsWith("http://") && !trimmedUrl.startsWith("https://")) {
      setError("API URL must start with http:// or https://");
      return;
    }
    if (!trimmedCode) {
      setError("Enter the pairing code (SNT-XXXX-XXXX) from your Sentinel dashboard.");
      return;
    }

    setSubmitting(true);
    try {
      const claim = await SentinelDesktopClient.claimPairing({
        apiUrl: trimmedUrl,
        pairingCode: trimmedCode,
        deviceName: deviceName.trim() || "Sentinel Desktop",
        platform: platform || "desktop",
      });
      // Immediately clear single-use pairing code from component state.
      setPairingCode("");
      await onPaired(claim, (trimmedUrl || claim.api_url || "http://localhost:8000").replace(/\/+$/, ""));
    } catch (err) {
      const msg =
        err instanceof Error && err.message
          ? err.message
          : "Could not pair device. Check the code and API URL.";
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="scroll-area">
      {authError && (
        <div className="inline-alert critical" role="alert">
          <div className="inline-alert-title">DEVICE RE-PAIR REQUIRED</div>
          <div className="inline-alert-body">{authError}</div>
        </div>
      )}

      <div className="pairing-card">
        <div className="pairing-head">
          <KeyRound size={14} />
          <span>Pair Sentinel Desktop</span>
        </div>
        <p className="pairing-copy">
          Open <strong>Settings → Desktop Companion → Pair New Desktop</strong> in your Sentinel
          web dashboard and enter the short-lived code below.
        </p>

        <form className="pairing-form" onSubmit={(e) => void handleSubmit(e)}>
          <label className="pairing-field">
            <span className="settings-label">Sentinel API URL</span>
            <input
              className="su-input mono"
              type="url"
              value={apiUrl}
              onChange={(e) => setApiUrl(e.target.value)}
              placeholder="http://localhost:8000"
              autoComplete="url"
              disabled={submitting}
            />
          </label>

          <label className="pairing-field">
            <span className="settings-label">Device Name</span>
            <input
              className="su-input"
              type="text"
              value={deviceName}
              onChange={(e) => setDeviceName(e.target.value)}
              placeholder="Sentinel Desktop"
              disabled={submitting}
            />
          </label>

          <label className="pairing-field">
            <span className="settings-label">Pairing Code</span>
            <input
              className="su-input mono pairing-code-input"
              type="text"
              value={pairingCode}
              onChange={(e) => setPairingCode(e.target.value.toUpperCase())}
              placeholder="SNT-XXXX-XXXX"
              autoComplete="off"
              spellCheck={false}
              disabled={submitting}
            />
          </label>

          {error && (
            <div className="pairing-error" role="alert">
              {error}
            </div>
          )}

          <div className="pairing-actions">
            <button type="submit" className="su-btn primary" disabled={submitting}>
              <Link2 size={11} /> {submitting ? "Pairing…" : "Connect Device"}
            </button>
            <button type="button" className="su-btn" onClick={onOpenDashboard}>
              <ExternalLink size={11} /> Get Code
            </button>
          </div>
        </form>

        <div className="platform-note">
          Tokens are stored in OS-native credential storage — never in plain settings or localStorage.
          <br />
          Dashboard: {dashboardUrl}
        </div>
      </div>
    </div>
  );
}
