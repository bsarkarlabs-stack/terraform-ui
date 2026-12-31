// T-C02 (browser part): the connected dashboard for both request origins, with no manual refresh. TEST-ONLY.
// Runs against the sbe-e2e stack (web 127.0.0.1:13000, API 127.0.0.1:18000), as the test identity e2e-admin.
// The Cursor side is the simulated MCP client of api/tests/e2e, not a real Cursor. No AWS call is made.
//
// Needs from api/tests/e2e:
// - `simulated_agent create <summary> <idempotency-key>`, which prints one JSON line {code, state, origin};
// - seed-inventory with the project proj-modify (e2e-admin is a member), its target unified-uat, an active stack
//   e2e-network with an active repository connection, and the managed items aws_security_group.web and aws_subnet.app of
//   that stack with a 40-hex source revision. The API stores no modify without all of these. They are kept out of
//   proj-demo, where a repository connection would refuse every claim and flows.spec.ts C4-5 needs no managed subnet.
// E2E_COMPOSE_PROJECT must name the stack, because seed-inventory has no default.
import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import {
  API_URL,
  PROJECT,
  RUN,
  createDashboardRequest,
  expectIdentity,
  newSummary,
  simulatedAgent,
  stack,
  subnetConfiguration,
} from "./support";

const MODIFY_PROJECT = "proj-modify";
const TARGET = "unified-uat";
const STACK = "e2e-network";

function liveStatus(page: Page) {
  return page.getByRole("status").filter({ hasText: /live updates/i });
}

async function expectLive(page: Page, timeout = 15_000): Promise<void> {
  await expect(liveStatus(page)).toHaveText("Live updates on", { timeout });
}

// Marks this page instance. A full reload clears the marker, so a kept marker proves there was none.
async function markPage(page: Page): Promise<void> {
  await page.evaluate(() => {
    (window as unknown as Record<string, unknown>).__t_c02_marker = "same-page";
  });
}

async function expectSamePage(page: Page): Promise<void> {
  const marker = await page.evaluate(() => (window as unknown as Record<string, unknown>).__t_c02_marker);
  expect(marker, "the page must not have been reloaded").toBe("same-page");
}

function requestRow(page: Page, code: string) {
  return page.getByRole("region", { name: "Recent change requests" }).getByRole("row").filter({ hasText: code });
}

async function getJson<T>(request: APIRequestContext, path: string): Promise<T> {
  const response = await request.get(`${API_URL}/api/v1/projects${path}`);
  expect(response.status(), await response.text()).toBe(200);
  return (await response.json()) as T;
}

test.beforeEach(async ({ request }) => {
  test.setTimeout(180_000);
  await expectIdentity(request, "e2e-admin");
});

test("T-C02: with no project in the URL, the dashboard follows its default project live", async ({ page, request }) => {
  // The default project is the first one the caller can see. Other specs create projects, so it is read, not assumed.
  const [project] = await getJson<{ slug: string; name: string }[]>(request, "");
  const targets = await getJson<{ key: string }[]>(request, `/${project.slug}/targets`);
  let target = targets[0]?.key;
  if (target === undefined) {
    const label = `acct-c02-${RUN}`.toLowerCase();
    const account = await request.post(`${API_URL}/api/v1/projects/${project.slug}/aws-accounts`, {
      data: { label, environment: "uat", account_ref: `${label}-ref`, read_role_ref: null },
    });
    expect(account.status(), await account.text()).toBe(201);
    target = `c02-${RUN}`.toLowerCase();
    const added = await request.post(`${API_URL}/api/v1/projects/${project.slug}/targets`, {
      data: { key: target, label: "T-C02 target", aws_account_label: label, environment: "uat", region_label: "eu-west-2" },
    });
    expect(added.status(), await added.text()).toBe(201);
  }

  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: project.name, exact: true })).toBeVisible();
  expect(new URL(page.url()).search, "the URL must name no project").toBe("");
  await expectLive(page);
  await markPage(page);

  const created = await request.post(`${API_URL}/api/v1/projects/${project.slug}/requests`, {
    headers: { "Idempotency-Key": `c02-default-${RUN}` },
    data: {
      target_key: target,
      operation: "create",
      resource_type: "aws_subnet",
      summary: newSummary("t-c02-default"),
      configuration: subnetConfiguration(),
    },
  });
  expect(created.status(), await created.text()).toBe(201);
  const code = ((await created.json()) as { code: string }).code;

  await expect(requestRow(page, code)).toHaveCount(1, { timeout: 15_000 });
  await expect(requestRow(page, code)).toContainText("Pending");
  await expectSamePage(page);
});

