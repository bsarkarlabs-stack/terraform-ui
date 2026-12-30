// T-C10 to T-C14: every connected page loads, has no WCAG A/AA violations (axe), is captured for review, and shows
// pending integrations as pending. The @mobile 390 px case is optional and out of scope for this release (D-026).
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { CONNECTED_PAGES, PROJECT, hasPageHorizontalScroll, shotPath } from "./helpers";

// T-C13 (visual review) is partial in .claude/tasks/t-c13-visual-review.md: 17 of 18 rows were reviewed, with PASS 15,
// DEFECT 2 (rows 7 and 14) and MISSING 1 (row 18). This spec checks axe rules and captures screenshots. It does not
// review them visually, so it does not close T-C13.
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

// Words a success message would use. The inventory table names "Deployed" as a state for verified rows and its legend
// defines it, so the inventory page is checked through its status and alert regions only. The other pages are checked
// across the whole main element.
const SUCCESS_TEXT = /\b(deployed|succeeded|success)\b/i;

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

    const scope = path.startsWith("/inventory")
      ? page.locator("main [role='status'], main [role='alert']")
      : page.locator("main");
    const shown = await scope.allInnerTexts();
    // "No run has succeeded for this target yet" is a pending/failure sentence. Strip it so SUCCESS_TEXT still
    // fails the test when a real success word (deployed, succeeded, success) remains.
    const withoutPending = shown.join("\n").replace(/No run has succeeded for this target yet\.?/gi, "");
    expect(withoutPending, `${path} shows a success message`).not.toMatch(SUCCESS_TEXT);
  }
});

test("T-C10: an unknown project shows the not-found state, not a crash", async ({ page }) => {
  const response = await page.goto("/projects/no-such-project-xyz");
  expect(response?.status()).toBe(404);
  await expect(page.locator("main")).toBeVisible();
});
