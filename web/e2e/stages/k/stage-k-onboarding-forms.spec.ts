// Stage K browser specs, admin identity (phase 02k, GAP-1/2/3 from 02h, and the K-2, K-3 and K-4 items). TEST-ONLY.
// Run on the sbe-e2e stack as the admin identity (`stack.py identity admin`):
//   npx playwright test --project=stages --grep @stage-k
// Each test that writes creates its own project and its own keys (from RUN), so reruns do not collide.
// The member and cross-project refusals (K-5) are in stage-k-security.spec.ts, which runs as the requester identity.
// API-only IDs (K-1 T-K-01/02 at the API, GAP-1 uniqueness at the API, GAP-4, GAP-5, GAP-6) belong to pytest.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { API_URL, PROJECT, RUN, expectIdentity } from "../../acceptance/support";

const REFERENCE_REFUSAL = "Use a reference name, not an ID or ARN.";
const ROLE_FORMAT_REFUSAL = "Use a short reference name: lowercase letters, digits and hyphens, 63 characters at most.";
const DUPLICATE_TARGET = "An environment target with this key already exists in this project. Choose another key.";
const KEY_FORMAT = "Use lowercase letters, digits and hyphens, such as uat-network.";
const REGION_FORMAT = "Use an AWS region name, such as eu-west-2.";

// A fresh project for one test. The admin who creates it is its first admin (the creator is the project admin).
async function createProject(request: APIRequestContext, tag: string): Promise<string> {
  const slug = `e2e-${tag}-${RUN}`.toLowerCase().replace(/[^a-z0-9-]/g, "").slice(0, 60);
  const created = await request.post(`${API_URL}/api/v1/projects`, {
    data: { slug, name: `E2E ${tag} ${RUN}`, description: "Stage K browser test project." },
  });
  expect(created.status(), await created.text()).toBe(201);
  return slug;
}

// An AWS account reference (a name, never an ARN or account number) in the given project.
async function addAccount(request: APIRequestContext, slug: string, label: string): Promise<void> {
  const added = await request.post(`${API_URL}/api/v1/projects/${slug}/aws-accounts`, {
    data: { label, environment: "uat", account_ref: `${label}-ref`, read_role_ref: null },
  });
  expect(added.status(), await added.text()).toBe(201);
}

function targetForm(page: Page) {
  return page.getByRole("form", { name: "Add environment target" });
}

function stackForm(page: Page) {
  return page.getByRole("form", { name: "Add stack" });
}

