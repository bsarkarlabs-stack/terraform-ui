// Stage G (docs/design/stage-g-plan.md G5 and G6, phase 06 "Terraform import: Stage G part"): human approval before the
// import runs, and ownership that changes to managed only after the state is verified. Browser-visible IDs: G-IMP-2,
// G-IMP-3 and G-IMP-4 (T-G-IMP-02, ownership unchanged until state verification passes).
//
// Every test is test.fixme. The import approval, the state verification step and the ownership label are not on main
// yet. The dashboard shows no ownership state today.
import { expect, test } from "@playwright/test";
import { PROJECT } from "../../acceptance/support";

// PENDING: the import approval route (Stage G5-4, same approval record as G2). Not on main.
const importApprovalPath = (code: string) => `/requests/${code}/approval?project=${PROJECT}`;
const inventoryPath = `/inventory?project=${PROJECT}`;

// PENDING: fixtures from the Stage G stack driver. Not written yet.
const FIXTURE = {
  approvedImport: "req-g-import-approved",
  verifiedImport: "req-g-import-verified",
  failedVerification: "req-g-import-verify-failed",
  resourceName: "aws_subnet.g_imported",
};

test.describe("G-stage", { tag: "@stage-g" }, () => {
  test.fixme("G-IMP-2: the import cannot run until a human approves it, and the approval shows the plan hash, commit and expiry", async ({
    page,
  }) => {
    // Feature needed first: the approval record for import (G5-4, G2-1 to G2-3). The approval binds the plan hash,
    // the commit and an expiry, exactly as for an apply.
    await page.goto(importApprovalPath(FIXTURE.approvedImport));
    await expect(page.getByTestId("approval-plan-hash")).toHaveText(/[0-9a-f]{64}/);
    await expect(page.getByTestId("approval-commit")).toHaveText(/[0-9a-f]{7,40}/);
    await expect(page.getByTestId("approval-expires-at")).toBeVisible();
    await expect(page.getByRole("button", { name: "Run import" })).toBeEnabled();

    await page.getByRole("button", { name: "Approve" }).click();
    await expect(page.getByText("Approved. The import can run.")).toBeVisible();
  });

  test.fixme("G-IMP-3: after the import runs, ownership becomes managed only once the state verification passes, and the history stays", async ({
    page,
  }) => {
    // Feature needed first: the state verification step (G6-1, G6-2) and the ownership label on the inventory.
    // The import has run, but verification is pending. Ownership must still read as not managed.
    await page.goto(inventoryPath);
    const row = page.getByRole("row").filter({ hasText: FIXTURE.resourceName });
    await expect(row.getByText("Ownership: not managed")).toBeVisible();
    await expect(row.getByText("Verification pending")).toBeVisible();

    // After verification passes, the same row changes to managed. Plan reference and commit are kept in the history.
    await page.goto(importApprovalPath(FIXTURE.verifiedImport));
    await expect(page.getByText("State verified")).toBeVisible();
    await page.goto(inventoryPath);
    const verified = page.getByRole("row").filter({ hasText: FIXTURE.resourceName });
    await expect(verified.getByText("Ownership: managed")).toBeVisible();
    await verified.getByRole("link", { name: "History" }).click();
    await expect(page.getByRole("region", { name: "Import history" })).toContainText(/plan/i);
    await expect(page.getByRole("region", { name: "Import history" })).toContainText(/[0-9a-f]{7,40}/);
  });

  test.fixme("T-G-IMP-02: when the state verification fails, ownership stays unchanged and the failure is shown", async ({
    page,
  }) => {
    // Feature needed first: the state verification step (G6-2) and its failed state (G6-1, T-G6-02).
    await page.goto(importApprovalPath(FIXTURE.failedVerification));
    await expect(page.getByText("State verification failed")).toBeVisible();
    await page.goto(inventoryPath);
    const row = page.getByRole("row").filter({ hasText: FIXTURE.resourceName });
    await expect(row.getByText("Ownership: not managed")).toBeVisible();
    await expect(row.getByText("Ownership: managed")).toHaveCount(0);
  });
});
