// Read-only localhost checks for the I03 MCP token rotation page and the J01 background-job page. They only load the pages
// and look at them. The rotate button is never pressed (rotating changes the live MCP token), and no job is queued or
// cancelled. Runs against the laptop stack (web 3000, API 8000):
//   E2E_BASE_URL=http://127.0.0.1:3000 E2E_API_URL=http://127.0.0.1:8000 \
//     npx playwright test --project=stages e2e/stages/i/i03-j01-localhost.spec.ts
import { expect, test } from "@playwright/test";

const PROJECT = "dummy-payments";
const REQUEST = "req-81504260";

test.describe("I03: MCP token rotation page (localhost, read only)", () => {
  test("the page shows the rotate form and no new token before any rotation", async ({ page }) => {
    const response = await page.goto(`/platform/mcp-token?project=${PROJECT}`);
    expect(response?.status()).toBe(200);
    await expect(page.getByRole("heading", { name: "MCP token" })).toBeVisible();
    const form = page.getByRole("form", { name: "Rotate the MCP token" });
    await expect(form).toBeVisible();
    await expect(form.getByRole("button", { name: "Rotate token" })).toBeVisible();
    await expect(page.locator("#new-token-title")).toHaveCount(0);
  });
});

test.describe("J01: background job page (localhost, read only)", () => {
  test("the request's background page loads and shows no load error", async ({ page }) => {
    const response = await page.goto(`/requests/${REQUEST}/background?project=${PROJECT}`);
    expect(response?.status()).toBe(200);
    await expect(page.getByText("This request could not be loaded", { exact: false })).toHaveCount(0);
    await expect(page.getByRole("heading").first()).toBeVisible();
  });
});
