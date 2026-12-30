// T-D10-03 (phase 02d, D.10-3): on the New change form, a field with a selector offers only inventory values (no typed
// input). Fixture rows come from api/tests/e2e/inventory_fixture.sql through the stack driver (no AWS call). Run with the
// API as e2e-admin.
// DEF-10: the fixture run is partial, so no fixture item has a verified deployment. The create-form selector therefore
// offers nothing, while the modify path still offers the Git-defined item as a configuration-only change (S4).
import { expect, test } from "@playwright/test";
import { API_URL, PROJECT, expectIdentity, stack } from "./support";

test.beforeAll(() => {
  stack(["seed-inventory"]);
});

test("T-D10-03: a selector offers only verified inventory values, and no typed input is shown for it", async ({
  page,
  request,
}) => {
  await expectIdentity(request, "e2e-admin");

  // The API offers only deployed values, and the fixture deployment is not verified (its run is partial).
  const selector = await request.get(`${API_URL}/api/v1/projects/${PROJECT}/targets/unified-uat/selectors/subnet`);
  expect(selector.status()).toBe(200);
  const apiValues = (await selector.json()).options.map((o: { value: string }) => o.value).sort();
  expect(apiValues).toEqual([]);

  const response = await page.goto(`/requests/new?project=${PROJECT}&target=unified-uat&type=aws_instance`);
  expect(response?.status()).toBe(200);

  const subnet = page.locator("select#field-subnet_id");
  await expect(subnet).toBeVisible();
  await expect(page.locator("input#field-subnet_id")).toHaveCount(0);

  // The select offers exactly the API's values (none), with only the empty placeholder.
  const offered = await subnet.locator("option").evaluateAll((options) =>
    options.map((option) => (option as HTMLOptionElement).value).filter((value) => value !== ""),
  );
  expect(offered.sort()).toEqual(apiValues);
  await expect(subnet.locator("option", { hasText: "e2e-shared-vpc" })).toHaveCount(0);
  await expect(subnet.locator("option", { hasText: "e2e-mock-vpc" })).toHaveCount(0);
});

test("T-D10-03: the modify path offers the Git-defined fixture item as a configuration-only change", async ({
  page,
  request,
}) => {
  await expectIdentity(request, "e2e-admin");

  // Configuration-only items need no deployed status. The Git-defined fixture VPC keeps its stack and address.
  const list = await request.get(`${API_URL}/api/v1/projects/${PROJECT}/inventory?target=unified-uat`);
  expect(list.status()).toBe(200);
  const items = (await list.json()).items as Array<{ id: string; identifier: string; deployment_status: string }>;
  const mock = items.find((item) => item.identifier === "vpc-mock-01");
  if (!mock) throw new Error("the Git-defined fixture item is missing from the inventory");
  expect(mock.deployment_status).toBe("not_verified");

  // The inventory row carries the modify link.
  await page.goto(`/inventory?project=${PROJECT}`);
  const table = page.getByRole("region", { name: "Inventory items" });
  await expect(table.getByRole("row", { name: /e2e-mock-vpc/ }).getByRole("link", { name: "Request a change" })).toBeVisible();

  // The change form offers it as a configuration-only change, with no deployed value needed.
  await page.goto(`/requests/new?project=${PROJECT}&target=unified-uat&type=aws_vpc&operation=modify&item=${mock.id}`);
  const choice = page.locator("select#f-item");
  await expect(choice).toBeEnabled();
  await expect(choice.locator("option", { hasText: "e2e-mock-vpc (vpc-mock-01)" })).toContainText(
    "configuration-only change",
  );
});
