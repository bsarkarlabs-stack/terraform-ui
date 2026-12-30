import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api/client", async () => await import("./api/client"));
vi.mock("@/lib/live-events", async () => await import("./live-events"));
vi.mock("@/lib/project-session", async () => await import("./project-session"));

import { GET } from "../app/api/events/route";
import {
  HANDLED_ID_LIMIT,
  LIVE_EVENT_TYPES,
  READY_STATE_CLOSED,
  READY_STATE_CONNECTING,
  RECONNECT_MAX_MS,
  SLUG_PATTERN,
  decideAfterError,
  isNewEvent,
  reconnectDelayMs,
  rememberHandled,
  streamUrl,
} from "./live-events";

// The API's list of event types, read from the source so the web copy cannot drift without a failing test.
function apiEventTypes(): string[] {
  const source = readFileSync(join(process.cwd(), "..", "api", "app", "db", "schema.py"), "utf8");
  const block = /EVENT_TYPES = \(([\s\S]*?)\n\)/.exec(source);
  if (!block) throw new Error("EVENT_TYPES not found in schema.py");
  return [...block[1].matchAll(/"([a-z_.]+)"/g)].map((m) => m[1]);
}

describe("live event contract (C.6)", () => {
  it("lists the same event types as the API", () => {
    expect([...LIVE_EVENT_TYPES].sort()).toEqual(apiEventTypes().sort());
  });
});

describe("isNewEvent (C6-5: the page keeps the last 200 handled ids)", () => {
  it("accepts an id that was never handled, including a late one below the newest", () => {
    const handled = new Set([3, 4, 6]);
    expect(isNewEvent(handled, "5")).toBe(true); // committed late: lower than 6, but not handled yet
    expect(isNewEvent(handled, "7")).toBe(true);
    expect(isNewEvent(new Set(), "1")).toBe(true);
  });

  it("drops an id already handled, whatever its position", () => {
    const handled = new Set([3, 4, 6]);
    expect(isNewEvent(handled, "6")).toBe(false); // the newest, re-read by a reconnect
    expect(isNewEvent(handled, "4")).toBe(false); // an older one re-read from the window
  });

  it("drops anything that is not a plain integer", () => {
    expect(isNewEvent(new Set(), "")).toBe(false);
    expect(isNewEvent(new Set(), "1e3")).toBe(false);
    expect(isNewEvent(new Set(), "-1")).toBe(false);
    expect(isNewEvent(new Set(), "12345678901234567890")).toBe(false);
  });
});

describe("rememberHandled (bounded to the last 200 ids)", () => {
  it("keeps at most 200 ids and forgets the oldest first", () => {
    const handled = new Set<number>();
    for (let id = 1; id <= HANDLED_ID_LIMIT + 1; id += 1) rememberHandled(handled, id);
    expect(handled.size).toBe(HANDLED_ID_LIMIT);
    expect(handled.has(1)).toBe(false);
    expect(handled.has(HANDLED_ID_LIMIT + 1)).toBe(true);
    expect(isNewEvent(handled, String(HANDLED_ID_LIMIT + 1))).toBe(false);
  });
});

describe("reconnect decision (BUG-2: the page must not stay off after an outage)", () => {
  it("leaves a stream alone while the browser is still retrying", () => {
    expect(decideAfterError(READY_STATE_CONNECTING, 0)).toEqual({ kind: "wait" });
    expect(decideAfterError(READY_STATE_CONNECTING, 5)).toEqual({ kind: "wait" });
  });

  it("reopens a stream the browser gave up on, after a delay", () => {
    expect(decideAfterError(READY_STATE_CLOSED, 0)).toEqual({ kind: "reopen", delayMs: 1000 });
  });

  it("backs off: the delay doubles per attempt and never exceeds the cap", () => {
    expect(reconnectDelayMs(0)).toBe(1000);
    expect(reconnectDelayMs(1)).toBe(2000);
    expect(reconnectDelayMs(3)).toBe(8000);
    expect(reconnectDelayMs(4)).toBe(RECONNECT_MAX_MS);
    expect(reconnectDelayMs(50)).toBe(RECONNECT_MAX_MS);
    expect(reconnectDelayMs(-3)).toBe(1000);
  });
});

