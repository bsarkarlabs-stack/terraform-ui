import { describe, expect, it } from "vitest";
import nextConfig from "./next.config";

describe("next config (web security review, low item 4)", () => {
  it("turns off the X-Powered-By header", () => {
    expect(nextConfig.poweredByHeader).toBe(false);
  });

  // F4: /settings has its own page; it must not be redirected to a project that may not exist.
  it("has no redirect away from /settings", async () => {
    expect((await nextConfig.redirects?.()) ?? []).toEqual([]);
  });
});
