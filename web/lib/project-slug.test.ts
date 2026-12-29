import { describe, expect, it } from "vitest";
import { PROJECT_SLUG_PATTERN, isProjectSlug } from "./project-slug";
import { SLUG_PATTERN } from "./live-events";

describe("project slug rule (review item 9)", () => {
  it("accepts 3 to 64 characters, starting and ending with a letter or digit", () => {
    expect(isProjectSlug("abc")).toBe(true);
    expect(isProjectSlug("demo-1")).toBe(true);
    expect(isProjectSlug("a".repeat(64))).toBe(true);
  });

  it("refuses 1 and 2 character slugs, which the API refuses", () => {
    expect(isProjectSlug("a")).toBe(false);
    expect(isProjectSlug("ab")).toBe(false);
  });

  it("refuses 65 characters, uppercase, dashes at the ends, and path-like values", () => {
    expect(isProjectSlug("a".repeat(65))).toBe(false);
    expect(isProjectSlug("Demo")).toBe(false);
    expect(isProjectSlug("-demo")).toBe(false);
    expect(isProjectSlug("demo-")).toBe(false);
    expect(isProjectSlug("../etc")).toBe(false);
    expect(isProjectSlug("")).toBe(false);
    expect(isProjectSlug(null)).toBe(false);
    expect(isProjectSlug(undefined)).toBe(false);
  });

  it("the live-update route uses the same rule", () => {
    expect(SLUG_PATTERN).toBe(PROJECT_SLUG_PATTERN);
    expect(SLUG_PATTERN.test("ab")).toBe(false);
  });
});
