import { type NotificationController } from "./notificationController";
import { type CatStateMachine } from "./stateMachine";

export type AssistantBadgeSource =
  | "sentinel_live_state"
  | "existing_investigation"
  | "dashboard_redirect"
  | "local";

export function formatAssistantSourceLabel(source?: AssistantBadgeSource): string | null {
  switch (source) {
    case "sentinel_live_state":
      return "LIVE STATE";
    case "existing_investigation":
      return "INVESTIGATION";
    case "dashboard_redirect":
      return "DASHBOARD";
    case "local":
      return "LOCAL";
    default:
      return null;
  }
}

export function composeGroundedAnswer(
  question: string,
  machine: CatStateMachine,
  notifications: NotificationController,
  options: { paired: boolean; dashboardUrl: string },
): string {
  const q = (question || "").trim().toLowerCase();
  const connText = machine.online ? "connected" : options.paired ? "disconnected" : "unpaired";
  const history = notifications.history;

  if (/(quiet|sleep|mute|pause)/.test(q)) {
    if (machine.quietMode) {
      return "Quiet mode is active. Non-essential bubbles are suppressed while monitoring continues.";
    }
    if (machine.paused) {
      return "Device notifications are paused. Monitoring stays connected; resume anytime from Settings.";
    }
    return "Quiet mode is off. Toggle it below to rest non-essential bubbles and animations.";
  }

  if (/(notif|alert|event|recent|history)/.test(q)) {
    if (history.length === 0) {
      return "No notifications have been received during this desktop session.";
    }
    const top = history.slice(0, 3);
    return [
      `Latest ${top.length} received event(s):`,
      ...top.map((item) => `• [${item.severityLabel}${item.acknowledgedAt ? " · ACK" : ""}] ${item.title}`),
    ].join("\n");
  }

  if (/(connect|ws|websocket|online|offline|pair|token)/.test(q)) {
    if (!options.paired) {
      return `Not paired yet. Generate a pairing code in ${options.dashboardUrl} → Settings → Desktop Companion and enter it here to connect.`;
    }
    return `Backend connection is ${connText}. Operational state: ${machine.state.toUpperCase()} · ${machine.openIncidents} open incident(s).`;
  }

  if (/(investigat|root cause|cost|model|recommend|eval|approve)/.test(q)) {
    const target = machine.lastLink ? `${options.dashboardUrl}${machine.lastLink}` : options.dashboardUrl;
    return `Current device state: ${machine.state.toUpperCase()} (${machine.openIncidents} open incident(s)). Live LangGraph investigations, cost breakdowns, and model advisor actions require a connected backend or sign-in in the Sentinel dashboard: ${target}`;
  }

  if (/(incident|error|wrong|issue|problem|fail)/.test(q)) {
    if (!options.paired) {
      return "Unpaired — pair this desktop from the Sentinel dashboard to read live incident counts.";
    }
    if (!machine.online) {
      return "Currently disconnected from Sentinel, so incident counts may be stale.";
    }
    if (machine.openIncidents > 0) {
      const latest = machine.lastMessage ? ` Latest event: ${machine.lastMessage}.` : "";
      return `Sentinel reports ${machine.openIncidents} open incident(s) (state: ${machine.state.toUpperCase()}).${latest}`;
    }
    return "Sentinel reports 0 open incidents right now.";
  }

  if (!options.paired) {
    return `Running in standalone mode. Enter a pairing code from ${options.dashboardUrl} → Settings → Desktop Companion to monitor live health and alerts.`;
  }
  if (!machine.online) {
    return "Currently disconnected from the Sentinel backend and retrying in the background.";
  }
  const latest = machine.lastMessage ? `\nLatest signal: ${machine.lastMessage}` : "";
  return `Status: ${machine.state.toUpperCase()} (${connText})\nOpen incidents: ${machine.openIncidents} · Projects: ${machine.projects}${latest}`;
}
