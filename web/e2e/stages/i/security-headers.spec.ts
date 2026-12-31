// Stage I (docs/design/stage-i-plan.md, T-SI-15; SI-8.1): the security-header policy (Content Security Policy, frame
// ancestors, referrer policy) is on every web response, and the browser run shows no policy violation on the main pages.
//
// The policy is built per request in web/proxy.ts from web/lib/csp.ts (nonce plan in that file, I01-B). These tests
// check the emitted headers and the browser console. They have not been run on the acceptance stack yet: that run is
// pending for the independent browser check.
import { expect, test } from "@playwright/test";
import { CONNECTED_PAGES } from "../../helpers";

test.describe("I-stage", { tag: "@stage-i" }, () => {
  test("T-SI-15: every web response carries the Content-Security-Policy, frame-ancestors and referrer policy headers", async ({
    request,
  }) => {
    // The header check is on the document responses of the main pages.
    for (const { name, path } of CONNECTED_PAGES) {
      const response = await request.get(path);
      const headers = response.headers();
      expect(headers["content-security-policy"], `${name} must send a Content-Security-Policy`).toBeTruthy();
      expect(headers["content-security-policy"], `${name} must set frame-ancestors`).toContain("frame-ancestors");
      expect(headers["referrer-policy"], `${name} must send a referrer policy`).toBeTruthy();
    }
  });

  test("T-SI-15: the browser run shows no Content-Security-Policy violation on the main pages", async ({ page }) => {
    // The console must report no policy violation while each main page loads.
    const violations: string[] = [];
    page.on("console", (message) => {
      if (message.type() === "error" && /Content Security Policy|violates the following/i.test(message.text())) {
        violations.push(message.text());
      }
    });
    page.on("pageerror", (error) => {
      if (/Content Security Policy/i.test(error.message)) violations.push(error.message);
    });
    for (const { path } of CONNECTED_PAGES) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
    }
    expect(violations, "no CSP violation may be reported on the main pages").toEqual([]);
  });
});
