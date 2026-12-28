import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { LIVE_EVENT_TYPES, SLUG_PATTERN, isNewEvent } from "./live-events";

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

describe("SLUG_PATTERN", () => {
  it("accepts project slugs and refuses path-like input", () => {
    expect(SLUG_PATTERN.test("proj-demo")).toBe(true);
    expect(SLUG_PATTERN.test("../x")).toBe(false);
    expect(SLUG_PATTERN.test("Proj")).toBe(false);
    expect(SLUG_PATTERN.test("a/b")).toBe(false);
  });
});
