// Stage K browser checks for the activation preview (K04). Runs against the laptop stack (web 3000, API 8000), not the
// sbe-e2e stack, and does not use the stack driver:
//   E2E_BASE_URL=http://127.0.0.1:3000 E2E_API_URL=http://127.0.0.1:8000 \
//     npx playwright test --project=stages e2e/stages/k/k04-k05-localhost.spec.ts
// K04 reads the preview of an existing project and does not activate anything. It creates no project. The disconnect
// check (K05) lives in e2e/stages/k/k05-disconnect-localhost.spec.ts.
import { expect, test } from "@playwright/test";

test.describe("K04: activation preview (localhost)", () => {
  test("the activation page shows the routing preview and a link back to the project", async ({ page }) => {
    await page.goto("/projects/dummy-payments/activation");
    await expect(page.getByRole("heading", { name: "Project activation" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Routing preview" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Back to the project" })).toHaveAttribute(
      "href",
      /\/projects\/dummy-payments/,
    );
  });

  test("an unknown project gets the not-found state, not the preview", async ({ page }) => {
    await page.goto("/projects/e2e-no-such-project-k04/activation");
    await expect(page.getByText("Project not found")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Routing preview" })).toHaveCount(0);
  });
});