describe("streamUrl (missed events are replayed by id)", () => {
  it("has no last id on the first connection", () => {
    expect(streamUrl("proj-demo", 0)).toBe("/api/events?project=proj-demo");
  });

  it("passes the last handled id so the API replays what the page missed", () => {
    expect(streamUrl("proj-demo", 42)).toBe("/api/events?project=proj-demo&last_event_id=42");
  });
});

describe("streamUrl with no project in the page URL (C02)", () => {
  it("names no project, so the proxy uses the default one", () => {
    expect(streamUrl(null, 0)).toBe("/api/events");
    expect(streamUrl(null, 42)).toBe("/api/events?last_event_id=42");
  });
});

// The proxy route, with the platform API faked at the HTTP layer.
describe("the /api/events proxy (C02)", () => {
  afterEach(() => vi.unstubAllGlobals());

  type Call = { url: string; headers: Record<string, string> };

  function fakeApi(projects: { slug: string }[] | "unreachable", streamStatus = 200): Call[] {
    const calls: Call[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: string, init: RequestInit) => {
        calls.push({ url: String(input), headers: init.headers as Record<string, string> });
        if (projects === "unreachable") throw new TypeError("fetch failed");
        if (String(input).endsWith("/api/v1/projects")) return new Response(JSON.stringify(projects));
        return new Response("id: 1\n\n", { status: streamStatus });
      }),
    );
    return calls;
  }
  const get = (query: string, headers?: HeadersInit) =>
    GET(new Request(`http://localhost/api/events${query}`, { headers }));
  const streamed = (calls: Call[]) => calls.filter((call) => call.url.endsWith("/events/stream"));

  it.each(["", "?project="])("streams the project the page shows by default for %j", async (query) => {
    const calls = fakeApi([{ slug: "alpha" }, { slug: "beta" }]);
    expect((await get(query)).status).toBe(200);
    expect(streamed(calls)).toHaveLength(1);
    expect(streamed(calls)[0].url).toContain("/projects/alpha/events/stream");
  });

  it("streams only the named project, and never falls back to the default one", async () => {
    const calls = fakeApi([{ slug: "alpha" }], 404);
    const response = await get("?project=private");
    expect(response.status).toBe(404);
    expect(await response.text()).toBe("");
    expect(calls.map((call) => call.url).join()).not.toContain("alpha");
  });

  it("answers 404 when the caller has no project, and opens no stream", async () => {
    const calls = fakeApi([]);
    expect((await get("")).status).toBe(404);
    expect(streamed(calls)).toEqual([]);
  });

  it("refuses a malformed project without calling the API", async () => {
    const calls = fakeApi([{ slug: "alpha" }]);
    expect((await get("?project=..%2Fx")).status).toBe(400);
    expect(calls).toEqual([]);
  });

  it("forwards a numeric cursor from the header or the query, and nothing else", async () => {
    const calls = fakeApi([{ slug: "alpha" }]);
    await get("?project=alpha&last_event_id=42");
    await get("?project=alpha&last_event_id=42", { "last-event-id": "50" });
    await get("?project=alpha&last_event_id=1e3");
    expect(calls.map((call) => call.headers["last-event-id"])).toEqual(["42", "50", undefined]);
  });

  it("answers every retry of an outage with a readable 503", async () => {
    fakeApi("unreachable");
    for (const query of ["?project=alpha", "?project=alpha", ""]) {
      const response = await get(query);
      expect(response.status).toBe(503);
      expect(await response.text()).toBe("The live update service is not reachable.");
    }
  });
});

describe("SLUG_PATTERN", () => {
  it("accepts project slugs and refuses path-like input", () => {
    expect(SLUG_PATTERN.test("proj-demo")).toBe(true);
    expect(SLUG_PATTERN.test("../x")).toBe(false);
    expect(SLUG_PATTERN.test("Proj")).toBe(false);
    expect(SLUG_PATTERN.test("a/b")).toBe(false);
  });
});

// The inventory page refreshes in the background when a discovery run finishes. LiveUpdates calls router.refresh() for
// every type in this list, so inventory.updated must stay listed. It is not a full page reload.
describe("inventory live refresh (D.10-4)", () => {
  it("listens for inventory.updated on the existing event stream", () => {
    expect(LIVE_EVENT_TYPES).toContain("inventory.updated");
  });
});
