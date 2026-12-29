// T-D10-01 (phase 02d, D.10-1): the inventory page shows fixture items with their states, the filters narrow the list,
// and an item that cannot be confirmed carries the Unverified label. The pending panel stays, because the only run is a
// fixture run that did not succeed. Run with the API as e2e-admin (the default identity of `stack.py up`).
// Fixture rows come from api/tests/e2e/inventory_fixture.sql through the stack driver. No AWS call is made.
import { expect, test } from "@playwright/test";
import { API_URL, PROJECT, expectIdentity, stack } from "./support";

test.beforeAll(() => {
  stack(["seed-inventory"]);
});

test("T-D10-01: inventory shows fixture items with states, filters and the unverified label", async ({
  page,
  request,
}) => {
  await expectIdentity(request, "e2e-admin");

  const api = await request.get(`${API_URL}/api/v1/projects/${PROJECT}/inventory?target=unified-uat`);
  expect(api.status(), "the API answers for the fixture target").toBe(200);
  expect((await api.json()).items.length).toBeGreaterThanOrEqual(7);

  const response = await page.goto(`/inventory?project=${PROJECT}`);
  expect(response?.status()).toBe(200);
  const table = page.getByRole("region", { name: "Inventory items" });

  // Each fixture item shows its own state. The three status fields are shown separately in their columns.
  await expect(table.getByRole("row", { name: /e2e-app-subnet/ })).toContainText("Deployed");
  await expect(table.getByRole("row", { name: /e2e-app-subnet/ })).toContainText("Managed by Terraform");
  await expect(table.getByRole("row", { name: /e2e-shared-vpc/ })).toContainText("Unmanaged");
  await expect(table.getByRole("row", { name: /e2e-web-sg/ })).toContainText("Not deployed");
  await expect(table.getByRole("row", { name: /e2e-private-rt/ })).toContainText("Deployed");

  // The item that cannot be confirmed carries the explicit Unverified label, and is not shown as deployed.
  const unverified = table.getByRole("row", { name: /e2e-unverified/ });
  await expect(unverified).toContainText("Unverified");
  await expect(unverified).not.toContainText("Deployed");

  // The pending panel stays, with the true reason: the only run is partial and no run has succeeded.
  const panel = page.getByRole("status").filter({ hasText: "Discovery for Unified UAT" });
  await expect(panel).toContainText("The last run ended as partial (e2e_fixture)");
  await expect(panel).toContainText("No run has succeeded for this target yet");
  // Another target with no run at all keeps its own pending panel.
  await expect(page.getByRole("status").filter({ hasText: "Discovery for Client staging" })).toContainText(
    "No discovery run has been started for this target yet",
  );
});

test("T-D10-01: the filters narrow the list and the URL carries them", async ({ page, request }) => {
  await expectIdentity(request, "e2e-admin");
  await page.goto(`/inventory?project=${PROJECT}`);
  const table = page.getByRole("region", { name: "Inventory items" });

  await page.getByLabel("Deployment status", { exact: true }).selectOption("not_deployed");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page).toHaveURL(/deployment_status=not_deployed/);
  await expect(table.getByRole("row", { name: /e2e-web-sg/ })).toHaveCount(1);
  // Header row plus one matching item.
  await expect(table.getByRole("row")).toHaveCount(2);

  await page.getByLabel("Deployment status", { exact: true }).selectOption("");
  await page.getByLabel("Resource type", { exact: true }).selectOption("ami");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page).toHaveURL(/resource_type=ami/);
  await expect(table.getByRole("row")).toHaveCount(2);
  await expect(table.getByRole("row", { name: /e2e-base-ami/ })).toBeVisible();

  await page.getByLabel("Resource type", { exact: true }).selectOption("");
  await page.getByLabel("Deployment status", { exact: true }).selectOption("not_verified");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page).toHaveURL(/deployment_status=not_verified/);
  await expect(table.getByRole("row", { name: /e2e-unverified/ })).toContainText("Unverified");
  await expect(table.getByRole("row")).toHaveCount(2);
});
