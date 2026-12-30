export type CatId = "sentinel" | "nova" | "pixel" | "luna" | "byte";

export const POSE_ORDER = [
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
] as const;

export type CatActivity = (typeof POSE_ORDER)[number];

export const FRAME_COUNT = POSE_ORDER.length;

export const POSE_INDEX: Record<CatActivity, number> = {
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
  trim: string;
  eye: string;
  collar: string;
  portrait: string;
  sheet: string;
}

export const ASTRONAUT_CATS: Record<CatId, AstronautCatSpec> = {
  sentinel: {
    id: "sentinel",
    name: "Sentinel",
    title: "The Guardian",
    role: "Overall protection & system health",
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

export function resolveCharacterId(catId: string | null | undefined): CatId {
  const candidate = String(catId ?? "").trim().toLowerCase();
  if (candidate in ASTRONAUT_CATS) {
    return candidate as CatId;
  }
  return "sentinel";
}
