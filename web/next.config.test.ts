import { describe, expect, it } from "vitest";
import nextConfig from "./next.config";

describe("next config (web security review, low item 4)", () => {
  it("turns off the X-Powered-By header", () => {
    expect(nextConfig.poweredByHeader).toBe(false);
  });
});
