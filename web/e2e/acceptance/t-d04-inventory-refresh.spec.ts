// T-D04 (phase 02d): drive inventory refresh and a provider failure during navigation. Verify stale data labels,
// import-only treatment, shared security-group impact and no cross-project bleed. TEST-ONLY.
//
// Runs against the sbe-e2e stack (web 127.0.0.1:13000, API 127.0.0.1:18000) as e2e-admin. Fixture rows come from
// api/tests/e2e/inventory_fixture.sql through the stack driver. No AWS call is made.
//
// Refresh target: proj-modify / unified-uat. That target has a connected account with no read role, so a run ends as
// failed (NotConfigured) before any AWS call. proj-demo / unified-uat has fixture rows and no account, so a start is
// refused with a visible error and the rows stay. Import-only AWS observations live on proj-demo.
//
// Browser run is held: images are stale and rebuild is not allowed in this task. Collect with --project=desktop.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { API_URL, PROJECT, expectIdentity, stack } from "./support";

const MODIFY_PROJECT = "proj-modify";
const TARGET = "unified-uat";
const TARGET_LABEL = "Unified UAT (uat)";

type InventoryItem = {
  id: string;
  identifier: string;
  name: string | null;
  target: string;
  stack: string | null;
  terraform_address: string | null;
  resource_type: string;
  ownership_status: string;
  observed_at: string;
  observed_run_id: string;
  freshness?: string;
  freshness_reason?: string | null;
  attributes: Record<string, string>;
};

type ItemImpact = {
  sharing: string;
  declared_users: string[];
  declared_users_read: boolean;
  declared_user_count: number | null;
  other_targets: string[];
  open_requests: { code: string }[];
};

type ImportEligibility = { status: string; reason: string | null; message: string | null };

test.beforeAll(() => {
  process.env.E2E_COMPOSE_PROJECT ??= "sbe-e2e";
  stack(["seed-inventory"]);
});

async function getJson<T>(request: APIRequestContext, path: string): Promise<T> {
  const response = await request.get(`${API_URL}/api/v1/projects${path}`);
  expect(response.status(), await response.text()).toBe(200);
  return (await response.json()) as T;
}

async function inventoryItems(request: APIRequestContext, slug: string, target = TARGET): Promise<InventoryItem[]> {
  const body = await getJson<{ items: InventoryItem[] }>(request, `/${slug}/inventory?target=${target}`);
  return body.items;
}

function itemNamed(items: InventoryItem[], name: string): InventoryItem {
  const found = items.find((item) => item.name === name);
  if (!found) throw new Error(`the fixture has no inventory item named ${name}`);
  return found;
}

function inventoryTable(page: Page) {
  return page.getByRole("region", { name: "Inventory items" });
}

function discoveryPanel(page: Page) {
  return page.getByRole("status").filter({ hasText: "Discovery for Unified UAT" });
}

async function expectNoSecrets(page: Page): Promise<void> {
  const text = await page.locator("main").innerText();
  expect(text).not.toMatch(/arn:|(?<!\d)\d{12}(?!\d)/i);
}

type DiscoveryRun = { id: string; target: string; status: string; error_code: string | null };

async function latestRun(request: APIRequestContext, slug: string): Promise<DiscoveryRun | undefined> {
  const body = await getJson<{ runs: DiscoveryRun[] }>(request, `/${slug}/discovery/runs`);
  return body.runs.find((run) => run.target === TARGET);
}

async function waitForFailedRefresh(request: APIRequestContext, slug: string, previousId: string | undefined): Promise<void> {
  await expect
    .poll(
      async () => {
        const latest = await latestRun(request, slug);
        if (!latest || latest.id === previousId) return "";
        return `${latest.status}:${latest.error_code ?? ""}`;
      },
      { timeout: 60_000 },
    )
    .toBe("failed:NotConfigured");
}

async function startRefreshFromPage(page: Page, request: APIRequestContext, slug: string): Promise<string | undefined> {
  const previousId = (await latestRun(request, slug))?.id;
  const button = page.getByRole("button", { name: `Run discovery for ${TARGET_LABEL}` });
  await expect(button).toBeEnabled();
  await button.click();
  const started = page.getByRole("status").filter({ hasText: "Discovery has started" });
  await expect(started).toHaveCount(1);
  await expect(started).toBeVisible();
  return previousId;
}

