// Stage I (docs/design/stage-i-plan.md, T-SI-11): audit read access. The auditor gets 200 in the API and sees the audit
// events on the page. Run this spec with the API started as e2e-auditor: `python -m tests.e2e.stack identity auditor`.
import { expect, test } from "@playwright/test";
import { API_URL, PROJECT, expectIdentity } from "../../acceptance/support";

test.describe("I-stage", { tag: "@stage-i" }, () => {
  test("T-SI-11: an auditor reads the audit log, in the API and on the audit page", async ({ page, request }) => {
    await expectIdentity(request, "e2e-auditor");

    const api = await request.get(`${API_URL}/api/v1/projects/${PROJECT}/audit`);
    expect(api.status(), "the API lets an auditor read the audit log").toBe(200);

    await page.goto(`/audit?project=${PROJECT}`);
    await expect(page.getByRole("region", { name: "Audit events" })).toBeVisible();
    await expect(page.getByRole("alert").filter({ hasText: "Not allowed for your role" })).toHaveCount(0);
  });
});
