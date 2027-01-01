// Stage H browser checks for the dedicated EC2 pilot eligibility page (H02, flag ec2_pilot). Synthetic facts only:
// the check is read-only and writes nothing, so these specs change no data. Runs against the laptop stack:
//   E2E_BASE_URL=http://127.0.0.1:3000 npx playwright test --project=stages e2e/stages/h/h02-ec2-pilot-localhost.spec.ts
import { expect, test } from "@playwright/test";

const PROJECT = "dummy-payments";

test.describe("H02: dedicated EC2 pilot eligibility (localhost)", () => {
  test("the pilot page shows the eligibility form with its labelled fields", async ({ page }) => {
    await page.goto(`/projects/${PROJECT}/ec2-pilot`);
    await expect(page.getByRole("heading", { name: "Dedicated EC2 pilot" })).toBeVisible();
    const form = page.getByRole("form", { name: "EC2 pilot eligibility" });
    await expect(form.getByLabel("Stack directory")).toBeVisible();
    await expect(form.getByLabel("Region")).toBeVisible();
    await expect(form.getByLabel(/Subnet CIDR/)).toBeVisible();
    await expect(form.getByRole("checkbox", { name: "Encrypted root volume" })).toBeVisible();
    await expect(form.getByRole("button", { name: "Check eligibility" })).toBeEnabled();
  });

  test("a check with the default values returns a simulated, read-only result", async ({ page }) => {
    await page.goto(`/projects/${PROJECT}/ec2-pilot`);
    await page.getByRole("button", { name: "Check eligibility" }).click();
    await expect(page.getByText(/Simulated result\. Read-only\./)).toBeVisible();
    await expect(
      page.getByRole("heading", { name: /Eligible for a Cursor patch \(simulated\)|Not eligible/ }),
    ).toBeVisible();
  });

  test("a subnet CIDR outside the synthetic VPC is refused with the next action stop", async ({ page }) => {
    await page.goto(`/projects/${PROJECT}/ec2-pilot`);
    await page.getByLabel(/Subnet CIDR/).fill("192.168.250.0/24");
    await page.getByRole("button", { name: "Check eligibility" }).click();
    await expect(page.getByRole("heading", { name: "Not eligible" })).toBeVisible();
    await expect(page.getByText("Next action: stop.")).toBeVisible();
  });
});
