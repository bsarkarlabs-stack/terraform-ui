// Stage J (docs/design/stage-j-plan.md section 3, J.1): company SSO for admin roles. Browser-visible IDs: T-J1-02 (the
// identity provider cannot be reached, so every admin route refuses), T-J1-03 (a mapped group gets admin; an unmapped
// group gets no role) and T-J1-04 (project isolation is unchanged: 404 on another project).
//
// STATUS: PROPOSED. The Stage J scope is PENDING OWNER CONFIRMATION (stage-j-plan.md section 5). No Stage J phase file
// exists yet. These specs are written test-first so the owner can see the browser expectations before J starts.
// The whole file is test.fixme: there is no company identity provider, no OIDC validation and no group mapping on main.
import { expect, test } from "@playwright/test";
import { PROJECT } from "../../acceptance/support";

const ADMIN_ROUTES = [`/users?project=${PROJECT}`, `/projects/${PROJECT}/settings`, `/audit?project=${PROJECT}`];

test.describe("J-stage", { tag: "@stage-j" }, () => {
  test.fixme("T-J1-02: when the identity provider cannot be reached, every admin route refuses and nothing is served anonymously", async ({
    page,
  }) => {
    // Feature needed first: the OIDC validation with fail-closed behaviour (J.1). The test stops the stub issuer, then
    // opens each admin route. Anonymous access outside APP_ENV=local must not be possible.
    for (const path of ADMIN_ROUTES) {
      const response = await page.goto(path);
      expect(response?.status(), `${path} must refuse while the identity provider is down`).not.toBe(200);
      await expect(page.getByRole("alert")).toBeVisible();
    }
  });

  test.fixme("T-J1-03: a user in a group mapped to admin gets admin rights on the project; a user in an unmapped group gets no role", async ({
    page,
  }) => {
    // Feature needed first: the group-to-role mapping (J.1, owner decision on the mapping). Two stub-issuer identities:
    // the first step runs as the user in the mapped group (admin rights), the second as the user in an unmapped group
    // (no role). The stub issuer switches the identity between the two steps.
    await page.goto(`/users?project=${PROJECT}`);
    await expect(page.getByRole("button", { name: "Invite user" })).toBeEnabled();

    // Unmapped group: the settings route is refused.
    await page.goto(`/projects/${PROJECT}/settings`);
    await expect(page.getByRole("alert").filter({ hasText: "Not allowed for your role" })).toBeVisible();
  });

  test.fixme("T-J1-04: project isolation is unchanged under SSO: a user from project A gets the not-found state on project B", async ({
    page,
  }) => {
    // Feature needed first: SSO identities in the test stack. The stub-issuer user is a member of project A only.
    // Project B's name must not appear.
    const otherProject = "proj-b-private";
    await page.goto(`/projects/${otherProject}`);
    await expect(page.locator("main")).toContainText("Project not found");
    const body = await page.locator("body").innerText();
    expect(body).not.toContain("proj-b-private");
  });
});
