// Stage J (docs/design/stage-j-plan.md section 3, J.7): new client onboarding. Browser-visible IDs: T-J7-01 (two clients
// share no state key, role, credential or audit namespace; a request from client A cannot read client B) and T-J7-02
// (a client onboarding run creates its separate repository, state and role references, and refuses a duplicate client
// name). T-J7-02's repository and AWS parts are real-system checks and stay "built, awaiting real test".
//
// STATUS: PROPOSED. Stage J scope is PENDING OWNER CONFIRMATION (stage-j-plan.md section 5, question 7). There is no
// client onboarding screen on main. Every test is test.fixme.
import { expect, test } from "@playwright/test";

// PENDING: two stub clients, created by the onboarding run. Names are fixtures only.
const CLIENT_A = "client-a-stub";
const CLIENT_B = "client-b-stub";

test.describe("J-stage", { tag: "@stage-j" }, () => {
  test.fixme("T-J7-01: a user of client A cannot open client B's project, audit or inventory pages, and client B's name is not shown", async ({
    page,
  }) => {
    // Feature needed first: the per-client namespace (J.7) on top of the project isolation already on main (T-C2).
    await page.goto(`/projects/${CLIENT_B}`);
    await expect(page.locator("main")).toContainText("Project not found");
    await page.goto(`/audit?project=${CLIENT_B}`);
    await expect(page.getByRole("region", { name: "Audit events" })).toHaveCount(0);
    await page.goto(`/inventory?project=${CLIENT_B}`);
    await expect(page.locator("body")).not.toContainText(CLIENT_B);
  });

  test.fixme("T-J7-02: the onboarding form creates the client's own repository, state and role references, and refuses a duplicate client name", async ({
    page,
  }) => {
    // Feature needed first: the client onboarding screen and run (J.7). The repository, state and role parts run against
    // stubs in the test stack; real GitHub and AWS parts are built, awaiting real test (owner setup).
    await page.goto("/projects/new");
    await page.getByLabel("Client name").fill(CLIENT_A);
    await page.getByRole("button", { name: "Onboard client" }).click();
    await expect(page.getByText("Repository, state and role references created")).toBeVisible();

    await page.goto("/projects/new");
    await page.getByLabel("Client name").fill(CLIENT_A);
    await page.getByRole("button", { name: "Onboard client" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "A client with this name already exists" })).toBeVisible();
  });
});
