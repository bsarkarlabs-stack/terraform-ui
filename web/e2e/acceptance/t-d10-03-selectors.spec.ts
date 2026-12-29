// T-D10-03 (phase 02d, D.10-3): on the New change form, a field with a selector offers only inventory values (no typed
// input). The modify-from-row part is D.7 and is not tested here. Fixture rows come from api/tests/e2e/inventory_fixture.sql
// through the stack driver (no AWS call). Run with the API as e2e-admin.
import { expect, test } from "@playwright/test";
import { API_URL, PROJECT, expectIdentity, stack } from "./support";

test.beforeAll(() => {
  stack(["seed-inventory"]);
});

test("T-D10-03: a selector offers only the inventory values, and no typed input is shown for it", async ({
  page,
  request,
}) => {
  await expectIdentity(request, "e2e-admin");

  // The values the API serves for the vpc selector of this target: deployed and managed or unmanaged only.
  const selector = await request.get(`${API_URL}/api/v1/projects/${PROJECT}/targets/unified-uat/selectors/vpc`);
  expect(selector.status()).toBe(200);
  const apiValues = (await selector.json()).options.map((o: { value: string }) => o.value).sort();
  // The seeded managed test VPC (vpc-mock-01, owner decision) is offered next to the unmanaged shared VPC.
  expect(apiValues).toEqual(["vpc-e2e-shared", "vpc-mock-01"]);

  const response = await page.goto(`/requests/new?project=${PROJECT}&target=unified-uat&type=aws_subnet`);
  expect(response?.status()).toBe(200);

  const vpc = page.locator("select#field-vpc_id");
  await expect(vpc).toBeVisible();
  await expect(page.locator("input#field-vpc_id")).toHaveCount(0);

  // The select offers exactly the API's values, with the empty placeholder first.
  const offered = await vpc.locator("option").evaluateAll((options) =>
    options.map((option) => (option as HTMLOptionElement).value).filter((value) => value !== ""),
  );
  expect(offered.sort()).toEqual(apiValues);
  await expect(vpc.locator("option", { hasText: "e2e-shared-vpc" })).toHaveCount(1);
});
