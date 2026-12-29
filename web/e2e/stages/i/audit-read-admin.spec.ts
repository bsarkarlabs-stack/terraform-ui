// Stage I (docs/design/stage-i-plan.md, T-SI-11): audit read access. The admin gets 200 in the API and sees the audit
// events on the page. Run with the API as e2e-admin (the default identity of `python -m tests.e2e.stack up`), or
// `python -m tests.e2e.stack identity admin`.
import { expect, test } from "@playwright/test";
import { API_URL, PROJECT, expectIdentity } from "../../acceptance/support";

test.describe("I-stage", { tag: "@stage-i" }, () => {
  test("T-SI-11: an admin reads the audit log, in the API and on the audit page", async ({ page, request }) => {
    await expectIdentity(request, "e2e-admin");

    const api = await request.get(`${API_URL}/api/v1/projects/${PROJECT}/audit`);
    expect(api.status(), "the API lets an admin read the audit log").toBe(200);

    await page.goto(`/audit?project=${PROJECT}`);
    await expect(page.getByRole("region", { name: "Audit events" })).toBeVisible();
  });
});
