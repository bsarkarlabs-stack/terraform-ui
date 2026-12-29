// Stage G (phase 06, M5): the approval gate in front of the apply. Browser-visible IDs only: T5-01, T5-02, T5-03,
// T5-04, T5-05 and T5-09 (phase 06, Tests). The apply-workflow and API-only IDs (T5-06, T5-07, T5-08) are not here.
//
// Every test is test.fixme. The approval screens, the apply gate and the UAT auto-apply policy are not on main yet.
// The feature that must land first is named on each test. The request codes, routes and labels below are the planned
// ones; confirm them when the feature lands, and do not weaken an assertion to make a test pass.
import { expect, test } from "@playwright/test";
import { PROJECT } from "../../acceptance/support";

// PENDING: the approval page route (Stage G2, approval screens). Not on main.
const approvalPath = (code: string) => `/requests/${code}/approval?project=${PROJECT}`;

// PENDING: fixtures for the Stage G stack driver. Not written yet. One UAT request on a stack listed in the policy file,
// one SBE request, and one request per refusal case.
const FIXTURE = {
  uatClean: "req-g-uat-clean",
  sbe: "req-g-sbe",
  expiredApproval: "req-g-expired",
  planChanged: "req-g-plan-changed",
  commitMoved: "req-g-commit-moved",
  uatReplace: "req-g-uat-replace",
};

test.describe("G-stage", { tag: "@stage-g" }, () => {
  test.fixme("T5-01: a UAT clean plan with no conflict, on a stack the policy allows, applies without an approval record", async ({
    page,
  }) => {
    // Feature needed first: the UAT auto-apply policy file (T-5.2) and the apply status view (T-5.4).
    await page.goto(approvalPath(FIXTURE.uatClean));
    await expect(page.getByText("Applied under the UAT auto-apply policy")).toBeVisible();
    await expect(page.getByText("No approval record was needed")).toBeVisible();
    await expect(page.getByRole("button", { name: "Approve" })).toHaveCount(0);
  });

  test.fixme("T5-02: an SBE target cannot be applied without an approval, and the page says so", async ({ page }) => {
    // Feature needed first: the approval screen (G2) and the apply gate that reads the approval record.
    await page.goto(approvalPath(FIXTURE.sbe));
    await expect(page.getByRole("alert").filter({ hasText: "Approval required" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Apply" })).toBeDisabled();
  });

  test.fixme("T5-03: an expired approval is refused at apply, and the page shows it as expired", async ({ page }) => {
    // Feature needed first: the approval expiry window (G2-3, owner item P-4) and the expired state on the approval page.
    await page.goto(approvalPath(FIXTURE.expiredApproval));
    await expect(page.getByText("Approval expired")).toBeVisible();
    await expect(page.getByRole("button", { name: "Apply" })).toBeDisabled();
  });

  test.fixme("T5-04: an approval bound to plan hash A is refused for plan hash B, and the page shows both hashes", async ({
    page,
  }) => {
    // Feature needed first: plan-hash binding on the approval record (T-5.1, T-5.3). The approval is for the first plan;
    // a re-plan gives a different hash. The approval page shows the hash the approval covers and the current plan hash.
    await page.goto(approvalPath(FIXTURE.planChanged));
    await expect(page.getByRole("alert").filter({ hasText: "Plan changed since approval" })).toBeVisible();
    await expect(page.getByTestId("approved-plan-hash")).not.toHaveText(await page.getByTestId("current-plan-hash").innerText());
    await expect(page.getByRole("button", { name: "Apply" })).toBeDisabled();
  });

  test.fixme("T5-05: when the branch moved after approval, the apply is refused and the page asks for a re-plan", async ({
    page,
  }) => {
    // Feature needed first: the commit check at apply (T-5.4, T-5.5). The commit in the approval differs from the commit
    // on the branch. A re-plan is the only way forward.
    await page.goto(approvalPath(FIXTURE.commitMoved));
    await expect(page.getByRole("alert").filter({ hasText: "Commit changed. Re-plan required." })).toBeVisible();
    await expect(page.getByRole("button", { name: "Apply" })).toBeDisabled();
    await expect(page.getByRole("link", { name: "Re-plan" })).toBeVisible();
  });

  test.fixme("T5-09: a plan with any replace needs an explicit approval, even on a UAT stack that auto-applies", async ({
    page,
  }) => {
    // Feature needed first: the replacement rule (T-5.7) and the auto-apply policy (T-5.2). The UAT auto-apply is not
    // offered when the plan has a replace action, and the approval screen names the replacement.
    await page.goto(approvalPath(FIXTURE.uatReplace));
    await expect(page.getByText("Replacement: explicit approval required")).toBeVisible();
    await expect(page.getByText("Applied under the UAT auto-apply policy")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Approve" })).toBeVisible();
  });
});