const ORIGINS: { origin: string; label: string; create: (request: APIRequestContext, summary: string) => Promise<string> }[] = [
  { origin: "dashboard", label: "Dashboard", create: createDashboardRequest },
  {
    origin: "cursor",
    label: "Cursor",
    create: async (_request, summary) => {
      const created = simulatedAgent(["create", summary, `c02-cursor-${RUN}-${Math.floor(Math.random() * 1e9)}`]);
      expect(created).toMatchObject({ state: "Pending", origin: "cursor" });
      return String(created.code);
    },
  },
];

for (const { origin, label, create } of ORIGINS) {
  test(`T-C02: a ${origin} request is created, claimed and submitted live, with an exact history`, async ({
    page,
    context,
    request,
  }) => {
    await page.goto(`/?project=${PROJECT}`);
    await expectLive(page);
    await markPage(page);

    // Created: one row, with its origin.
    const summary = newSummary(`t-c02-${origin}`);
    const code = await create(request, summary);
    const row = requestRow(page, code);
    await expect(row).toHaveCount(1, { timeout: 15_000 });
    await expect(row).toContainText(summary);
    await expect(row.getByRole("cell", { name: label, exact: true })).toBeVisible();
    await expect(row).toContainText("Pending");

    // A second page stays open on the request while the agent works on it.
    const detail = await context.newPage();
    await detail.goto(`/requests/${code}?project=${PROJECT}`);
    await expectLive(detail);
    await markPage(detail);
    const states = detail.getByRole("region", { name: "Request history" }).locator("tbody tr td:nth-child(4)");
    await expect(states).toHaveText(["Pending"]);

    // submit-diff claims the request, edits its workspace and submits the diff.
    expect(simulatedAgent(["submit-diff", code]).state).toBe("CodeReady");
    await expect(row).toContainText("Code ready", { timeout: 15_000 });
    await expect(states).toHaveText(["Pending", "Claimed", "Code ready"], { timeout: 15_000 });

    // A second request is only claimed, so the Claimed state itself is seen live.
    const claimedCode = await create(request, newSummary(`t-c02-${origin}-claim`));
    await expect(requestRow(page, claimedCode)).toContainText("Pending", { timeout: 15_000 });
    expect(simulatedAgent(["claim", claimedCode]).state).toBe("Claimed");
    await expect(requestRow(page, claimedCode)).toContainText("Claimed", { timeout: 15_000 });

    // Let late events settle: still one row per request, and no repeated history line.
    await page.waitForTimeout(3_000);
    await expect(row).toHaveCount(1);
    await expect(requestRow(page, claimedCode)).toHaveCount(1);
    await expect(states).toHaveText(["Pending", "Claimed", "Code ready"]);
    await expectSamePage(page);
    await expectSamePage(detail);

    // The submitted diff names the same origin.
    await detail.getByRole("navigation", { name: "Request sections" }).getByRole("link", { name: "Code diff" }).click();
    await expect(detail.getByRole("region", { name: "Changed files" })).toContainText("marker.tf");
    await expect(detail.getByText(`Request origin: ${label}.`)).toBeVisible();
    await expectSamePage(detail);
  });
}

test("T-C02: a page that rendered an error during an outage recovers by itself, with no new request", async ({ page }) => {
  test.setTimeout(300_000);
  await page.goto(`/?project=${PROJECT}`);
  await expectLive(page);
  await markPage(page);

  const main = page.locator("main");
  let apiStopped = false;
  try {
    stack(["stop-api"]);
    apiStopped = true;
    await expect(liveStatus(page)).toContainText("Reconnecting to live updates", { timeout: 45_000 });

    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Change requests" }).click();
    await page.waitForURL(/\/requests\?project=/, { timeout: 30_000 });
    await expect(main).toContainText("The platform API is not reachable", { timeout: 30_000 });

    stack(["start-api"]);
    apiStopped = false;

    // Nothing is created here. The page must replace its error after the stream is back.
    await expectLive(page, 90_000);
    await expect(main.getByRole("region", { name: "Change requests" })).toBeVisible({ timeout: 30_000 });
    await expect(main).not.toContainText("The platform API is not reachable");
    await expectSamePage(page);
  } finally {
    if (apiStopped) stack(["start-api"]);
  }
});

