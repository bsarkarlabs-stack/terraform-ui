// GAP-2 (web part): the environment target and stack forms on the Environments page, checked against the TEST-ONLY
// mock of the platform API (gap2-mock-api.ts). No Docker stack, database, AWS or GitHub call is made. The mock follows
// the GAP-1 contract confirmed on gap/backend-followup (f551fcc).
//
// How to run (both values are the caller's choice; they must not be 13000 or 18000, the sbe-e2e stack ports):
//   1. Build and start the web app with the mock as its API:
//        API_BASE_URL=http://127.0.0.1:3401 npx next start -p 3400
//   2. Run the spec with the same mock port and the web app's address:
//        GAP2_MOCK_API_PORT=3401 E2E_BASE_URL=http://127.0.0.1:3400 npx playwright test gap2-target-stack-forms
// Without GAP2_MOCK_API_PORT every test in this file is skipped, so the stack runs never reach the mock.
// It runs under the desktop project. The mobile-acceptance project is optional and out of scope for this release (D-026).
import { expect, test, type Locator, type Page } from "@playwright/test";
import { freshScenario, MOCK_PROJECT, startMockApi, type MockApi, type MockTarget } from "./gap2-mock-api";

const PORT = Number(process.env.GAP2_MOCK_API_PORT ?? "0");
const ENVIRONMENTS = `/environments?project=${MOCK_PROJECT}`;
const UAT_NETWORK: MockTarget = {
  key: "uat-network",
  label: "UAT network",
  environment: "uat",
  region_label: "eu-west-2",
  status: "active",
};

const DUPLICATE_TARGET = "An environment target with this key already exists in this project. Choose another key.";
const DUPLICATE_STACK =
  "A stack for this environment target and folder, or with this state key reference, already exists in this project.";

let mock: MockApi;

test.describe.configure({ mode: "serial" });

test.beforeAll(async () => {
  if (PORT) mock = await startMockApi(PORT);
});

test.afterAll(async () => {
  await mock?.close();
});

test.beforeEach(() => {
  test.skip(!PORT, "Set GAP2_MOCK_API_PORT and start the web app with API_BASE_URL at the mock (see the header).");
  Object.assign(mock.scenario, freshScenario());
});

function targetForm(page: Page): Locator {
  return page.getByRole("form", { name: "Add environment target" });
}

function stackForm(page: Page): Locator {
  return page.getByRole("form", { name: "Add stack" });
}

// The field wrapper holds the control, its label and the error text, so an error is checked next to its own field.
function fieldIn(page: Page, form: Locator, label: string): Locator {
  return form.locator(".field").filter({ has: page.getByLabel(label, { exact: true }) });
}

async function fillTarget(form: Locator, key: string, label: string, region: string): Promise<void> {
  await form.getByLabel("Target key", { exact: true }).fill(key);
  await form.getByLabel("Target label", { exact: true }).fill(label);
  await form.getByLabel("Region", { exact: true }).fill(region);
}

