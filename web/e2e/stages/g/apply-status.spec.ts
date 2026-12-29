// Stage G (phase 06, M5): apply status, verification, audit and the per-key lock. Browser-visible IDs only: T5-10, T5-11
// and T5-12. T5-08 (apply uses the saved plan only) is a workflow check and is not here.
//
// Every test is test.fixme. The apply status view, the post-apply verification, the audit event types for approval and
// apply, and the per-key apply queue are not on main yet. Feature needed first is named on each test.
import { expect, test } from "@playwright/test";
import { PROJECT } from "../../acceptance/support";

// PENDING: the apply status route (Stage G, apply status view). Not on main. The deployments page exists, but it lists
// Stage C mock data and no apply runs.
const applyPath = (code: string) => `/requests/${code}/apply?project=${PROJECT}`;

// PENDING: fixtures from the Stage G stack driver. Not written yet.
const FIXTURE = {
  applied: "req-g-applied",
  firstRun: "req-g-lock-first",
  secondRun: "req-g-lock-second",
};

test.describe("G-stage", { tag: "@stage-g" }, () => {
  test.fixme("T5-10: after apply, the read-only verification of the subnet (exists, CIDR, AZ, route table) passes, with the run link", async ({
    page,
  }) => {
    // Feature needed first: post-apply verification (T-5.8) and the run link on the apply status view (T-5.9).
    await page.goto(applyPath(FIXTURE.applied));
    const verification = page.getByRole("region", { name: "Verification" });
    await expect(verification.getByText("Subnet exists with the approved CIDR")).toBeVisible();
    await expect(verification.getByText("Availability zone matches")).toBeVisible();
    await expect(verification.getByText("Route table associated")).toBeVisible();
    await expect(verification.getByRole("link", { name: /run/i })).toHaveAttribute("href", /actions\/runs\//);
  });

  test.fixme("T5-11: the audit page holds a complete chain for the apply: approval, apply start, apply result and verification, with run ID and commit", async ({
    page,
  }) => {
    // Feature needed first: the Stage G audit event types (T-5.9, migration decision P-13). The identity is the auditor,
    // because only auditors and admins read the audit log (see the Stage C audit specs).
    await page.goto(`/audit?project=${PROJECT}&request=${FIXTURE.applied}`);
    const events = page.getByRole("region", { name: "Audit events" });
    for (const action of ["approval.decided", "apply.started", "apply.result", "verification.result"]) {
      const row = events.getByRole("row").filter({ hasText: action }).first();
      await expect(row, `${action} must be in the audit trail`).toBeVisible();
      await expect(row, `${action} must carry the run ID`).toContainText(/run[- ]?\d+/i);
      await expect(row, `${action} must carry the commit`).toContainText(/[0-9a-f]{7,40}/);
    }
  });

  test.fixme("T5-12: a second apply on the same state key is queued, and the first apply is not cancelled", async ({
    page,
  }) => {
    // Feature needed first: the per-key lock and queue (T-5.10). The second run shows "Queued", the first keeps running.
    await page.goto(applyPath(FIXTURE.firstRun));
    await expect(page.getByText("Running")).toBeVisible();
    await page.goto(applyPath(FIXTURE.secondRun));
    await expect(page.getByText(/Queued behind run/)).toBeVisible();
    await page.goto(applyPath(FIXTURE.firstRun));
    await expect(page.getByText("Running")).toBeVisible();
    await expect(page.getByText("Cancelled")).toHaveCount(0);
  });
});
