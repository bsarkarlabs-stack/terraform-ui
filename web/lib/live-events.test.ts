import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import {
  LIVE_EVENT_TYPES,
  READY_STATE_CLOSED,
  READY_STATE_CONNECTING,
  RECONNECT_MAX_MS,
  SLUG_PATTERN,
  decideAfterError,
  isNewEvent,
  reconnectDelayMs,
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

// The inventory page refreshes in the background when a discovery run finishes. LiveUpdates calls router.refresh() for
// every type in this list, so inventory.updated must stay listed. It is not a full page reload.
describe("inventory live refresh (D.10-4)", () => {
  it("listens for inventory.updated on the existing event stream", () => {
    expect(LIVE_EVENT_TYPES).toContain("inventory.updated");
  });
});

describe("isNewEvent", () => {
  it("accepts ids greater than the last handled one", () => {
    expect(isNewEvent(5, "6")).toBe(true);
    expect(isNewEvent(0, "1")).toBe(true);
  });

  it("drops duplicates and older ids", () => {
    expect(isNewEvent(5, "5")).toBe(false);
    expect(isNewEvent(5, "3")).toBe(false);
  });

  it("drops anything that is not a plain integer", () => {
    expect(isNewEvent(0, "")).toBe(false);
    expect(isNewEvent(0, "1e3")).toBe(false);
    expect(isNewEvent(0, "-1")).toBe(false);
    expect(isNewEvent(0, "12345678901234567890")).toBe(false);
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

describe("SLUG_PATTERN", () => {
  it("accepts project slugs and refuses path-like input", () => {
    expect(SLUG_PATTERN.test("proj-demo")).toBe(true);
    expect(SLUG_PATTERN.test("../x")).toBe(false);
    expect(SLUG_PATTERN.test("Proj")).toBe(false);
    expect(SLUG_PATTERN.test("a/b")).toBe(false);
  });
});
