// T-C1, T-C3, T-C6 and the modify-reference rule, through the browser, against the live API.
// Live updates (SSE) are checked by the dashboard test at the end: a request made through the API must appear on the
// dashboard without a reload.
import { expect, test } from "@playwright/test";
import { API_URL, PROJECT } from "./helpers";

const RUN = Date.now().toString(36);

function newSubnetSummary(tag: string): string {
  return `E2E ${tag} ${RUN}${Math.floor(Math.random() * 1000)}`;
}

async function fillSubnetForm(page: import("@playwright/test").Page, summary: string) {
  // The target is named: the VPC selector is per target, and the seeded managed VPC is in unified-uat.
  await page.goto(`/requests/new?project=${PROJECT}&target=unified-uat&type=aws_subnet`);
  await page.getByLabel("Summary (required)").fill(summary);
  // The VPC comes from the inventory selector (D.10-3): the seeded managed VPC is chosen, never typed.
  const vpc = page.locator("select#field-vpc_id");
  await expect(vpc).toBeEnabled();
  await vpc.selectOption("vpc-mock-01");
  await page.locator("#field-cidr_block").fill(`10.${Math.floor(Math.random() * 200) + 20}.4.0/24`);
  await page.locator("#field-availability_zone").fill("mock-az-a");
}

test("T-C1: create a project, change its settings, reload: the values persist", async ({ page }) => {
  const slug = `e2e-${RUN}${Math.floor(Math.random() * 1000)}`;
  await page.goto("/projects/new");
  await page.getByLabel("Project name").fill(`E2E ${slug}`);
  await page.getByLabel("Short name (used in links)").fill(slug);
  await page.getByLabel("Description").fill("first description");
  await page.getByRole("button", { name: "Create project" }).click();
  await page.waitForURL(new RegExp(`/projects/${slug}`));

  await page.goto(`/projects/${slug}/settings`);
  await page.getByLabel("Description").fill("changed description");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText("Settings saved.")).toBeVisible();

  await page.reload();
  await expect(page.getByLabel("Description")).toHaveValue("changed description");
});

test("T-C3: submit a request from New change; it is in the list within 2 s, with no reload", async ({ page }) => {
  const summary = newSubnetSummary("list");
  await fillSubnetForm(page, summary);
  // The 2 s budget starts at submit, not at the fresh page load of the list.
  const submittedAt = Date.now();
  await page.getByRole("button", { name: "Create change request" }).click();
  await page.waitForURL(/\/requests\/req-/);

  await page.goto(`/requests?project=${PROJECT}`);
  // Playwright treats timeout 0 as no limit, so the remaining budget is never below 1 ms.
  const remaining = Math.max(1, 2000 - (Date.now() - submittedAt));
  await expect(page.getByText(summary)).toBeVisible({ timeout: remaining });
});

test("T-C3: a target with no VPC in its inventory offers none; the selector is disabled, with no typed input", async ({
  page,
}) => {
  // client-staging has no inventory items in the seed, so no VPC is eligible for it.
  await page.goto(`/requests/new?project=${PROJECT}&target=client-staging&type=aws_subnet`);
  const vpc = page.locator("select#field-vpc_id");
  await expect(vpc).toBeVisible();
  await expect(vpc).toBeDisabled();
  await expect(vpc.locator("option").first()).toHaveText("No values in the inventory for this target yet");
  await expect(page.locator("input#field-vpc_id")).toHaveCount(0);
});

test("T-C6: a double click sends one request, not two", async ({ page }) => {
  const summary = newSubnetSummary("double");
  await fillSubnetForm(page, summary);
  // Each submit is one browser POST to the form's server action on /requests/new. Count them, not only the rows.
  const submits: string[] = [];
  page.on("request", (req) => {
    if (req.method() === "POST" && new URL(req.url()).pathname === "/requests/new") submits.push(req.url());
  });
  await page.getByRole("button", { name: "Create change request" }).dblclick();
  await page.waitForURL(/\/requests\/req-/);
  expect(submits, "a double click must send exactly one POST").toHaveLength(1);

  await page.goto(`/requests?project=${PROJECT}`);
  await expect(page.getByText(summary)).toHaveCount(1);
});

test("C4-5: a modify request needs a typed reference of the right type, and a typed reference alone is refused (D7-1)", async ({
  page,
}) => {
  const summary = newSubnetSummary("modify");
  await fillSubnetForm(page, summary);
  await page.getByLabel("Modify an existing resource").check();

  // A typed reference alone is never enough (D.7). The form refuses it before the API is called, whatever its type.
  await page.getByLabel("Typed reference (Stage C fallback, unverified)").fill("aws_instance.web");
  await page.getByRole("button", { name: "Create modify request" }).click();
  await expect(page.getByText("A modify request must reference an inventory item of this target.")).toBeVisible();

  await page.getByLabel("Typed reference (Stage C fallback, unverified)").fill("aws_subnet.app_a");
  await page.getByRole("button", { name: "Create modify request" }).click();
  await expect(page.getByText("A modify request must reference an inventory item of this target.")).toBeVisible();
  await expect(page).not.toHaveURL(/\/requests\/req-/);
});

test("live: a request made through the API appears on the dashboard without a reload", async ({ page, request }) => {
  await page.goto(`/?project=${PROJECT}`);
  await expect(page.getByRole("status").filter({ hasText: /Live updates/ })).toContainText("Live updates on", {
    timeout: 15_000,
  });

  const summary = newSubnetSummary("live");
  const created = await request.post(`${API_URL}/api/v1/projects/${PROJECT}/requests`, {
    headers: { "Idempotency-Key": `live-${RUN}-${Math.floor(Math.random() * 1e6)}-key` },
    data: {
      target_key: "unified-uat",
      operation: "create",
      resource_type: "aws_subnet",
      summary,
      configuration: {
        vpc_id: "vpc-mock-01",
        cidr_block: `10.${Math.floor(Math.random() * 200) + 20}.9.0/24`,
        availability_zone: "mock-az-a",
      },
    },
  });
  expect(created.status()).toBe(201);
  await expect(page.getByText(summary)).toBeVisible({ timeout: 10_000 });
});