test("T-D04: a discovery refresh started from the inventory page keeps the last good rows", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");

  const before = await inventoryItems(request, MODIFY_PROJECT);
  expect(before.length).toBeGreaterThanOrEqual(2);
  const kept = before.map((item) => ({
    id: item.id,
    identifier: item.identifier,
    observed_at: item.observed_at,
    observed_run_id: item.observed_run_id,
  }));

  const response = await page.goto(`/inventory?project=${MODIFY_PROJECT}&target=${TARGET}`);
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("status").filter({ hasText: "Live updates on" })).toBeVisible({ timeout: 30_000 });
  await expect(inventoryTable(page).getByRole("row", { name: /e2e-modify-web-sg/ })).toBeVisible();
  await expect(inventoryTable(page).getByRole("row", { name: /e2e-modify-app-subnet/ })).toBeVisible();

  const previousId = await startRefreshFromPage(page, request, MODIFY_PROJECT);
  await waitForFailedRefresh(request, MODIFY_PROJECT, previousId);

  await expect(discoveryPanel(page)).toContainText("The last run ended as failed (NotConfigured)", { timeout: 60_000 });
  await expect(inventoryTable(page).getByRole("row", { name: /e2e-modify-web-sg/ })).toBeVisible();
  await expect(inventoryTable(page).getByRole("row", { name: /e2e-modify-app-subnet/ })).toBeVisible();

  const after = await inventoryItems(request, MODIFY_PROJECT);
  expect(after.map((item) => item.identifier).sort()).toEqual(before.map((item) => item.identifier).sort());
  for (const row of kept) {
    const now = after.find((item) => item.id === row.id);
    expect(now, `kept row ${row.identifier}`).toBeDefined();
    expect(now?.observed_at).toBe(row.observed_at);
    expect(now?.observed_run_id).toBe(row.observed_run_id);
  }
  await expectNoSecrets(page);
});

test("T-D04: a provider failure during navigation keeps last good data and shows a plain reason", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");

  const items = await inventoryItems(request, MODIFY_PROJECT);
  const group = itemNamed(items, "e2e-modify-web-sg");

  await page.goto(`/inventory?project=${MODIFY_PROJECT}&target=${TARGET}`);
  await expect(page.getByRole("status").filter({ hasText: "Live updates on" })).toBeVisible({ timeout: 30_000 });

  const previousId = await startRefreshFromPage(page, request, MODIFY_PROJECT);
  // Leave the list while the run is in flight, then come back. The last good row must still open.
  await page.goto(`/inventory/${group.id}?project=${MODIFY_PROJECT}`);
  await expect(page.getByRole("heading", { level: 1, name: "e2e-modify-web-sg" })).toBeVisible();
  await waitForFailedRefresh(request, MODIFY_PROJECT, previousId);

  await page.getByRole("link", { name: "Back to inventory" }).click();
  await expect(page).toHaveURL(new RegExp(`/inventory\\?project=${MODIFY_PROJECT}`));
  await expect(discoveryPanel(page)).toContainText("The last run ended as failed (NotConfigured)", { timeout: 60_000 });
  await expect(inventoryTable(page).getByRole("row", { name: /e2e-modify-web-sg/ })).toContainText("sg-e2e-modify-web");
  await expect(page.locator("main")).not.toContainText("UnauthorizedOperation");
  await expectNoSecrets(page);

  // A start on the demo target with no account is refused on the page, and the fixture rows stay.
  await page.goto(`/inventory?project=${PROJECT}&target=${TARGET}`);
  await page.getByRole("button", { name: `Run discovery for ${TARGET_LABEL}` }).click();
  await expect(
    page.getByRole("status").filter({
      hasText: "Discovery cannot start for this target. Check that an AWS account is connected to it, then try again.",
    }),
  ).toBeVisible();
  await expect(inventoryTable(page).getByRole("row", { name: /e2e-app-subnet/ })).toBeVisible();
});

