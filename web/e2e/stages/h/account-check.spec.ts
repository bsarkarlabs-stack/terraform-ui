// Stage H (phase 07, secrets part, SEC-H1): before any plan in a pilot, the target account is verified (STS, expected
// account). A wrong account is refused and nothing runs (SEC-T03). Browser-visible part only.
//
// test.fixme: the account check is built on the H2 branch (stage-i/h2-account-check, 19 unit tests) but is not wired
// into the request flow on main (RECONCILED-2026-12-29, Stage I row). Wiring needs owner input O-1 and decision D4.
import { expect, test } from "@playwright/test";
import { PROJECT } from "../../acceptance/support";

test.describe("H-stage", { tag: "@stage-h" }, () => {
  test.fixme("SEC-H1: a pilot request whose target returns another AWS account is refused before any plan, and the page says nothing ran", async ({
    page,
  }) => {
    // Feature needed first: the H2 account check wired into the pilot request path (decision D4, owner input O-1). The
    // stub returns a different account for the pilot target.
    await page.goto(`/requests/new?project=${PROJECT}&target=unified-uat-wrong-account`);
    await page.getByRole("button", { name: "Submit request" }).click();

    await expect(page.getByRole("alert").filter({ hasText: "Wrong AWS account. Nothing was run." })).toBeVisible();
    await expect(page.getByText("Plan started")).toHaveCount(0);
    await expect(page.getByText("Plan: ")).toHaveCount(0);
  });
});
