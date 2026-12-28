// T-C8: an authenticated project member who is not an auditor (role requester) gets the 403 state on the audit page.
// Run this spec with the API started as e2e-requester: `python -m tests.e2e.stack identity requester`.
import { expect, test } from "@playwright/test";
import { API_URL, PROJECT, expectIdentity } from "./support";

test("T-C8: the audit page shows the forbidden state to a non-auditor, and no audit rows", async ({ page, request }) => {
  await expectIdentity(request, "e2e-requester");

  const api = await request.get(`${API_URL}/api/v1/projects/${PROJECT}/audit`);
  expect(api.status(), "the API refuses the audit log to a requester").toBe(403);

  const response = await page.goto(`/audit?project=${PROJECT}`);
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("alert").filter({ hasText: "Not allowed for your role" })).toBeVisible();
  await expect(page.getByText("You do not have permission to read the audit log.")).toBeVisible();
  await expect(page.getByRole("region", { name: "Audit events" })).toHaveCount(0);
  await expect(page.getByRole("form", { name: "Filter audit events" })).toHaveCount(0);
});
