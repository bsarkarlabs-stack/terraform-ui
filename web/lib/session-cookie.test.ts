import { describe, expect, it } from "vitest";
import { sessionValueFrom } from "./session-cookie";

describe("sessionValueFrom", () => {
  it("takes the session value and ignores the attributes", () => {
    expect(sessionValueFrom(["other=1; Path=/", "sbe_session=abc.def; Max-Age=28800; HttpOnly; Path=/"])).toBe("abc.def");
  });

  it("returns null when no session cookie was set", () => {
    expect(sessionValueFrom(["other=1; Path=/"])).toBeNull();
    expect(sessionValueFrom([])).toBeNull();
  });

  it("returns null for an empty session value", () => {
    expect(sessionValueFrom(["sbe_session=; Path=/"])).toBeNull();
  });
});
