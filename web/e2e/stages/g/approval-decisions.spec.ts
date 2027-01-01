// Stage G (phase 06, M5): the approval gate in front of the apply. Browser-visible IDs only: T5-01, T5-02, T5-03,
// T5-04, T5-05 and T5-09 (phase 06, Tests). The apply-workflow and API-only IDs (T5-06, T5-07, T5-08) are not here.
//
// The plan review page is built: /requests/{code}/plan shows the saved plan and the approve and reject decision (G02,
// G04), behind plan_and_approval. The approval route named in the plan (/approval) does not exist and is not used.
//
// Only the last test runs now, on the laptop stack (web 3000, API 8000): a request with no saved plan shows "No plan
// yet" and offers no decision. Nothing in the committed code writes a saved plan yet (the simulated plan run is a
// separate feature, logged as an open item in docs/INHERITED_GAPS.md), so the T5-xx tests below stay fixme. Each one
// names its skip reason. Do not weaken an assertion to make a test pass.
import { expect, test } from "@playwright/test";

// The plan review page of a request. The plan fixtures below do not exist yet.
const planPath = (project: string, code: string) => `/requests/${code}/plan?project=${project}`;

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
  test("G04 (no saved plan yet): the plan page says No plan yet and offers no approve or reject", async ({ page }) => {
    // Runs now against the laptop stack. req-81504260 is a CodeReady request on dummy-payments with no saved plan.
    await page.goto(planPath("dummy-payments", "req-81504260"));
    await expect(page.getByText("No plan yet", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Approve" })).toHaveCount(0);
    await expect(page.getByRole("form", { name: "Reject plan" })).toHaveCount(0);
  });

  // SKIP REASON (all tests below): no saved plan can be written yet. The simulated plan run that calls record_plan is not
  // built. The fixtures (FIXTURE above) are not written. Each test is re-enabled when the plan producer and fixtures land.

  test.fixme("T5-01: a UAT clean plan with no conflict, on a stack the policy allows, applies without an approval record", async ({
    page,
  }) => {
    // Also needs: the UAT auto-apply policy file (T-5.2) and the apply status view (T-5.4). Not in the committed code.
    await page.goto(planPath("proj-demo", FIXTURE.uatClean));
    await expect(page.getByText("Applied under the UAT auto-apply policy")).toBeVisible();
    await expect(page.getByText("No approval record was needed")).toBeVisible();
    await expect(page.getByRole("button", { name: "Approve" })).toHaveCount(0);
  });

  test.fixme("T5-02: an SBE target cannot be applied without an approval, and the page says so", async ({ page }) => {
    // Also needs: the apply gate that reads the approval record, and an Apply control on the plan page. Not built.
    await page.goto(planPath("proj-demo", FIXTURE.sbe));
    await expect(page.getByRole("alert").filter({ hasText: "Approval required" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Apply" })).toBeDisabled();
  });

  test.fixme("T5-03: an expired approval is refused at apply, and the page shows it as expired", async ({ page }) => {
    // Also needs: the approval expiry window (G2-3, owner item P-4) and the expired state on the plan page. The API
    // refuses an expired plan (plan_expired), but the page does not show an expired approval state yet.
    await page.goto(planPath("proj-demo", FIXTURE.expiredApproval));
    await expect(page.getByText("Approval expired")).toBeVisible();
    await expect(page.getByRole("button", { name: "Apply" })).toBeDisabled();
  });

  test.fixme("T5-04: an approval bound to plan hash A is refused for plan hash B, and the page shows both hashes", async ({
    page,
  }) => {
    // Also needs: the approved and current plan hash shown on the plan page (test ids approved-plan-hash and
    // current-plan-hash). The API binds approvals to the digest, but the page does not show both hashes yet.
    await page.goto(planPath("proj-demo", FIXTURE.planChanged));
    await expect(page.getByRole("alert").filter({ hasText: "Plan changed since approval" })).toBeVisible();
    await expect(page.getByTestId("approved-plan-hash")).not.toHaveText(await page.getByTestId("current-plan-hash").innerText());
    await expect(page.getByRole("button", { name: "Apply" })).toBeDisabled();
  });

  test.fixme("T5-05: when the branch moved after approval, the apply is refused and the page asks for a re-plan", async ({
    page,
  }) => {
    // Also needs: the commit check at apply (T-5.4, T-5.5) and a Re-plan link. Not built.
    await page.goto(planPath("proj-demo", FIXTURE.commitMoved));
    await expect(page.getByRole("alert").filter({ hasText: "Commit changed. Re-plan required." })).toBeVisible();
    await expect(page.getByRole("button", { name: "Apply" })).toBeDisabled();
    await expect(page.getByRole("link", { name: "Re-plan" })).toBeVisible();
  });

  test.fixme("T5-09: a plan with any replace needs an explicit approval, even on a UAT stack that auto-applies", async ({
    page,
  }) => {
    // Also needs: the replacement rule (T-5.7) and the UAT auto-apply policy (T-5.2). Not built.
    await page.goto(planPath("proj-demo", FIXTURE.uatReplace));
    await expect(page.getByText("Replacement: explicit approval required")).toBeVisible();
    await expect(page.getByText("Applied under the UAT auto-apply policy")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Approve" })).toBeVisible();
  });
});