test.describe("T-C02: modify from the dashboard", () => {
  test.beforeAll(() => {
    stack(["seed-inventory"]);
  });

  // Opens the change form on the modify path, with the managed fixture item already chosen.
  async function openModify(page: Page, request: APIRequestContext, address: string) {
    const projects = await getJson<{ slug: string }[]>(request, "");
    expect(projects.map((project) => project.slug), "seed-inventory must add the modify project").toContain(MODIFY_PROJECT);
    const { items } = await getJson<{ items: { id: string; terraform_address: string | null; stack: string | null }[] }>(
      request,
      `/${MODIFY_PROJECT}/inventory?target=${TARGET}`,
    );
    const item = items.find((candidate) => candidate.terraform_address === address && candidate.stack === STACK);
    if (!item) throw new Error(`the fixture has no ${address} in stack ${STACK}`);
    const type = address.split(".")[0];
    await page.goto(
      `/requests/new?project=${MODIFY_PROJECT}&target=${TARGET}&type=${type}&operation=modify&item=${encodeURIComponent(item.id)}`,
    );
    const form = page.getByRole("form", { name: `New ${type} change` });
    await expect(form.locator("#f-item"), "the fixture item must be offered for a modify").toHaveValue(item.id);
    return form;
  }

  // Waits for the new request's page and returns what the API stored. DIAGNOSTIC: when the form shows an alert or a
  // field error instead, the test fails with the displayed text so the real refusal reason shows in the test output.
  async function storedRequest(page: Page, request: APIRequestContext, form?: Locator) {
    const navigated = page.waitForURL(/\/requests\/req-/).then(() => "navigated" as const);
    const refused = form
      ? form
          .locator("[role=alert], [id$='-error']")
          .first()
          .waitFor({ state: "visible", timeout: 30_000 })
          .then(() => "refused" as const, () => new Promise<never>(() => {}))
      : new Promise<never>(() => {});
    if ((await Promise.race([navigated, refused])) === "refused" && form) {
      const shown = (await form.locator("[role=alert]:visible, [id$='-error']:visible").allInnerTexts())
        .map((text) => text.trim())
        .filter(Boolean);
      throw new Error(`the form refused the submit instead of storing a request. Displayed: ${JSON.stringify(shown)}`);
    }
    const code = new URL(page.url()).pathname.split("/").pop() ?? "";
    await expect(page.getByRole("heading", { level: 1, name: code })).toBeVisible();
    return getJson<Record<string, unknown>>(request, `/${MODIFY_PROJECT}/requests/${code}`);
  }

  test("a security group port change is refused with the reason for broad ingress, then created", async ({
    page,
    request,
  }) => {
    const summary = newSummary("t-c02-group");
    const form = await openModify(page, request, "aws_security_group.web");
    await form.locator("#f-summary").fill(summary);
    await form.locator("#field-vpc_id").selectOption("vpc-mock-01");
    await form.locator("#field-group_name").fill("e2e-web-sg");
    await form.locator("#field-direction").selectOption("ingress");
    await form.locator("#field-protocol").selectOption("tcp");
    await form.locator("#field-from_port").fill("8443");
    await form.locator("#field-to_port").fill("8443");
    await form.locator("#field-cidr").fill("0.0.0.0/0");
    await form.locator("#field-affected_consumers").fill("E2E web service");
    // A change is reviewed first (A02), then submitted from the review step.
    const review = form.getByRole("button", { name: "Review modify request" });
    const submit = page.getByRole("region", { name: "Review the request" }).getByRole("button", { name: "Submit request" });
    await review.click();
    await submit.click();

    await expect(form.locator("#field-cidr-error")).toContainText("Broad ingress is denied");
    await expect(form.getByRole("alert")).toContainText("Broad ingress is denied");
    const listed = await getJson<{ summary: string }[]>(request, `/${MODIFY_PROJECT}/requests?limit=100`);
    expect(listed.filter((item) => item.summary === summary), "a refused change must store nothing").toEqual([]);

    await form.locator("#field-cidr").fill("10.10.0.0/16");
    await review.click();
    await submit.click();
    expect(await storedRequest(page, request)).toMatchObject({
      summary,
      origin: "dashboard",
      operation: "modify",
      resource_type: "aws_security_group",
      configuration: {
        resource_reference: "aws_security_group.web",
        vpc_id: "vpc-mock-01",
        from_port: 8443,
        to_port: 8443,
        cidr: "10.10.0.0/16",
      },
    });
  });

  test("a subnet modify sends only the new CIDR", async ({ page, request }) => {
    const summary = newSummary("t-c02-subnet");
    const cidr = subnetConfiguration().cidr_block;
    const form = await openModify(page, request, "aws_subnet.app");
    await form.locator("#f-summary").fill(summary);
    await form.locator("#field-cidr_block").fill(cidr);
    await form.getByRole("button", { name: "Review modify request" }).click();
    await page.getByRole("region", { name: "Review the request" }).getByRole("button", { name: "Submit request" }).click();

    const stored = await storedRequest(page, request, form);
    expect(stored).toMatchObject({ summary, operation: "modify", resource_type: "aws_subnet" });
    expect(stored.configuration).toEqual({
      cidr_block: cidr,
      resource_reference: "aws_subnet.app",
      reference_verified: true,
    });
  });
});
