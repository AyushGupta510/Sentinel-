export type CatId = "sentinel" | "nova" | "pixel" | "luna" | "byte";

export type CatActivity =
  | "idle"
  | "walking"
  | "happy"
  | "thinking"
  | "sleeping"
  | "running"
  | "excited"
  | "sad"
  | "alert"
  | "working"
  | "investigating"
  | "celebrating";

export const UNIVERSE_COLORS = {
  midnightNavy: "#10182B",
  deepIndigo: "#171B38",
  darkPurple: "#251B42",
  surfaceCard: "#1A2040",
  surfaceElevated: "#22284F",
  surfaceInput: "#12172E",
  borderSubtle: "#333A66",
  borderStrong: "#4A5288",
  electricCyan: "#69D7D2",
  neonTurquoise: "#54E6D0",
  electricBlue: "#779CFF",
  sunsetOrange: "#FF9C61",
  goldenYellow: "#FFC66B",
  coralPink: "#E77B99",
  violet: "#A779EF",
  softMint: "#85E3C3",
  inkPrimary: "#F5F7FF",
  inkSecondary: "#D4DAF2",
  inkMuted: "#A5AED4",
} as const;

export interface AstronautCatSpec {
  id: CatId;
  name: string;
  title: string;
  role: string;
  personality: string;
  route: string;
  trim: string;
  eye: string;
  collar: string;
  portrait: string;
  sheet: string;
}

export const POSE_INDEX: Record<CatActivity | "blink", number> = {
  idle: 0,
  blink: 1,
  walking: 2,
  happy: 3,
  thinking: 4,
  sleeping: 5,
  running: 6,
  excited: 7,
  sad: 8,
  alert: 9,
  working: 10,
  investigating: 11,
  celebrating: 12,
};

export const ASTRONAUT_CATS: Record<CatId, AstronautCatSpec> = {
  sentinel: {
    id: "sentinel",
    name: "Sentinel",
    title: "The Guardian",
    role: "Overall protection & system health",
    personality: "Steadfast, calm, vigilant",
    route: "overview",
    trim: "#69D7D2",
    eye: "#69D7D2",
    collar: "#FF9C61",
    portrait: "/sprites/sentinel.png",
    sheet: "/sprites/sentinel_sheet.png",
  },
  nova: {
    id: "nova",
    name: "Nova",
    title: "The Explorer",
    role: "Investigations & incident discovery",
    personality: "Curious, energetic, brave",
    route: "incidents",
    trim: "#779CFF",
    eye: "#54E6D0",
    collar: "#A779EF",
    portrait: "/sprites/nova.png",
    sheet: "/sprites/nova_sheet.png",
  },
  pixel: {
    id: "pixel",
    name: "Pixel",
    title: "The Engineer",
    role: "Monitoring, telemetry & cost analysis",
    personality: "Focused, precise, inventive",
    route: "costs",
    trim: "#FF9C61",
    eye: "#54E6D0",
    collar: "#FFC66B",
    portrait: "/sprites/pixel.png",
    sheet: "/sprites/pixel_sheet.png",
  },
  luna: {
    id: "luna",
    name: "Luna",
    title: "The Observer",
    role: "Deployments, traces & continuous watch",
    personality: "Serene, observant, patient",
    route: "deployments",
    trim: "#85E3C3",
    eye: "#85E3C3",
    collar: "#779CFF",
    portrait: "/sprites/luna.png",
    sheet: "/sprites/luna_sheet.png",
  },
  byte: {
    id: "byte",
    name: "Byte",
    title: "The Researcher",
    role: "Model intelligence & eval recommendations",
    personality: "Clever, methodical, optimistic",
    route: "advisor",
    trim: "#FFC66B",
    eye: "#FFC66B",
    collar: "#E77B99",
    portrait: "/sprites/byte.png",
    sheet: "/sprites/byte_sheet.png",
  },
};

export const CAT_LIST: AstronautCatSpec[] = [
  ASTRONAUT_CATS.sentinel,
  ASTRONAUT_CATS.nova,
  ASTRONAUT_CATS.pixel,
  ASTRONAUT_CATS.luna,
  ASTRONAUT_CATS.byte,
];

export const ACTIVITIES: { id: CatActivity; label: string; mood: string; accent: string }[] = [
  { id: "idle", label: "Idle", mood: "Calm", accent: "#69D7D2" },
  { id: "walking", label: "Walking", mood: "Patrolling", accent: "#779CFF" },
  { id: "happy", label: "Happy", mood: "Cheerful", accent: "#85E3C3" },
  { id: "thinking", label: "Thinking", mood: "Analyzing", accent: "#A779EF" },
  { id: "sleeping", label: "Sleeping", mood: "Resting", accent: "#779CFF" },
  { id: "running", label: "Running", mood: "Active", accent: "#54E6D0" },
  { id: "excited", label: "Excited", mood: "Energized", accent: "#FFC66B" },
  { id: "sad", label: "Sad", mood: "Subdued", accent: "#779CFF" },
  { id: "alert", label: "Alert", mood: "Attentive", accent: "#FF9C61" },
  { id: "working", label: "Working", mood: "Focused", accent: "#54E6D0" },
  { id: "investigating", label: "Investigating", mood: "Scanning", accent: "#A779EF" },
  { id: "celebrating", label: "Celebrating", mood: "Delighted", accent: "#FFC66B" },
];

export function mapSystemStateToActivity(state?: string): CatActivity {
  switch ((state || "").toLowerCase()) {
    case "healthy":
    case "ok":
    case "succeeded":
      return "happy";
    case "warning":
    case "awaiting_approval":
    case "pending":
    case "high_token_usage":
    case "evaluation_running":
      return "thinking";
    case "critical":
    case "error":
    case "failed":
    case "model_unavailable":
    case "api_error":
    case "alert":
      return "alert";
    case "investigating":
    case "agent_executing":
      return "investigating";
    case "working":
    case "running":
      return "working";
    case "success":
    case "improved":
    case "resolved":
      return "celebrating";
    case "recovered":
    case "excited":
      return "excited";
    case "offline":
    case "no_activity":
    case "sleeping":
      return "sleeping";
    case "walking":
      return "walking";
    case "sad":
      return "sad";
    default:
      return "idle";
  }
}
