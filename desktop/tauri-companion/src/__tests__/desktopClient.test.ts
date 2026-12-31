import { afterEach, describe, expect, it, vi } from "vitest";
import { SentinelDesktopClient } from "../lib/desktopClient";

class FakeWebSocket {
  static OPEN = 1;
  static instances: FakeWebSocket[] = [];

  url: string;
  readyState = 0;
  sent: string[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: ((ev: { code?: number }) => void) | null = null;
  closed = false;

  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instances.push(this);
  }

  send(data: string): void {
    this.sent.push(data);
  }

  close(code = 1000): void {
    this.closed = true;
    this.readyState = 3;
    this.onclose?.({ code });
  }

  triggerOpen(): void {
    this.readyState = FakeWebSocket.OPEN;
    this.onopen?.();
  }

  triggerMessage(data: string): void {
    this.onmessage?.({ data });
  }
}

const originalFetch = globalThis.fetch;
const originalWebSocket = globalThis.WebSocket;
const realSetTimeout = globalThis.setTimeout;
const realDateNow = Date.now;

afterEach(() => {
  FakeWebSocket.instances = [];
  globalThis.fetch = originalFetch;
  globalThis.WebSocket = originalWebSocket;
  vi.useRealTimers();
});

async function waitForCondition(predicate: () => boolean, timeoutMs = 2000): Promise<void> {
  const deadline = realDateNow() + timeoutMs;
  while (!predicate()) {
    if (realDateNow() > deadline) {
      throw new Error("Timed out waiting for async client condition");
    }
    await new Promise<void>((resolve) => realSetTimeout(resolve, 0));
  }
}

