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

test("T-C9: the outcome filter narrows the audit events (Denied, then Allowed)", async ({ page, request }) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-auditor");

  await page.goto(`/audit?project=${PROJECT}`);
  const filter = page.getByRole("form", { name: "Filter audit events" });
  const events = page.getByRole("region", { name: "Audit events" });

  // The filter values are the stored outcomes (allowed, denied), see BUG-3.
  await filter.getByLabel("Outcome").selectOption("denied");
  await filter.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/outcome=denied/);
  await expect(events.getByRole("row").filter({ hasText: "access.denied" }).first(), "Denied must show the denied action")
    .toBeVisible();

  await filter.getByLabel("Outcome").selectOption("allowed");
  await filter.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/outcome=allowed/);
  await expect(events, "Allowed must show the events that were allowed").toBeVisible();
  await expect(events.getByRole("row").filter({ hasText: "access.denied" })).toHaveCount(0);
});

test("T-C9: the action, request code and date filters narrow the audit events", async ({ page, request }) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-auditor");
  const events = page.getByRole("region", { name: "Audit events" });
  const filter = page.getByRole("form", { name: "Filter audit events" });

  await page.goto(`/audit?project=${PROJECT}`);
  await filter.getByLabel("Action").fill("access.denied");
  await filter.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/action=access\.denied/);
  await expect(events.getByRole("row").filter({ hasText: "access.denied" }).first()).toBeVisible();
  await expect(events.getByRole("row").filter({ hasText: "allowed" })).toHaveCount(0);

  await filter.getByLabel("Action").fill("");
  await filter.getByLabel("Request code").fill("req-0101");
  await filter.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/request=req-0101/);
  await expect(events.getByRole("row").filter({ hasText: "access.denied" })).toHaveCount(0);

  await filter.getByLabel("Request code").fill("");
  await filter.getByLabel("To date").fill("2000-01-01");
  await filter.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/to=2000-01-01/);
  await expect(page.getByRole("region", { name: "Audit events" })).toHaveCount(0);
  await expect(page.getByText("No event matches this filter.")).toBeVisible();
});
