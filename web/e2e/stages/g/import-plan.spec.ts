// Stage G (docs/design/stage-g-plan.md G5 and phase 06, "Terraform import: Stage G part"): the import plan check before
// any execution. Browser-visible IDs: G-IMP-1 and G-IMP-4 (T-G-IMP-01, a destroy or replace is blocked).
//
// Every test is test.fixme. The import request, the import plan check and its blocked state are not on main yet.
import { expect, test } from "@playwright/test";
import { PROJECT } from "../../acceptance/support";

// PENDING: the import request route (Stage G5, import plan check). Not on main.
const importPath = (code: string) => `/requests/${code}/import?project=${PROJECT}`;

// PENDING: fixtures from the Stage G stack driver. Not written yet.
const FIXTURE = {
  importOnly: "req-g-import-only",
  importWithCreate: "req-g-import-create",
  importWithDestroy: "req-g-import-destroy",
  importWithReplace: "req-g-import-replace",
};

test.describe("G-stage", { tag: "@stage-g" }, () => {
  test.fixme("G-IMP-1: an import plan with only import blocks is checked and can run; any other change blocks the run", async ({
    page,
  }) => {
    // Feature needed first: the import plan check (G5-1) that runs in GitHub Actions and reports to the portal.
    await page.goto(importPath(FIXTURE.importOnly));
    await expect(page.getByText("Plan check passed: import blocks only")).toBeVisible();
    await expect(page.getByRole("button", { name: "Run import" })).toBeEnabled();

    await page.goto(importPath(FIXTURE.importWithCreate));
    await expect(page.getByRole("alert").filter({ hasText: "Blocked: the plan has a change other than an import" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Run import" })).toBeDisabled();
  });

  test.fixme("G-IMP-4 / T-G-IMP-01: an import plan with a destroy is blocked, and so is one with a replace", async ({ page }) => {
    // Feature needed first: the same plan check as G-IMP-1 (G5-1), with the destroy and replace rule.
    await page.goto(importPath(FIXTURE.importWithDestroy));
    await expect(page.getByRole("alert").filter({ hasText: "Blocked: destroy in the plan" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Run import" })).toBeDisabled();

    await page.goto(importPath(FIXTURE.importWithReplace));
    await expect(page.getByRole("alert").filter({ hasText: "Blocked: replace in the plan" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Run import" })).toBeDisabled();
  });
});
