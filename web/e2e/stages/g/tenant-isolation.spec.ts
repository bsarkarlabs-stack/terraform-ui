// Stage G (phase 06, S-04): tenant isolation re-tested for the approval, apply and import screens. Browser part only.
// A signed-in non-member of a project who opens that project's approval, apply or import URL gets the not-found state,
// and nothing from the project (its name, its request, its plan hash) is shown.
//
// test.fixme: the approval, apply and import screens are not on main. Until they land, those URLs are unknown routes and
// return 404 by themselves. That result proves nothing, so this test must also create a Stage G approval in the private
// project before it checks the URLs. The admin creates the project, then the stack runs as e2e-requester (see the T-C2
// spec in e2e/acceptance for the same pattern).
import { expect, test } from "@playwright/test";
import { API_URL, RUN, expectIdentity, stack } from "../../acceptance/support";

test.describe("G-stage", { tag: "@stage-g" }, () => {
  test.fixme("S-04: a non-member gets the not-found state on another project's approval, apply and import pages", async ({
    page,
    request,
  }) => {
    // Feature needed first: the Stage G approval, apply and import screens (G2, G5, apply status), and a Stage G
    // fixture that creates an approval in a project the requester is not a member of.
    test.setTimeout(180_000);
    await expectIdentity(request, "e2e-admin");

    const slug = `e2e-s04-${RUN}`.toLowerCase().replace(/[^a-z0-9-]/g, "").slice(0, 60);
    const name = `E2E S04 private ${RUN}`;
    const created = await request.post(`${API_URL}/api/v1/projects`, {
      data: { slug, name, description: "Only the admin who created it is a member." },
    });
    expect(created.status(), await created.text()).toBe(201);
    // PENDING: the Stage G fixture call that creates an approval in this project. Not written yet.

    let switched = false;
    try {
      stack(["identity", "requester"]);
      switched = true;
      await expectIdentity(request, "e2e-requester");

      for (const path of [
        `/requests/req-g-private/approval?project=${slug}`,
        `/requests/req-g-private/apply?project=${slug}`,
        `/requests/req-g-private/import?project=${slug}`,
      ]) {
        const response = await page.goto(path);
        if (response?.status() !== 404) {
          await expect(page.locator("main"), `${path} must show the not-found state`).toContainText("Project not found", {
            timeout: 15_000,
          });
        }
        const body = await page.locator("body").innerText();
        expect(body, `${path} must not show the project name`).not.toContain(name);
        expect(body, `${path} must not show a plan hash`).not.toMatch(/[0-9a-f]{64}/);
      }
    } finally {
      if (switched) stack(["identity", "admin"]);
    }
  });
});
