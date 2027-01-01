// Stage H browser checks for the subnet pilot on the private subnet form (H01, flag subnet_pilot). The subnet form is
// the catalog page /catalog/subnet. The review only plans the change (simulated, read-only); nothing is submitted.
// Runs against the laptop stack, on proj-demo / unified-uat, the target that has a registered VPC:
//   E2E_BASE_URL=http://127.0.0.1:3000 npx playwright test --project=stages e2e/stages/h/h01-subnet-pilot-localhost.spec.ts
import { expect, test } from "@playwright/test";

const SUBNET_PAGE = "/catalog/subnet?project=proj-demo&target=unified-uat";

test.describe("H01: subnet pilot on the private subnet form (localhost)", () => {
  test("the subnet form lists the VPC of the target and the fields for one subnet", async ({ page }) => {
    await page.goto(SUBNET_PAGE);
    const form = page.getByRole("form", { name: "Subnet request" });
    await expect(form).toBeVisible();
    await expect(form.getByLabel("VPC")).toContainText("mock-main-vpc");
    await expect(form.getByLabel("Subnet name")).toBeVisible();
    await expect(form.getByLabel("CIDR block")).toBeVisible();
    await expect(form.getByLabel("Availability zone")).toBeVisible();
    await expect(form.getByLabel("Route table")).toBeVisible();
  });

  test("reviewing a single private subnet shows the pilot's planned change and the tfvars preview", async ({ page }) => {
    await page.goto(SUBNET_PAGE);
    const form = page.getByRole("form", { name: "Subnet request" });
    await form.getByLabel("Summary (required)").fill("H01 localhost subnet pilot check (simulated)");
    await form.getByRole("button", { name: "Review request" }).click();
    await expect(page.getByText("Planned change")).toBeVisible();
    await expect(page.getByRole("region", { name: "terraform.tfvars preview" })).toBeVisible();
  });

  test("an empty summary is refused before any review, and the pilot does not plan a change", async ({ page }) => {
    await page.goto(SUBNET_PAGE);
    const form = page.getByRole("form", { name: "Subnet request" });
    await form.getByRole("button", { name: "Review request" }).click();
    await expect(page.getByText("Planned change")).toHaveCount(0);
    await expect(page.getByRole("region", { name: "terraform.tfvars preview" })).toHaveCount(0);
  });
});
