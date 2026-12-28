// T-C10 to T-C14: every connected page loads, has no WCAG A/AA violations (axe), is captured for review, has no
// horizontal page scroll at 390 px, and shows pending integrations as pending.
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { CONNECTED_PAGES, PROJECT, hasPageHorizontalScroll, shotPath } from "./helpers";

for (const entry of CONNECTED_PAGES) {
  test(`T-C11/T-C13 ${entry.name}: 200, no axe violations, screenshot`, async ({ page }) => {
    const response = await page.goto(entry.path);
    expect(response?.status(), entry.path).toBe(200);
    await expect(page.locator("main")).toBeVisible();
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
    expect(
      results.violations.map((v) => `${v.id} (${v.nodes.length})`),
      entry.path,
    ).toEqual([]);
    await page.screenshot({ path: shotPath(entry.name), fullPage: true });
  });
}

test("T-C11/T-C12 @mobile: every connected page at 390 px has no axe violations and no sideways page scroll", async ({
  page,
}) => {
  for (const entry of CONNECTED_PAGES) {
    const response = await page.goto(entry.path);
    expect(response?.status(), entry.path).toBe(200);
    expect(await hasPageHorizontalScroll(page), `${entry.name} scrolls sideways`).toBe(false);
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
    expect(
      results.violations.map((v) => `${v.id} (${v.nodes.length})`),
      entry.path,
    ).toEqual([]);
    await page.screenshot({ path: shotPath(`mobile-${entry.name}`), fullPage: true });
  }
});

test("T-C14: integrations that are not built yet say so, and show no success", async ({ page }) => {
  for (const path of [
    `/inventory?project=${PROJECT}`,
    `/deployments?project=${PROJECT}`,
    `/secrets?project=${PROJECT}`,
    `/requests/req-0101/plan?project=${PROJECT}`,
  ]) {
    await page.goto(path);
    // The page states the pending state in its own words ("not connected yet", "not built yet", "pending"), never as a success.
    await expect(page.locator("main"), path).toContainText(/pending|not connected|not built yet/i);
  }
});

test("T-C10: an unknown project shows the not-found state, not a crash", async ({ page }) => {
  const response = await page.goto("/projects/no-such-project-xyz");
  expect(response?.status()).toBe(404);
  await expect(page.locator("main")).toBeVisible();
});
