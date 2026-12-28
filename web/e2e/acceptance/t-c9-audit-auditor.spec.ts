// T-C9: an auditor sees the audit events, and the filters work.
// Run these specs with the API started as e2e-auditor: `python -m tests.e2e.stack identity auditor`.
// The spec first makes one refused action (a create by the auditor, which the API refuses with 403 and audits), so
// the log has a refused event to find.
import { expect, test } from "@playwright/test";
import { API_URL, PROJECT, expectIdentity } from "./support";

test("T-C9: an auditor sees the audit events, including the refused action", async ({ page, request }) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-auditor");

  const refused = await request.post(`${API_URL}/api/v1/projects/${PROJECT}/requests`, {
    headers: { "Idempotency-Key": `e2e-auditor-refused-${Date.now()}` },
    data: {
      target_key: "unified-uat",
      operation: "create",
      resource_type: "aws_subnet",
      summary: "E2E T-C9 refused by design (auditor cannot create)",
      configuration: { vpc_id: "vpc-mock-01", cidr_block: "10.250.250.0/24", availability_zone: "mock-az-a" },
    },
  });
  expect(refused.status(), "the auditor must not be allowed to create a request").toBe(403);

  await page.goto(`/audit?project=${PROJECT}`);
  const events = page.getByRole("region", { name: "Audit events" });
  await expect(events).toBeVisible();
  await expect(events.getByRole("row").filter({ hasText: "access.denied" }).first()).toBeVisible();
});

test("T-C9: the outcome filter narrows the audit events (Refused, then OK)", async ({ page, request }) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-auditor");

  await page.goto(`/audit?project=${PROJECT}`);
  const filter = page.getByRole("form", { name: "Filter audit events" });
  const events = page.getByRole("region", { name: "Audit events" });

  await filter.getByLabel("Outcome").selectOption("refused");
  await filter.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/outcome=refused/);
  await expect(events.getByRole("row").filter({ hasText: "access.denied" }).first(), "Refused must show the refused action")
    .toBeVisible();

  await filter.getByLabel("Outcome").selectOption("ok");
  await filter.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/outcome=ok/);
  await expect(events, "OK must show the events that were allowed").toBeVisible();
  await expect(events.getByRole("row").filter({ hasText: "access.denied" })).toHaveCount(0);
});
