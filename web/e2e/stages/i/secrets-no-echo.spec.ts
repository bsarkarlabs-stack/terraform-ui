// Stage I (T-SI-13, browser part): a sentinel secret value never appears in what the browser shows.
// Write-only entry returns a fingerprint only. Playwright is run by the browser tester, not by the developer.
import { expect, test } from "@playwright/test";
import { CONNECTED_PAGES } from "../../helpers";

const SENTINEL = "SBE-SENTINEL-DO-NOT-SHOW-7f3a9c";

test.describe("I-stage", { tag: "@stage-i" }, () => {
  test("T-SI-13: the sentinel in the aws_secrets_manager stub is absent from every connected page the browser renders", async ({
    page,
  }) => {
    const secretsPath = CONNECTED_PAGES.find((entry) => entry.name === "secrets")?.path ?? "/secrets";
    await page.goto(secretsPath);
    const valueField = page.locator("#secret-value");
    if ((await valueField.count()) > 0) {
      await page.locator("#secret-reference").fill("e2e-sentinel");
      await valueField.fill(SENTINEL);
      await page.getByRole("button", { name: "Store secret" }).click();
      await expect(page.locator("body")).not.toContainText(SENTINEL);
    }

    for (const { name, path } of CONNECTED_PAGES) {
      const response = await page.goto(path);
      expect(response?.status(), `${name} must load`).toBeLessThan(500);
      const body = await page.locator("body").innerText();
      expect(body, `${name} must not show the secret value`).not.toContain(SENTINEL);
      const html = await page.content();
      expect(html, `${name} must not carry the secret value in the HTML`).not.toContain(SENTINEL);
    }
  });
});