test("T-D04: after a failed refresh the kept rows are labelled Stale", async ({ page, request }) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");

  await page.goto(`/inventory?project=${MODIFY_PROJECT}&target=${TARGET}`);
  await expect(page.getByRole("status").filter({ hasText: "Live updates on" })).toBeVisible({ timeout: 30_000 });
  const previousId = await startRefreshFromPage(page, request, MODIFY_PROJECT);
  await waitForFailedRefresh(request, MODIFY_PROJECT, previousId);

  const items = await inventoryItems(request, MODIFY_PROJECT);
  expect(items.length).toBeGreaterThanOrEqual(2);
  for (const item of items) {
    expect(item.freshness, item.identifier).toBe("stale");
    expect(item.freshness_reason, item.identifier).toBe("refresh_failed");
  }

  await page.goto(`/inventory?project=${MODIFY_PROJECT}&target=${TARGET}`);
  const table = inventoryTable(page);
  for (const name of ["e2e-modify-web-sg", "e2e-modify-app-subnet"]) {
    const row = table.getByRole("row", { name: new RegExp(name) });
    await expect(row).toContainText("Stale");
    await expect(row).toContainText("The latest refresh failed. This is older data.");
    await expect(row).not.toContainText("Current");
  }

  const group = itemNamed(items, "e2e-modify-web-sg");
  await page.goto(`/inventory/${group.id}?project=${MODIFY_PROJECT}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.locator("main")).toContainText("Stale");
  await expect(page.getByRole("status").filter({ hasText: "Stale" })).toContainText(
    "The latest refresh failed. This is older data.",
  );
  await expect(page.locator("main")).toContainText("Refresh the inventory before you rely on it.");
});

test("T-D04: AWS-only rows are import-only and cannot be changed from inventory", async ({ page, request }) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");

  const items = await inventoryItems(request, PROJECT);
  const awsOnly = itemNamed(items, "e2e-shared-vpc");
  const ami = itemNamed(items, "e2e-base-ami");
  const managed = itemNamed(items, "e2e-mock-vpc");
  expect(awsOnly.stack).toBeNull();
  expect(awsOnly.ownership_status).toBe("unmanaged");

  await page.goto(`/inventory?project=${PROJECT}&target=${TARGET}`);
  const table = inventoryTable(page);

  const vpcRow = table.getByRole("row", { name: /e2e-shared-vpc/ });
  await expect(vpcRow).toContainText("Import only");
  await expect(vpcRow).toContainText("AWS scan");
  await expect(vpcRow.getByRole("link", { name: "Request a change" })).toHaveCount(0);

  const amiRow = table.getByRole("row", { name: /e2e-base-ami/ });
  await expect(amiRow).toContainText("Import only");
  await expect(amiRow.getByRole("link", { name: "Request a change" })).toHaveCount(0);

  const managedRow = table.getByRole("row", { name: /e2e-mock-vpc/ });
  await expect(managedRow.getByRole("link", { name: "Request a change" })).toBeVisible();
  await expect(managedRow).not.toContainText("Import only");

  // Keyboard: the Source and impact link opens from the keyboard.
  const detailLink = vpcRow.getByRole("link", { name: "Source and impact of e2e-shared-vpc" });
  await detailLink.focus();
  await expect(detailLink).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(new RegExp(`/inventory/${awsOnly.id}`));
  await expect(page.locator("main")).toContainText("Import only");
  await expect(page.locator("main")).toContainText(
    "This item was seen in AWS and has no verified Terraform source, so it cannot be changed from here.",
  );
  await expect(page.getByRole("link", { name: "Request a change" })).toHaveCount(0);

  const eligibility = await getJson<ImportEligibility>(
    request,
    `/${PROJECT}/inventory/${awsOnly.id}/import-eligibility`,
  );
  if (eligibility.status === "eligible") {
    await expect(page.locator("main")).toContainText("It meets the conditions for a controlled import.");
  } else {
    await expect(page.locator("main")).toContainText(
      `It cannot be imported now: ${eligibility.message ?? "the import check could not be loaded"}.`,
    );
  }

  await page.goto(`/inventory/${ami.id}?project=${PROJECT}`);
  await expect(page.locator("main")).toContainText("Import only");
  await expect(page.getByRole("link", { name: "Request a change" })).toHaveCount(0);

  await page.goto(`/inventory/${managed.id}?project=${PROJECT}`);
  await expect(page.getByRole("link", { name: "Request a change" })).toBeVisible();
  await expect(page.locator("main")).not.toContainText("Import only");
});

test("T-D04: a security group impact preview lists what a change would touch", async ({ page, request }) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");

  const demoGroup = itemNamed(await inventoryItems(request, PROJECT), "e2e-managed-sg");
  const modifyGroup = itemNamed(await inventoryItems(request, MODIFY_PROJECT), "e2e-modify-web-sg");

  for (const [slug, group] of [
    [PROJECT, demoGroup],
    [MODIFY_PROJECT, modifyGroup],
  ] as const) {
    expect(Number(group.attributes.used_by_count ?? "0")).toBeGreaterThan(1);
    const impact = await getJson<ItemImpact>(request, `/${slug}/inventory/${group.id}/impact`);
    expect(impact.sharing).toBe("shared");

    await page.goto(`/inventory?project=${slug}&target=${TARGET}`);
    const row = inventoryTable(page).getByRole("row", { name: new RegExp(group.name ?? group.identifier) });
    await expect(row).toContainText("Shared");

    await page.goto(`/inventory/${group.id}?project=${slug}`);
    await expect(page.getByRole("heading", { name: "What a change would also touch" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Terraform resources that name this group" })).toBeVisible();
    await expect(page.locator("main")).not.toContainText(/unused/i);
    await expect(page.getByRole("status").filter({ hasText: "Shared:" })).toContainText(
      "a change here also affects what is listed below",
    );
    await expect(page.locator("main")).not.toContainText("Sharing unknown:");

    if (!impact.declared_users_read) {
      await expect(page.locator("main")).toContainText(
        "Not known. The Terraform source does not list users for this item.",
      );
    } else if (impact.declared_users.length === 0) {
      await expect(page.locator("main")).toContainText(
        "No resource in the same stack names it directly. Other stacks and indirect use are not checked.",
      );
    } else {
      for (const user of impact.declared_users) {
        await expect(page.locator("main")).toContainText(user);
      }
    }

    if (impact.other_targets.length === 0) {
      await expect(page.locator("main")).toContainText("None that you can open in this project.");
    } else {
      for (const target of impact.other_targets) {
        await expect(page.locator("main")).toContainText(target);
      }
    }
    await expectNoSecrets(page);
  }
});

test("T-D04: inventory and impact stay inside the selected project", async ({ page, request }) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");

  const demoItems = await inventoryItems(request, PROJECT);
  const modifyItems = await inventoryItems(request, MODIFY_PROJECT);
  const demoGroup = itemNamed(demoItems, "e2e-managed-sg");
  const modifyGroup = itemNamed(modifyItems, "e2e-modify-web-sg");
  expect(demoItems.some((item) => item.name === "e2e-modify-web-sg")).toBe(false);
  expect(modifyItems.some((item) => item.name === "e2e-app-subnet")).toBe(false);

  await page.goto(`/inventory?project=${PROJECT}&target=${TARGET}`);
  const demoTable = inventoryTable(page);
  await expect(demoTable.getByRole("row", { name: /e2e-app-subnet/ })).toBeVisible();
  await expect(demoTable.getByRole("row", { name: /e2e-modify-web-sg/ })).toHaveCount(0);
  await expect(demoTable.getByRole("row", { name: /e2e-modify-app-subnet/ })).toHaveCount(0);

  await page.goto(`/inventory?project=${MODIFY_PROJECT}&target=${TARGET}`);
  const modifyTable = inventoryTable(page);
  await expect(modifyTable.getByRole("row", { name: /e2e-modify-web-sg/ })).toBeVisible();
  await expect(modifyTable.getByRole("row", { name: /e2e-app-subnet/ })).toHaveCount(0);
  await expect(modifyTable.getByRole("row", { name: /e2e-shared-vpc/ })).toHaveCount(0);
  await expect(modifyTable.getByRole("row", { name: /e2e-mock-vpc/ })).toHaveCount(0);

  // A target that belongs to the other project is refused, with no rows from either project.
  await page.goto(`/inventory?project=${MODIFY_PROJECT}&target=client-sandbox`);
  await expect(page.getByText("This target is not in this project")).toBeVisible();
  await expect(page.getByRole("region", { name: "Inventory items" })).toHaveCount(0);
  await expect(page.locator("main")).not.toContainText("e2e-app-subnet");
  await expect(page.locator("main")).not.toContainText("e2e-modify-web-sg");

  const foreignItem = await page.goto(`/inventory/${demoGroup.id}?project=${MODIFY_PROJECT}`);
  expect(foreignItem?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.locator("main")).not.toContainText("e2e-managed-sg");
  await expect(page.locator("main")).not.toContainText("sg-e2e-managed");

  const foreignApi = await request.get(`${API_URL}/api/v1/projects/${MODIFY_PROJECT}/inventory/${demoGroup.id}`);
  expect(foreignApi.status()).toBe(404);
  const foreignImpact = await request.get(
    `${API_URL}/api/v1/projects/${MODIFY_PROJECT}/inventory/${demoGroup.id}/impact`,
  );
  expect(foreignImpact.status()).toBe(404);

  const demoImpact = await getJson<ItemImpact>(request, `/${PROJECT}/inventory/${demoGroup.id}/impact`);
  const modifyImpact = await getJson<ItemImpact>(request, `/${MODIFY_PROJECT}/inventory/${modifyGroup.id}/impact`);
  expect(demoImpact.other_targets).not.toContain("client-sandbox");
  expect(JSON.stringify(demoImpact)).not.toContain("e2e-modify");
  expect(JSON.stringify(modifyImpact)).not.toContain("e2e-managed-sg");
  expect(JSON.stringify(modifyImpact)).not.toContain(PROJECT);

  await page.goto(`/inventory/${modifyGroup.id}?project=${MODIFY_PROJECT}`);
  await expect(page.locator("main")).not.toContainText("e2e-managed-sg");
  await expect(page.locator("main")).not.toContainText("proj-demo");

  const unknown = await page.goto(`/inventory/not-a-uuid?project=${PROJECT}`);
  expect(unknown?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();

  // Filter form stays keyboard reachable after a project switch.
  await page.goto(`/inventory?project=${PROJECT}`);
  // The first focus can land on the server-rendered select before hydration replaces it, so retry until it sticks.
  await expect(async () => {
    await page.getByLabel("Target", { exact: true }).focus();
    await expect(page.getByLabel("Target", { exact: true })).toBeFocused({ timeout: 500 });
  }).toPass({ timeout: 10000 });
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Resource type", { exact: true })).toBeFocused();
});
