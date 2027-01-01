// Withdrawal check (D-043) on the localhost build. It changes data, so it runs only on the disposable dummy-payments
// project and only for a request named in WITHDRAW_REQUEST. It refuses to run without E2E_DISPOSABLE=1.
//   E2E_DISPOSABLE=1 WITHDRAW_REQUEST=req-xxxxxxxx E2E_BASE_URL=http://127.0.0.1:3000 \
//     npx playwright test --project=stages e2e/stages/m/withdraw-localhost.spec.ts
// The "keep" test changes nothing. The "withdraw" test ends the request as Rejected; its history stays.
import { expect, test } from "@playwright/test";

const PROJECT = "dummy-payments";
const REQUEST = process.env.WITHDRAW_REQUEST ?? "";

test.beforeAll(() => {
  test.skip(process.env.E2E_DISPOSABLE !== "1", "Set E2E_DISPOSABLE=1 to run the withdrawal check.");
  test.skip(!/^req-[0-9a-f]{8}$/.test(REQUEST), "Set WITHDRAW_REQUEST to a disposable request code.");
});

test.describe("M: withdraw a request from its detail page (localhost)", () => {
  // The two tests share one request: keep first, then withdraw. Never in parallel.
  test.describe.configure({ mode: "serial" });

  test("keep leaves the request unchanged", async ({ page }) => {
    await page.goto(`/requests/${REQUEST}?project=${PROJECT}`);
    await expect(page.getByRole("heading", { name: "Withdraw" })).toBeVisible();
    await page.getByRole("button", { name: "Withdraw request" }).click();
    await expect(page.getByText("Withdraw this request?")).toBeVisible();
    await page.getByRole("button", { name: "Keep request" }).click();
    await expect(page.getByRole("button", { name: "Withdraw request" })).toBeVisible();
  });

  test("withdraw ends the request and the section goes away after reload", async ({ page }) => {
    await page.goto(`/requests/${REQUEST}?project=${PROJECT}`);
    await page.getByRole("button", { name: "Withdraw request" }).click();
    await page.getByLabel("Reason (optional)").fill("Withdrawal check from the localhost test run.");
    await page.getByRole("button", { name: "Yes, withdraw" }).click();
    await expect(page.getByTestId("withdraw-result")).toContainText("Request withdrawn");

    await page.reload();
    await expect(page.getByRole("heading", { name: "Withdraw" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Withdraw request" })).toHaveCount(0);
  });
});
