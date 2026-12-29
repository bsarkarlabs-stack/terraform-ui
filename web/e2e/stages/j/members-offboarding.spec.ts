// Stage J (docs/design/stage-j-plan.md section 3, T-J2-01, J.2): offboarding. A removed member loses access on the next
// request. Browser part only.
//
// STATUS: PROPOSED. The offboarding rule and the per-person identity mapping (J.2, auth.md option B) are PENDING OWNER
// CONFIRMATION. test.fixme: the members page on main can remove a member, but the offboarding rule (access ends on the
// next request, with no cache) and the test identity for a removed member are not built.
import { expect, test } from "@playwright/test";
import { PROJECT } from "../../acceptance/support";

test.describe("J-stage", { tag: "@stage-j" }, () => {
  test.fixme("T-J2-01: a removed member loses access on the next request: the project page refuses, with no cache in between", async ({
    page,
  }) => {
    // Feature needed first: the offboarding rule (J.2) and a test-only member identity that the admin removes during the
    // test. The member loads the project page once, the admin removes the member, then the member's next request refuses.
    await page.goto(`/projects/${PROJECT}`);
    await expect(page.getByRole("heading").first()).toBeVisible();

    // PENDING: the admin removal step (members page, as the admin identity, then an identity switch back to the member).
    // It is not written yet, because the offboarding rule that defines it is not decided. The check below is the outcome.
    await page.goto(`/projects/${PROJECT}`);
    await expect(page.locator("main")).toContainText("Project not found");
  });
});
