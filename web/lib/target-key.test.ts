import { describe, expect, it } from "vitest";
import { TARGET_KEY_PATTERN } from "./target-key";

describe("target key shape", () => {
  it("accepts letters, digits, dashes and underscores, 1 to 64 characters", () => {
    expect(TARGET_KEY_PATTERN.test("unified-uat")).toBe(true);
    expect(TARGET_KEY_PATTERN.test("a")).toBe(true);
    expect(TARGET_KEY_PATTERN.test("a".repeat(64))).toBe(true);
  });

  it("refuses an empty key, a leading dash, 65 characters and path characters", () => {
    expect(TARGET_KEY_PATTERN.test("")).toBe(false);
    expect(TARGET_KEY_PATTERN.test("-target")).toBe(false);
    expect(TARGET_KEY_PATTERN.test("a".repeat(65))).toBe(false);
    expect(TARGET_KEY_PATTERN.test("../x")).toBe(false);
  });
});