describe("SentinelDesktopClient", () => {
  it("builds safe encoded WS URLs, masks token in stringification, and filters pong/invalid JSON", () => {
    const token = "cat_secret+token/abc";
    const client = new SentinelDesktopClient({
      apiUrl: "https://sentinel.example.com/base/",
      deviceToken: token,
      onEvent: () => {},
      onConnectionChange: () => {},
    });

    const url = client.wsUrl();
    expect(url).toBe("wss://sentinel.example.com/base/ws/notifications?token=cat_secret%2Btoken%2Fabc");
    expect(client.toString()).not.toContain(token);

    expect(SentinelDesktopClient.parseWsMessage('{"type":"pong"}')).toBeNull();
    expect(SentinelDesktopClient.parseWsMessage('{"type":"ping"}')).toBeNull();
    expect(SentinelDesktopClient.parseWsMessage("not json")).toBeNull();
    expect(SentinelDesktopClient.parseWsMessage('["array"]')).toBeNull();
    expect(SentinelDesktopClient.parseWsMessage('{"type":"notification","cat_state":"warning"}')).toEqual({
      type: "notification",
      cat_state: "warning",
    });

    expect(
      SentinelDesktopClient.buildStateEvent({
        cat_state: "critical",
        open_incidents: 2,
        projects: 1,
        event_filters: ["incident"],
      }),
    ).toMatchObject({
      type: "state",
      cat_state: "critical",
      open_incidents: 2,
      projects: 1,
      event_filters: ["incident"],
    });
  });

  it("emits onConnectionChange(true) strictly on socket.onopen, not after fetchState, and recovers notifications", async () => {
    vi.useFakeTimers();
    const connChanges: boolean[] = [];
    const events: unknown[] = [];
    const recovered: unknown[] = [];

    globalThis.WebSocket = FakeWebSocket as unknown as typeof WebSocket;
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/desktop/state")) {
        return new Response(
          JSON.stringify({ cat_state: "healthy", open_incidents: 0, projects: 2, paused: false }),
          { status: 200 },
        );
      }
      if (url.includes("/api/v1/desktop/notifications")) {
        return new Response(
          JSON.stringify({
            items: [{ id: "n1", severity: "warning", title: "Latency spike" }],
            total: 1,
            has_more: false,
          }),
          { status: 200 },
        );
      }
      return new Response("{}", { status: 404 });
    }) as typeof fetch;

    const client = new SentinelDesktopClient({
      apiUrl: "http://localhost:8000",
      deviceToken: "cat_test",
      onEvent: (ev) => events.push(ev),
      onConnectionChange: (online) => connChanges.push(online),
      onNotificationsRecovered: (items) => recovered.push(...items),
      initialBackoffMs: 1000,
      maxBackoffMs: 30000,
    });

    client.start();
    await waitForCondition(() => FakeWebSocket.instances.length === 1);

    // REST succeeded, WS not open yet -> must NOT emit online=true prematurely.
    expect(client.apiReachable).toBe(true);
    expect(client.wsConnected).toBe(false);
    expect(connChanges).toEqual([]);
    expect(FakeWebSocket.instances).toHaveLength(1);

    // Opening socket emits online=true, dispatches cached state, and fetches history.
    FakeWebSocket.instances[0].triggerOpen();
    await waitForCondition(() => events.length === 1 && recovered.length === 1);

    expect(client.wsConnected).toBe(true);
    expect(connChanges).toEqual([true]);
    expect(events).toHaveLength(1);
    expect(recovered).toHaveLength(1);

    // Drop connection -> emits offline and reconnects with exponential backoff.
    FakeWebSocket.instances[0].close(1006);
    expect(client.wsConnected).toBe(false);
    expect(connChanges).toEqual([true, false]);

    await vi.advanceTimersByTimeAsync(999);
    expect(FakeWebSocket.instances).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);
    await waitForCondition(() => FakeWebSocket.instances.length === 2);
    expect(FakeWebSocket.instances).toHaveLength(2);

    client.stop();
  });

  it("stops retrying and fires onAuthError on REST 401 and WS 4401", async () => {
    vi.useFakeTimers();
    const authErrors: string[] = [];
    const connChanges: boolean[] = [];

    globalThis.WebSocket = FakeWebSocket as unknown as typeof WebSocket;
    globalThis.fetch = vi.fn(async () => new Response('{"detail":"expired"}', { status: 401 })) as typeof fetch;

    const rest401Client = new SentinelDesktopClient({
      apiUrl: "http://localhost:8000",
      deviceToken: "cat_expired",
      onEvent: () => {},
      onConnectionChange: (online) => connChanges.push(online),
      onAuthError: (msg) => authErrors.push(msg),
    });

    rest401Client.start();
    await waitForCondition(() => authErrors.length === 1);

    expect(authErrors).toHaveLength(1);
    expect(connChanges).toEqual([false]);
    expect(FakeWebSocket.instances).toHaveLength(0);

    await vi.advanceTimersByTimeAsync(60000);
    expect(FakeWebSocket.instances).toHaveLength(0);

    // WS 4401 case
    const wsAuthErrors: string[] = [];
    globalThis.fetch = vi.fn(async () => new Response(JSON.stringify({ cat_state: "idle" }), { status: 200 })) as typeof fetch;

    const ws4401Client = new SentinelDesktopClient({
      apiUrl: "http://localhost:8000",
      deviceToken: "cat_revoked",
      onEvent: () => {},
      onConnectionChange: () => {},
      onAuthError: (msg) => wsAuthErrors.push(msg),
    });

    ws4401Client.start();
    await waitForCondition(() => FakeWebSocket.instances.length === 1);
    expect(FakeWebSocket.instances).toHaveLength(1);

    FakeWebSocket.instances[0].close(4401);
    expect(wsAuthErrors).toHaveLength(1);

    await vi.advanceTimersByTimeAsync(60000);
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it("claims a pairing code cleanly and surfaces expired/invalid errors", async () => {
    globalThis.fetch = vi.fn(async (_url, init) => {
      const body = JSON.parse(String(init?.body ?? "{}"));
      if (body.pairing_code === "SNT-GOOD-CODE") {
        return new Response(
          JSON.stringify({
            device_id: "dev_1",
            org_id: "org_1",
            device_name: "My Laptop",
            pairing_token: "cat_fresh_token",
            enabled: true,
            paused: false,
            event_filters: ["incident", "cost"],
            dashboard_url: "http://localhost:3000",
          }),
          { status: 201 },
        );
      }
      return new Response(JSON.stringify({ detail: "Pairing code expired" }), { status: 400 });
    }) as typeof fetch;

    const res = await SentinelDesktopClient.claimPairing({
      apiUrl: "http://localhost:8000/",
      pairingCode: "snt-good-code",
      deviceName: "My Laptop",
      platform: "linux",
    });

    expect(res.device_id).toBe("dev_1");
    expect(res.pairing_token).toBe("cat_fresh_token");

    await expect(
      SentinelDesktopClient.claimPairing({
        apiUrl: "http://localhost:8000",
        pairingCode: "SNT-BAD1-CODE",
      }),
    ).rejects.toThrow("Pairing code expired");
  });

  it("sends acknowledge, device preference PATCH, and ask requests with device token header", async () => {
    const calls: Array<{ url: string; method: string; body?: string; token?: string | null }> = [];
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const headers = new Headers(init?.headers);
      calls.push({
        url: String(input),
        method: String(init?.method ?? "GET"),
        body: init?.body ? String(init.body) : undefined,
        token: headers.get("X-Sentinel-Device-Token"),
      });
      if (String(input).includes("/acknowledge")) {
        return new Response(
          JSON.stringify({
            id: "notif-1",
            acknowledged_at: "2026-12-30T10:00:00Z",
            acknowledged_by_type: "desktop",
            already_acknowledged: false,
          }),
          { status: 200 },
        );
      }
      if (String(input).includes("/ask")) {
        return new Response(
          JSON.stringify({
            answer: "1 open incident in Project Alpha.",
            source: "sentinel_live_state",
            open_incidents: 1,
            projects: 2,
            links: ["/projects/alpha"],
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({ paused: true, event_filters: ["incident"] }), {
        status: 200,
      });
    }) as typeof fetch;

    const client = new SentinelDesktopClient({
      apiUrl: "http://localhost:8000",
      deviceToken: "cat_live",
      onEvent: () => {},
      onConnectionChange: () => {},
    });

    const ack = await client.acknowledgeNotification("notif-1");
    expect(ack?.acknowledged_by_type).toBe("desktop");

    const patch = await client.updateDevicePreferences({ paused: true, event_filters: ["incident"] });
    expect(patch?.paused).toBe(true);

    const ask = await client.askAssistant("How is health?");
    expect(ask?.source).toBe("sentinel_live_state");
    expect(ask?.answer).toContain("1 open incident");

    expect(calls.every((c) => c.token === "cat_live")).toBe(true);
    expect(calls[0].url).toContain("/api/v1/desktop/notifications/notif-1/acknowledge");
    expect(calls[1].method).toBe("PATCH");
    expect(calls[1].url).toContain("/api/v1/desktop/me");
    expect(calls[2].url).toContain("/api/v1/desktop/ask");
  });
});
