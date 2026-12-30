import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CompanionSprite } from "../components/CompanionSprite";
import { InteractionPanel } from "../components/InteractionPanel";
import { SettingsView } from "../components/SettingsView";
import { SpeechBubble } from "../components/SpeechBubble";
import { type BubbleItem } from "../lib/notificationController";
import { DEFAULT_SETTINGS } from "../lib/settings";

const sampleCritical: BubbleItem = {
  eventId: "evt-crit-1",
  dedupKey: "id:evt-crit-1",
  severity: "critical",
  severityLabel: "CRITICAL",
  category: "incident",
  title: "OpenAI 429 spike on checkout-bot",
  body: "Error rate crossed 18% in the last 5 minutes.",
  link: "/projects/checkout/incidents",
  catState: "critical",
  persistent: true,
  durationMs: 0,
  timestamp: "2026-12-30T10:00:00Z",
  acknowledgedAt: null,
};

const sampleAcked: BubbleItem = {
  ...sampleCritical,
  eventId: "evt-ack-2",
  dedupKey: "id:evt-ack-2",
  severity: "warning",
  severityLabel: "WARNING",
  title: "Token budget at 85%",
  persistent: false,
  acknowledgedAt: "2026-12-30T10:05:00Z",
};

describe("Sentinel Desktop UI components (SSR smoke)", () => {
  it("renders CompanionSprite with character label and scale", () => {
    const html = renderToStaticMarkup(
      <CompanionSprite
        catId="nova"
        frame={{ pose: "idle", offsetX: 0, offsetY: 0, flipX: false, behavior: "Watching" }}
        scale={4}
        accentColor="#69D7D2"
        quietOrPaused={false}
        label="Healthy — all systems nominal"
        onClick={() => {}}
        onDragStart={() => {}}
        onDragMove={() => {}}
      />,
    );
    expect(html).toContain("Nova (The Explorer)");
    expect(html).toContain("width:136px");
    expect(html).toContain("nova_sheet.png");
  });

  it("renders SpeechBubble as alertdialog for persistent critical alerts", () => {
    const html = renderToStaticMarkup(
      <SpeechBubble
        item={sampleCritical}
        queuedCount={2}
        onDismiss={() => {}}
        onAcknowledge={() => {}}
        onOpenLink={() => {}}
      />,
    );
    expect(html).toContain('role="alertdialog"');
    expect(html).toContain("CRITICAL");
    expect(html).toContain("+2 queued");
    expect(html).toContain("OpenAI 429 spike");
    expect(html).toContain("Acknowledge");
    expect(html).toContain("Open");
  });

  it("renders InteractionPanel with pinned critical banner and live assistant source badge", () => {
    const html = renderToStaticMarkup(
      <InteractionPanel
        catId="sentinel"
        catState="critical"
        accentColor="#E77B99"
        activityLabel="Alert"
        connectionLabel="Online"
        quietMode={false}
        paired={true}
        devicePaused={false}
        deviceName="Workstation"
        platform="linux"
        authError={null}
        unacknowledgedCritical={sampleCritical}
        history={[sampleCritical, sampleAcked]}
        messages={[
          {
            id: "m1",
            role: "bot",
            source: "sentinel_live_state",
            text: "1 open incident currently tracked.",
            links: [{ label: "View Incident", url: "/projects/checkout/incidents" }],
          },
        ]}
        processing={false}
        activeTab="chat"
        settings={DEFAULT_SETTINGS}
        apiUrl="http://localhost:8000"
        dashboardUrl="http://localhost:3000"
        sessionType="x11"
        isWayland={false}
        onTabChange={() => {}}
        onAsk={() => {}}
        onClose={() => {}}
        onOpenDashboard={() => {}}
        onOpenLink={() => {}}
        onToggleQuiet={() => {}}
        onTogglePaused={() => {}}
        onAcknowledgeItem={() => {}}
        onClearHistory={() => {}}
        onUpdateSettings={() => {}}
        onPaired={() => {}}
        onSignOutDevice={() => {}}
      />,
    );
    expect(html).toContain("CRITICAL ALERT");
    expect(html).toContain("OpenAI 429 spike");
    expect(html).toContain("Acknowledge");
    expect(html).toContain("LIVE STATE");
    expect(html).toContain("View Incident");
  });

  it("renders InteractionPanel Alerts tab with ACK pill and PairingView when on pair tab", () => {
    const alertsHtml = renderToStaticMarkup(
      <InteractionPanel
        catId="sentinel"
        catState="warning"
        accentColor="#FF9C61"
        activityLabel="Watching"
        connectionLabel="Online"
        quietMode={false}
        paired={true}
        devicePaused={false}
        deviceName="Workstation"
        platform="linux"
        authError={null}
        unacknowledgedCritical={null}
        history={[sampleAcked]}
        messages={[]}
        processing={false}
        activeTab="notifications"
        settings={DEFAULT_SETTINGS}
        apiUrl="http://localhost:8000"
        dashboardUrl="http://localhost:3000"
        sessionType="x11"
        isWayland={false}
        onTabChange={() => {}}
        onAsk={() => {}}
        onClose={() => {}}
        onOpenDashboard={() => {}}
        onOpenLink={() => {}}
        onToggleQuiet={() => {}}
        onTogglePaused={() => {}}
        onAcknowledgeItem={() => {}}
        onClearHistory={() => {}}
        onUpdateSettings={() => {}}
        onPaired={() => {}}
        onSignOutDevice={() => {}}
      />,
    );
    expect(alertsHtml).toContain("Token budget at 85%");
    expect(alertsHtml).toContain("ACK");

    const pairHtml = renderToStaticMarkup(
      <InteractionPanel
        catId="sentinel"
        catState="idle"
        accentColor="#A5AED4"
        activityLabel="Idle"
        connectionLabel="Re-pair"
        quietMode={false}
        paired={false}
        devicePaused={false}
        deviceName=""
        platform="linux"
        authError="Device token expired"
        unacknowledgedCritical={null}
        history={[]}
        messages={[]}
        processing={false}
        activeTab="pair"
        settings={DEFAULT_SETTINGS}
        apiUrl="http://localhost:8000"
        dashboardUrl="http://localhost:3000"
        sessionType="x11"
        isWayland={false}
        onTabChange={() => {}}
        onAsk={() => {}}
        onClose={() => {}}
        onOpenDashboard={() => {}}
        onOpenLink={() => {}}
        onToggleQuiet={() => {}}
        onTogglePaused={() => {}}
        onAcknowledgeItem={() => {}}
        onClearHistory={() => {}}
        onUpdateSettings={() => {}}
        onPaired={() => {}}
        onSignOutDevice={() => {}}
      />,
    );
    expect(pairHtml).toContain("Pair Sentinel Desktop");
    expect(pairHtml).toContain("DEVICE RE-PAIR REQUIRED");
    expect(pairHtml).toContain("SNT-XXXX-XXXX");
  });

  it("renders SettingsView with clear pairing status and account-synced vs local sections", () => {
    const html = renderToStaticMarkup(
      <SettingsView
        settings={DEFAULT_SETTINGS}
        paired={true}
        devicePaused={false}
        deviceName="Ubuntu Laptop"
        authError={null}
        apiUrl="http://localhost:8000"
        dashboardUrl="http://localhost:3000"
        sessionType="wayland"
        isWayland={true}
        onChange={() => {}}
        onTogglePaused={() => {}}
        onStartRepair={() => {}}
        onSignOut={() => {}}
      />,
    );
    expect(html).toContain("PAIRED");
    expect(html).toContain("Ubuntu Laptop");
    expect(html).toContain("Sign out device");
    expect(html).toContain("Account-Synced Settings");
    expect(html).toContain("Local Behaviour");
    expect(html).toContain("GDK_BACKEND=x11");
  });
});