test.describe("K-stage: onboarding wizard, environment and stack forms, AWS reference rules (admin)", { tag: "@stage-k" }, () => {
  test.describe.configure({ mode: "serial" });
  test.setTimeout(120_000);

  test("K-2 (T-K-03): the wizard shows the three steps with their status, and lists the integrations that are pending", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-admin");
    await page.goto(`/onboarding?step=project`);
    const steps = page.getByRole("navigation", { name: "Onboarding steps" });
    await expect(steps.getByRole("listitem").filter({ hasText: "Create project" })).toContainText("Current");
    await expect(steps.getByRole("listitem").filter({ hasText: "Add members" })).toContainText("Not started");
    await expect(steps.getByRole("listitem").filter({ hasText: "Connect target and stack" })).toContainText("Not started");

    const pending = page.getByRole("region", { name: "Pending integration" });
    await expect(pending).toContainText("Register a target from the wizard");
    await expect(pending).toContainText("Define a Terraform stack in the wizard");
    await expect(pending).toContainText("Verify every connection before activation");
    await expect(page.getByRole("form", { name: "Create project form" })).toBeVisible();
  });

  test("K-2: the members step lists the project members, and an admin can add one", async ({ page, request }) => {
    await expectIdentity(request, "e2e-admin");
    await page.goto(`/onboarding?step=members&project=${PROJECT}`);
    await expect(page.getByText(`Step 2 of 3: Add members`)).toBeVisible();
    const members = page.getByRole("region", { name: "Project members" });
    await expect(members.getByRole("row").filter({ hasText: "e2e-admin" })).toContainText("admin");
    await expect(page.getByRole("form", { name: "Add member" })).toBeVisible();
  });

  test("K-2: the connect step links to the AWS accounts page, and Continue from members reaches it", async ({ page, request }) => {
    await expectIdentity(request, "e2e-admin");
    await page.goto(`/onboarding?step=members&project=${PROJECT}`);
    await page.getByRole("link", { name: "Continue" }).click();
    await page.waitForURL(/step=connect/);
    await expect(page.getByText("Step 3 of 3: Connect target and stack")).toBeVisible();
    await expect(page.getByRole("link", { name: "AWS accounts" })).toHaveAttribute("href", `/accounts?project=${PROJECT}`);
    const steps = page.getByRole("navigation", { name: "Onboarding steps" });
    await expect(steps.getByRole("listitem").filter({ hasText: "Connect target and stack" })).toContainText("Current");
  });

  test("K-2: a step that needs a project, with none given, says so and offers step 1", async ({ page, request }) => {
    await expectIdentity(request, "e2e-admin");
    await page.goto(`/onboarding?step=connect`);
    await expect(page.getByText("Create a project first")).toBeVisible();
    await expect(page.getByRole("link", { name: "Go to step 1" })).toHaveAttribute("href", /step=project/);
  });

  test("K-1 (T-K01): an admin can save and reopen an onboarding draft, and cancel leaves the project", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-admin");
    const slug = await createProject(request, "k01-draft");
    await page.goto(`/onboarding?step=members&project=${slug}`);
    const form = page.getByRole("form", { name: "Onboarding draft" });
    await form.getByLabel("Draft name", { exact: true }).fill(`Draft ${RUN}`);
    await form.getByLabel("Draft description", { exact: true }).fill("Saved locally for reopen.");
    await form.getByRole("button", { name: "Save draft" }).click();
    await expect(form.getByRole("status")).toHaveText("Draft saved.");

    await page.goto(`/onboarding?step=connect&project=${slug}`);
    await expect(page.getByRole("form", { name: "Onboarding draft" }).getByLabel("Draft name", { exact: true })).toHaveValue(
      `Draft ${RUN}`,
    );

    await page.getByRole("form", { name: "Onboarding draft" }).getByRole("button", { name: "Cancel draft" }).click();
    await expect(page.getByText("Draft cancelled. The project was not changed.")).toBeVisible();
    const project = await request.get(`${API_URL}/api/v1/projects/${slug}`);
    expect(project.status()).toBe(200);
    expect((await project.json()).name).toBe(`E2E k01-draft ${RUN}`);
  });

  test("K-1 (T-K01): a missing draft name stays on the form and is not saved", async ({ page, request }) => {
    await expectIdentity(request, "e2e-admin");
    const slug = await createProject(request, "k01-required");
    await page.goto(`/onboarding?step=members&project=${slug}`);
    const form = page.getByRole("form", { name: "Onboarding draft" });
    await form.getByLabel("Draft name", { exact: true }).fill("");
    await form.getByRole("button", { name: "Save draft" }).click();
    await expect(form.getByRole("alert")).toHaveText("Fix the highlighted fields.");
    await expect(form.getByLabel("Draft name", { exact: true })).toHaveAttribute("aria-invalid", "true");
  });

  test("GAP-2 empty: a project with no AWS account reference shows the link to add one, and no target form", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-admin");
    const slug = await createProject(request, "k4-empty");
    await page.goto(`/environments?project=${slug}`);
    await expect(page.getByRole("heading", { name: "No AWS account reference yet" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Open AWS accounts" })).toHaveAttribute("href", `/accounts?project=${slug}`);
    await expect(targetForm(page)).toHaveCount(0);
  });

  test("GAP-2 empty: an account but no target shows 'No environment target yet', and the stack form is replaced", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-admin");
    const slug = await createProject(request, "k4-notarget");
    await addAccount(request, slug, `acct-${RUN}`.toLowerCase());
    await page.goto(`/environments?project=${slug}`);
    await expect(page.getByRole("heading", { name: "No environment target yet" })).toBeVisible();
    await expect(stackForm(page)).toHaveCount(0);
    await expect(targetForm(page)).toBeVisible();
  });

  test("GAP-2 validation: a key with capitals is refused next to its field, and no target is saved", async ({ page, request }) => {
    await expectIdentity(request, "e2e-admin");
    const slug = await createProject(request, "k4-key");
    await addAccount(request, slug, `acct-k4-${RUN}`.toLowerCase());
    await page.goto(`/environments?project=${slug}`);
    const form = targetForm(page);
    await form.getByLabel("Target key", { exact: true }).fill("UAT_Network");
    await form.getByLabel("Target label", { exact: true }).fill("Staging network");
    await form.getByLabel("Region", { exact: true }).fill("eu-west-2");
    await form.getByRole("button", { name: "Add environment target", exact: true }).click();

    await expect(form.locator(".field").filter({ hasText: KEY_FORMAT })).toBeVisible();
    await expect(form.getByLabel("Target key", { exact: true })).toHaveAttribute("aria-invalid", "true");
    await expect(form.getByRole("alert")).toHaveText("Fix the highlighted fields.");
    await expect(page.getByRole("region", { name: "Targets" }).getByRole("row").filter({ hasText: "Staging network" })).toHaveCount(0);
  });

  test("GAP-2 validation: an invalid region is refused next to its field", async ({ page, request }) => {
    await expectIdentity(request, "e2e-admin");
    const slug = await createProject(request, "k4-region");
    await addAccount(request, slug, `acct-k4r-${RUN}`.toLowerCase());
    await page.goto(`/environments?project=${slug}`);
    const form = targetForm(page);
    await form.getByLabel("Target key", { exact: true }).fill("staging-network");
    await form.getByLabel("Target label", { exact: true }).fill("Staging network");
    await form.getByLabel("Region", { exact: true }).fill("london");
    await form.getByRole("button", { name: "Add environment target", exact: true }).click();
    await expect(form.locator(".field").filter({ hasText: REGION_FORMAT })).toBeVisible();
    await expect(form.getByLabel("Region", { exact: true })).toHaveAttribute("aria-invalid", "true");
  });

  test("GAP-2 success and conflict (K-3): a valid target is added without a reload, and the same key again is a form message", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-admin");
    const slug = await createProject(request, "k3-target");
    const label = `acct-k3-${RUN}`.toLowerCase();
    const key = `k3-${RUN}`.toLowerCase();
    await addAccount(request, slug, label);

    await page.goto(`/environments?project=${slug}`);
    await page.evaluate(() => {
      (window as unknown as { stageMarker?: string }).stageMarker = "kept";
    });
    const form = targetForm(page);
    await form.getByLabel("Target key", { exact: true }).fill(key);
    await form.getByLabel("Target label", { exact: true }).fill(`Target ${key}`);
    await form.getByLabel("AWS account reference", { exact: true }).selectOption({ label });
    await form.getByLabel("Environment", { exact: true }).selectOption({ value: "uat" });
    await form.getByLabel("Region", { exact: true }).fill("eu-west-2");
    await form.getByRole("button", { name: "Add environment target", exact: true }).click();

    await expect(form.getByRole("status")).toHaveText("Environment target added.");
    await expect(page.getByRole("row", { name: new RegExp(`Target ${key}`) })).toBeVisible();
    expect(await page.evaluate(() => (window as unknown as { stageMarker?: string }).stageMarker)).toBe("kept");

    await form.getByLabel("Target key", { exact: true }).fill(key);
    await form.getByLabel("Target label", { exact: true }).fill("Again");
    await form.getByLabel("AWS account reference", { exact: true }).selectOption({ label });
    await form.getByLabel("Region", { exact: true }).fill("eu-west-2");
    await form.getByRole("button", { name: "Add environment target", exact: true }).click();
    await expect(form.getByRole("alert")).toHaveText(DUPLICATE_TARGET);
  });

  test.fixme(
    "GAP-2 success (stack): a stack for an environment target is added from the form [fixme: needs a verified source folder in the e2e seed for proj-demo, so the stack's source_dir exists (GAP-1 rule)]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      await page.goto(`/environments?project=${PROJECT}`);
      const form = stackForm(page);
      await form.getByLabel("Environment target", { exact: true }).selectOption({ index: 0 });
      await form.getByLabel("Source folder", { exact: true }).fill("stacks/unified-uat");
      await form.getByRole("button", { name: "Add stack", exact: true }).click();
      await expect(form.getByRole("status")).toHaveText("Stack added.");
    },
  );

  test.fixme(
    "GAP-1 (browser part): a second stack for the same target and folder is a form message [fixme: needs a stack seeded in proj-demo, and the GAP-4 unique state key in the database]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      await page.goto(`/environments?project=${PROJECT}`);
      const form = stackForm(page);
      await form.getByLabel("Source folder", { exact: true }).fill("stacks/unified-uat");
      await form.getByRole("button", { name: "Add stack", exact: true }).click();
      await expect(form.getByRole("alert")).toContainText("already exists in this project");
    },
  );

  test.fixme(
    "GAP-2 error state (live): AWS account references that cannot be loaded show the error and the page still renders [fixme: needs a fault on the accounts read in the e2e stack; the mock spec gap2-target-stack-forms covers it today]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      await page.goto(`/environments?project=${PROJECT}`);
      await expect(page.getByText("AWS account references could not be loaded. Try again in a moment.")).toBeVisible();
      await expect(stackForm(page)).toBeVisible();
    },
  );

  test.fixme(
    "M8: a target whose environment does not match its AWS account is refused [fixme: the form now offers only the selected account environment and refuses a mismatch on the environment field; this case still selects production, which a uat account no longer lists]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const slug = await createProject(request, "m8");
      await addAccount(request, slug, `acct-m8-${RUN}`.toLowerCase());
      await page.goto(`/environments?project=${slug}`);
      const form = targetForm(page);
      await form.getByLabel("Target key", { exact: true }).fill(`m8-${RUN}`.toLowerCase());
      await form.getByLabel("Target label", { exact: true }).fill("Mismatch");
      await form.getByLabel("Environment", { exact: true }).selectOption({ value: "production" });
      await form.getByLabel("Region", { exact: true }).fill("eu-west-2");
      await form.getByRole("button", { name: "Add environment target", exact: true }).click();
      await expect(form.getByRole("alert")).toBeVisible();
    },
  );

  test("GAP-3 (UI part): an ARN in the read role reference is refused next to the field, and nothing is saved", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-admin");
    await page.goto(`/accounts?project=${PROJECT}`);
    const form = page.getByRole("form", { name: "Add AWS account reference" });
    const posts: string[] = [];
    page.on("request", (req) => {
      if (req.method() === "POST" && new URL(req.url()).pathname === "/accounts") posts.push(req.url());
    });
    await form.getByLabel("Label", { exact: true }).fill(`gap3-${RUN}`);
    await form.getByLabel("Account reference", { exact: true }).fill(`gap3-ref-${RUN}`);
    await form.getByLabel("Read role reference (optional)", { exact: true }).fill("arn:aws:iam::123456789012:role/ops");
    await form.getByRole("button", { name: "Save reference" }).click();

    await expect(page.locator("#aa-role-error")).toHaveText(REFERENCE_REFUSAL);
    await expect(form.getByLabel("Read role reference (optional)", { exact: true })).toHaveAttribute("aria-invalid", "true");
    await expect(page.getByText("AWS account reference saved.")).toHaveCount(0);
    expect(posts, "a refused value must not be sent").toHaveLength(0);
  });

  test("GAP-3 (UI part): a 12-digit account number in the read role reference is refused the same way", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-admin");
    await page.goto(`/accounts?project=${PROJECT}`);
    const form = page.getByRole("form", { name: "Add AWS account reference" });
    await form.getByLabel("Label", { exact: true }).fill(`gap3b-${RUN}`);
    await form.getByLabel("Account reference", { exact: true }).fill(`gap3b-ref-${RUN}`);
    await form.getByLabel("Read role reference (optional)", { exact: true }).fill("123456789012");
    await form.getByRole("button", { name: "Save reference" }).click();
    await expect(page.locator("#aa-role-error")).toHaveText(REFERENCE_REFUSAL);
  });

  test("GAP-3 (UI part): a role reference that is not a short lowercase name is refused, and nothing is saved", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-admin");
    await page.goto(`/accounts?project=${PROJECT}`);
    const form = page.getByRole("form", { name: "Add AWS account reference" });
    await form.getByLabel("Label", { exact: true }).fill(`gap3c-${RUN}`);
    await form.getByLabel("Account reference", { exact: true }).fill(`gap3c-ref-${RUN}`);
    await form.getByLabel("Read role reference (optional)", { exact: true }).fill("Ops_Role");
    await form.getByRole("button", { name: "Save reference" }).click();
    await expect(page.locator("#aa-role-error")).toHaveText(ROLE_FORMAT_REFUSAL);
    await expect(page.getByText("AWS account reference saved.")).toHaveCount(0);
  });
});
