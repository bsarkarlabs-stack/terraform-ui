// Stage I (docs/design/stage-i-plan.md, T-SI-11): audit read access. The viewer and the requester get 403; the admin and
// the auditor get 200. This file holds the requester case, which runs now (the audit page is on main).
// Run this spec with the API started as e2e-requester: `python -m tests.e2e.stack identity requester`.
// expectIdentity refuses any other identity, so a wrong run fails at its first line and reports nothing.
import { expect, test } from "@playwright/test";
import { API_URL, PROJECT, expectIdentity } from "../../acceptance/support";

test.describe("I-stage", { tag: "@stage-i" }, () => {
  test("T-SI-11: a requester is refused the audit read, in the API and on the audit page", async ({ page, request }) => {
    await expectIdentity(request, "e2e-requester");

    const api = await request.get(`${API_URL}/api/v1/projects/${PROJECT}/audit`);
    expect(api.status(), "the API refuses the audit log to a requester").toBe(403);

    const response = await page.goto(`/audit?project=${PROJECT}`);
    expect(response?.status()).toBe(200);
    await expect(page.getByRole("alert").filter({ hasText: "Not allowed for your role" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Audit events" })).toHaveCount(0);
  });

  test.fixme("T-SI-11: a viewer is refused the audit read, in the API and on the audit page", async ({ page, request }) => {
    // Feature needed first: a viewer test identity. The stack driver (api/tests/e2e/stack.py, IDENTITIES) and the seed
    // file (api/tests/e2e/seed_e2e_identities.sql) hold only requester, auditor and admin. A test-only viewer identity
    // is added to the test compose override, not to application code.
    await expectIdentity(request, "e2e-viewer");

    const api = await request.get(`${API_URL}/api/v1/projects/${PROJECT}/audit`);
    expect(api.status()).toBe(403);

    await page.goto(`/audit?project=${PROJECT}`);
    await expect(page.getByRole("alert").filter({ hasText: "Not allowed for your role" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Audit events" })).toHaveCount(0);
  });
});