test("empty: with no AWS account reference, the target form is replaced by a link to add one", async ({ page }) => {
  mock.scenario.accounts = [];
  mock.scenario.targets = [UAT_NETWORK];
  await page.goto(ENVIRONMENTS);
  await expect(page.getByRole("heading", { name: "No AWS account reference yet" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open AWS accounts" })).toHaveAttribute(
    "href",
    `/accounts?project=${MOCK_PROJECT}`,
  );
  await expect(targetForm(page)).toHaveCount(0);
  // The stack form still works: a target exists.
  await expect(stackForm(page)).toBeVisible();
});

test("empty: with no environment target, the stack form is replaced by a message", async ({ page }) => {
  mock.scenario.targets = [];
  await page.goto(ENVIRONMENTS);
  await expect(page.getByRole("heading", { name: "No environment target yet" })).toBeVisible();
  await expect(stackForm(page)).toHaveCount(0);
  await expect(targetForm(page)).toBeVisible();
});

test("error: AWS account references that cannot be loaded show the error state, and the page still renders", async ({
  page,
}) => {
  mock.scenario.accounts = "error";
  mock.scenario.targets = [UAT_NETWORK];
  await page.goto(ENVIRONMENTS);
  await expect(page.getByText("AWS account references could not be loaded. Try again in a moment.")).toBeVisible();
  await expect(targetForm(page)).toHaveCount(0);
  await expect(page.getByRole("row", { name: /UAT network/ })).toBeVisible();
  await expect(stackForm(page)).toBeVisible();
});

test("validation: a key with capitals is refused next to its field, and no target is sent", async ({ page }) => {
  mock.scenario.targets = [UAT_NETWORK];
  await page.goto(ENVIRONMENTS);
  const form = targetForm(page);
  await fillTarget(form, "UAT_Network", "Staging network", "eu-west-2");
  await form.getByRole("button", { name: "Add environment target", exact: true }).click();

  await expect(
    fieldIn(page, form, "Target key").getByText("Use lowercase letters, digits and hyphens, such as uat-network."),
  ).toBeVisible();
  await expect(form.getByLabel("Target key", { exact: true })).toHaveAttribute("aria-invalid", "true");
  await expect(form.getByRole("alert")).toHaveText("Fix the highlighted fields.");
  expect(mock.scenario.targets).toHaveLength(1);
});

test("validation: an invalid region is refused next to its field, and no target is sent", async ({ page }) => {
  mock.scenario.targets = [UAT_NETWORK];
  await page.goto(ENVIRONMENTS);
  const form = targetForm(page);
  await fillTarget(form, "staging-network", "Staging network", "london");
  await form.getByRole("button", { name: "Add environment target", exact: true }).click();

  await expect(fieldIn(page, form, "Region").getByText("Use an AWS region name, such as eu-west-2.")).toBeVisible();
  await expect(form.getByLabel("Region", { exact: true })).toHaveAttribute("aria-invalid", "true");
  await expect(form.getByRole("alert")).toHaveText("Fix the highlighted fields.");
  expect(mock.scenario.targets).toHaveLength(1);
});

test("success: a valid target is added, the status says so, and the table shows it without a full reload", async ({
  page,
}) => {
  mock.scenario.targets = [UAT_NETWORK];
  await page.goto(ENVIRONMENTS);
  // A marker on the window: it survives only if the page was not reloaded.
  await page.evaluate(() => {
    (window as unknown as { gap2Marker?: string }).gap2Marker = "kept";
  });

  const form = targetForm(page);
  await fillTarget(form, "staging-network", "Staging network", "eu-west-2");
  await form.getByRole("button", { name: "Add environment target", exact: true }).click();

  await expect(form.getByRole("status")).toHaveText("Environment target added.");
  await expect(page.getByRole("row", { name: /Staging network/ })).toBeVisible();
  await expect(form.getByLabel("Target key", { exact: true })).toHaveValue("");
  expect(await page.evaluate(() => (window as unknown as { gap2Marker?: string }).gap2Marker)).toBe("kept");
  expect(mock.scenario.targets.map((t) => t.key)).toContain("staging-network");
});

test("conflict: a duplicate key (409, string detail) is a form message, and no field is marked", async ({ page }) => {
  mock.scenario.targets = [UAT_NETWORK];
  await page.goto(ENVIRONMENTS);
  const form = targetForm(page);
  await fillTarget(form, "uat-network", "UAT network again", "eu-west-2");
  await form.getByRole("button", { name: "Add environment target", exact: true }).click();

  await expect(form.getByRole("alert")).toHaveText(DUPLICATE_TARGET);
  await expect(form.getByLabel("Target key", { exact: true })).not.toHaveAttribute("aria-invalid", "true");
  expect(mock.scenario.targets).toHaveLength(1);
});

test("refusal: an AWS account reference the API does not know (400 object detail) is shown next to its field", async ({
  page,
}) => {
  mock.scenario.targets = [UAT_NETWORK];
  await page.goto(ENVIRONMENTS);
  // The option was offered at load time; the account is gone by the time the form is sent.
  mock.scenario.accounts = ["other-account"];
  const form = targetForm(page);
  await fillTarget(form, "staging-network", "Staging network", "eu-west-2");
  await form.getByRole("button", { name: "Add environment target", exact: true }).click();

  await expect(fieldIn(page, form, "AWS account reference").getByText("Check this value.")).toBeVisible();
  await expect(form.getByRole("alert")).toHaveText("The platform did not accept these values.");
  expect(mock.scenario.targets).toHaveLength(1);
});

test("refusal: a 422 for an unknown field shows the generic message, never the raw body", async ({ page }) => {
  mock.scenario.targets = [UAT_NETWORK];
  mock.scenario.postTarget = {
    status: 422,
    body: { detail: [{ loc: ["body", "state_key_ref"], msg: "Extra inputs are not permitted", type: "extra_forbidden" }] },
  };
  await page.goto(ENVIRONMENTS);
  const form = targetForm(page);
  await fillTarget(form, "staging-network", "Staging network", "eu-west-2");
  await form.getByRole("button", { name: "Add environment target", exact: true }).click();

  await expect(form.getByRole("alert")).toHaveText("The platform did not accept these values.");
  await expect(form).not.toContainText("extra_forbidden");
  await expect(form).not.toContainText("Extra inputs are not permitted");
});

test("permission: a member sees no forms, and the table is still there", async ({ page }) => {
  mock.scenario.role = "member";
  mock.scenario.targets = [UAT_NETWORK];
  await page.goto(ENVIRONMENTS);
  await expect(page.getByRole("row", { name: /UAT network/ })).toBeVisible();
  await expect(targetForm(page)).toHaveCount(0);
  await expect(stackForm(page)).toHaveCount(0);
});

test("permission: a 403 on save shows the role message above the form", async ({ page }) => {
  mock.scenario.targets = [UAT_NETWORK];
  mock.scenario.postTarget = { status: 403, body: { detail: "Forbidden" } };
  await page.goto(ENVIRONMENTS);
  const form = targetForm(page);
  await fillTarget(form, "staging-network", "Staging network", "eu-west-2");
  await form.getByRole("button", { name: "Add environment target", exact: true }).click();

  await expect(form.getByRole("alert")).toHaveText("Your role in this project does not allow adding an environment target.");
});

test("stack success: a root stack is added to the chosen target, with a repository", async ({ page }) => {
  mock.scenario.targets = [UAT_NETWORK];
  await page.goto(ENVIRONMENTS);
  const form = stackForm(page);
  await form.getByLabel("Source folder", { exact: true }).fill("stacks/network");
  await form.getByLabel("Repository (optional)", { exact: true }).selectOption("platform-terraform");
  await form.getByRole("button", { name: "Add stack", exact: true }).click();

  await expect(form.getByRole("status")).toHaveText("Stack added.");
  await expect(form.getByLabel("Source folder", { exact: true })).toHaveValue("");
  expect(mock.scenario.stacks).toEqual([
    { target_key: "uat-network", source_dir: "stacks/network", state_key_ref: null, status: "active" },
  ]);
});

test("stack validation: a folder that climbs out of the source is refused next to its field", async ({ page }) => {
  mock.scenario.targets = [UAT_NETWORK];
  await page.goto(ENVIRONMENTS);
  const form = stackForm(page);
  await form.getByLabel("Source folder", { exact: true }).fill("../outside");
  await form.getByRole("button", { name: "Add stack", exact: true }).click();

  await expect(
    fieldIn(page, form, "Source folder").getByText("Use a folder inside the source, such as stacks/network."),
  ).toBeVisible();
  await expect(form.getByLabel("Source folder", { exact: true })).toHaveAttribute("aria-invalid", "true");
  expect(mock.scenario.stacks).toHaveLength(0);
});

test("stack refusal: a folder that is not a root stack of the verified source shows the API's reason", async ({
  page,
}) => {
  mock.scenario.targets = [UAT_NETWORK];
  const reason = "The folder is not a root stack of the verified source.";
  mock.scenario.postStack = { status: 400, body: { detail: { field: "source_dir", reason } } };
  await page.goto(ENVIRONMENTS);
  const form = stackForm(page);
  await form.getByLabel("Source folder", { exact: true }).fill("stacks/missing");
  await form.getByRole("button", { name: "Add stack", exact: true }).click();

  await expect(fieldIn(page, form, "Source folder").getByText("Check this value.")).toBeVisible();
  await expect(form.getByRole("alert")).toHaveText("The platform did not accept these values.");
});

test("stack refusal: a target removed after load is refused on target_key (400)", async ({ page }) => {
  mock.scenario.targets = [UAT_NETWORK];
  await page.goto(ENVIRONMENTS);
  mock.scenario.targets = [];
  const form = stackForm(page);
  await form.getByLabel("Source folder", { exact: true }).fill("stacks/network");
  await form.getByRole("button", { name: "Add stack", exact: true }).click();

  await expect(fieldIn(page, form, "Environment target").getByText("Check this value.")).toBeVisible();
  await expect(form.getByRole("alert")).toHaveText("The platform did not accept these values.");
});

test("stack refusal: a repository removed after load is refused on repository_label (400)", async ({ page }) => {
  mock.scenario.targets = [UAT_NETWORK];
  await page.goto(ENVIRONMENTS);
  mock.scenario.repositories = [];
  const form = stackForm(page);
  await form.getByLabel("Source folder", { exact: true }).fill("stacks/network");
  await form.getByLabel("Repository (optional)", { exact: true }).selectOption("platform-terraform");
  await form.getByRole("button", { name: "Add stack", exact: true }).click();

  await expect(fieldIn(page, form, "Repository (optional)").getByText("Check this value.")).toBeVisible();
  await expect(form.getByRole("alert")).toHaveText("The platform did not accept these values.");
});

test("stack conflict: a duplicate (target, folder) (409, string detail) is a form message", async ({ page }) => {
  mock.scenario.targets = [UAT_NETWORK];
  mock.scenario.stacks = [{ target_key: "uat-network", source_dir: "stacks/network", state_key_ref: null, status: "active" }];
  await page.goto(ENVIRONMENTS);
  const form = stackForm(page);
  await form.getByLabel("Source folder", { exact: true }).fill("stacks/network");
  await form.getByRole("button", { name: "Add stack", exact: true }).click();

  await expect(form.getByRole("alert")).toHaveText(DUPLICATE_STACK);
  expect(mock.scenario.stacks).toHaveLength(1);
});

test("stack permission: a 403 on save shows the role message", async ({ page }) => {
  mock.scenario.targets = [UAT_NETWORK];
  mock.scenario.postStack = { status: 403, body: { detail: "Forbidden" } };
  await page.goto(ENVIRONMENTS);
  const form = stackForm(page);
  await form.getByLabel("Source folder", { exact: true }).fill("stacks/network");
  await form.getByRole("button", { name: "Add stack", exact: true }).click();

  await expect(form.getByRole("alert")).toHaveText("Your role in this project does not allow adding a stack.");
});
