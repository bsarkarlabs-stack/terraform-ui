// Stage K security browser specs (K-5, and the K-1 refusal as the browser shows it). TEST-ONLY.
// The API runs as the requester identity (e2e-requester, a project member with the requester role and not a platform
// admin). This file switches the stack to that identity in beforeAll and back to e2e-admin in afterAll:
//   npx playwright test --project=stages --grep @stage-k
// The project that the requester is not a member of is created by the admin first, before the switch.
import { expect, request as playwrightRequest, test } from "@playwright/test";
import { API_URL, PROJECT, RUN, expectIdentity, stack } from "../../acceptance/support";

const OTHER_NAME = `E2E k5 cross ${RUN}`;
const OTHER_SLUG = `e2e-k5-${RUN}`.toLowerCase().replace(/[^a-z0-9-]/g, "").slice(0, 60);

test.describe("K-stage security: onboarding and forms as a requester (K-5)", { tag: "@stage-k" }, () => {
  test.describe.configure({ mode: "serial" });

  test.beforeAll(async () => {
    test.setTimeout(900_000);
    // The admin creates the project the requester is not a member of. The stack still runs as the admin here.
    const ctx = await playwrightRequest.newContext();
    try {
      const created = await ctx.post(`${API_URL}/api/v1/projects`, {
        data: { slug: OTHER_SLUG, name: OTHER_NAME, description: "Not visible to the requester." },
      });
      expect(created.status(), await created.text()).toBe(201);
    } finally {
      await ctx.dispose();
    }
    stack(["identity", "requester"]);
  });

  test.afterAll(async () => {
    test.setTimeout(900_000);
    stack(["identity", "admin"]);
  });

  test("K-5 (T-K-01 browser): a requester cannot start project creation, and the form is not shown", async ({ page, request }) => {
    await expectIdentity(request, "e2e-requester");
    await page.goto(`/onboarding?step=project`);
    await expect(page.getByRole("alert").filter({ hasText: "Not allowed for your role" })).toBeVisible();
    await expect(page.getByText("You do not have permission to create a project.")).toBeVisible();
    await expect(page.getByRole("form", { name: "Create project form" })).toHaveCount(0);
  });

  test("K-5 (T-K-02 browser): a requester sees no add-member form on the members step, only the reason", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-requester");
    await page.goto(`/onboarding?step=members&project=${PROJECT}`);
    await expect(page.getByText("Only a project admin can add members. Ask one to add the team.")).toBeVisible();
    await expect(page.getByRole("form", { name: "Add member" })).toHaveCount(0);
  });

  test("K-5 (GAP-2 permission): a requester sees the environment table, and no target or stack form", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-requester");
    await page.goto(`/environments?project=${PROJECT}`);
    await expect(page.getByRole("region", { name: "Targets" })).toBeVisible();
    await expect(page.getByRole("form", { name: "Add environment target" })).toHaveCount(0);
    await expect(page.getByRole("form", { name: "Add stack" })).toHaveCount(0);
  });

  test("K-5: a requester sees no AWS account form on the accounts page", async ({ page, request }) => {
    await expectIdentity(request, "e2e-requester");
    await page.goto(`/accounts?project=${PROJECT}`);
    await expect(page.getByRole("form", { name: "Add AWS account reference" })).toHaveCount(0);
  });

  test("K-5 (cross-project): a project the requester is not a member of is not found on the wizard and the environments page", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-requester");
    await page.goto(`/onboarding?step=connect&project=${OTHER_SLUG}`);
    await expect(page.getByText("Project not found")).toBeVisible();
    await expect(page.getByText(OTHER_NAME)).toHaveCount(0);

    await page.goto(`/environments?project=${OTHER_SLUG}`);
    await expect(page.getByText("Project not found")).toBeVisible();
    await expect(page.getByRole("region", { name: "Targets" })).toHaveCount(0);
    await expect(page.getByText(OTHER_NAME)).toHaveCount(0);
  });
});
