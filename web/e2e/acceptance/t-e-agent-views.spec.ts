// Stage E browser acceptance for the agent status views (E.20) and the request detail (E.2, E.3). TEST-ONLY.
// Not run yet: the sbe-e2e stack is held by the senior reliability developer. Run it on the stack in api/tests/e2e
// with the admin identity (`stack.py identity admin`).
//
// Assertions that need developer-02's API fields are written as test.fixme with the field named in the title:
//   busy and active_request_code on GET /agents, last_attempt_failed on GET /agents, and the progress list on
//   GET /requests/{code}. Enable each one when its field is on the branch under test. No test here is skipped silently.
import { expect, test, type Page } from "@playwright/test";
import { PROJECT, createDashboardRequest, expectIdentity, newSummary, simulatedAgent } from "./support";

const AGENT = "e2e-sim-agent"; // the simulated agent's name (api/tests/e2e/client.py HOLDER)
const AGENTS_REGION = "Cursor agents for this project";
const INTEGRATIONS_REGION = "Active agent sessions";
const SIMULATED_BADGE = "Simulated agent (test client)";
const STATUS_BADGE = /^(Connected|Busy)$/;

// GET /agents lists one row per live session, so the same simulated-agent name can appear more than once.
// The current row is the simulated session that holds the request this test just claimed.
function currentSimulatedAgentRow(page: Page, region: string, code: string) {
  return page
    .getByRole("region", { name: region })
    .getByRole("row")
    .filter({ hasText: AGENT })
    .filter({ hasText: SIMULATED_BADGE })
    .filter({ hasText: code });
}

test("T-E20-01: the project page lists the simulated agent as Manual IDE, with a connection state", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");
  const code = await createDashboardRequest(request, newSummary("t-e20-01"));
  // The claim registers the agent and holds a lease, so the agent is active and busy at this point.
  expect(simulatedAgent(["claim", code]).state).toBe("Claimed");

  await page.goto(`/projects/${PROJECT}`);
  const row = currentSimulatedAgentRow(page, AGENTS_REGION, code);
  await expect(row).toContainText("Manual IDE", { timeout: 15_000 });
  await expect(row, "the stored value must not be shown").not.toContainText("manual_ide");
  // While the agent holds the lease, Busy is correct. Connected is also accepted here, because the agents list
  // does not carry busy yet. The exact value is asserted in T-E20-02 once it lands.
  // The name cell also has the simulated-agent badge, so the status badge is the Connected|Busy one.
  await expect(row.locator(".badge").filter({ hasText: STATUS_BADGE })).toHaveText(STATUS_BADGE);
});

test.fixme(
  "T-E20-02: an agent holding an active lease shows Busy on the project page [fixme: needs busy on GET /agents]",
  async ({ page, request }) => {
    test.setTimeout(120_000);
    await expectIdentity(request, "e2e-admin");
    const code = await createDashboardRequest(request, newSummary("t-e20-02"));
    expect(simulatedAgent(["claim", code]).state).toBe("Claimed");

    await page.goto(`/projects/${PROJECT}`);
    const row = page.getByRole("region", { name: AGENTS_REGION }).getByRole("row").filter({ hasText: AGENT });
    await expect(row.locator(".badge")).toHaveText("Busy", { timeout: 15_000 });
  },
);

test.fixme(
  "T-E20-03: after the lease ends the agent shows Connected, not Busy [fixme: needs busy on GET /agents and an end-of-lease step]",
  async ({ page, request }) => {
    test.setTimeout(120_000);
    await expectIdentity(request, "e2e-admin");
    const code = await createDashboardRequest(request, newSummary("t-e20-03"));
    simulatedAgent(["submit-diff", code]); // the submit path is expected to end the lease; developer-02 confirms it
    await page.goto(`/projects/${PROJECT}`);
    const row = page.getByRole("region", { name: AGENTS_REGION }).getByRole("row").filter({ hasText: AGENT });
    await expect(row.locator(".badge")).toHaveText("Connected", { timeout: 15_000 });
  },
);

test.fixme(
  "T-E20-04: an agent whose last attempt failed shows Failed [fixme: needs last_attempt_failed on GET /agents and a failing-attempt step]",
  async ({ page, request }) => {
    test.setTimeout(120_000);
    await expectIdentity(request, "e2e-admin");
    // No simulated failure command exists yet. The setup for a failed attempt is for developer-02 to add.
    await page.goto(`/projects/${PROJECT}`);
    const row = page.getByRole("region", { name: AGENTS_REGION }).getByRole("row").filter({ hasText: AGENT });
    await expect(row.locator(".badge")).toHaveText("Failed", { timeout: 15_000 });
  },
);

test("T-E20-05: the integrations page shows the Manual IDE label and says background execution is not configured", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");
  const code = await createDashboardRequest(request, newSummary("t-e20-05"));
  simulatedAgent(["claim", code]);

  await page.goto(`/integrations?project=${PROJECT}`);
  const row = currentSimulatedAgentRow(page, INTEGRATIONS_REGION, code);
  await expect(row).toContainText("Manual IDE", { timeout: 15_000 });
  await expect(page.getByRole("main"), "the stored value must not be shown").not.toContainText("manual_ide");
  await expect(page.getByText("Background execution: not configured.")).toBeVisible();
});

test("T-E20-06: the project page says background execution is not configured", async ({ page, request }) => {
  test.setTimeout(60_000);
  await expectIdentity(request, "e2e-admin");
  await page.goto(`/projects/${PROJECT}`);
  await expect(page.getByText("Background Not Configured")).toBeVisible({ timeout: 15_000 });
});

test("T-E2-02: the request detail names the claiming agent, with a Busy badge while it holds the lease", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");
  const code = await createDashboardRequest(request, newSummary("t-e2-02"));
  expect(simulatedAgent(["claim", code]).state).toBe("Claimed");

  await page.goto(`/requests/${code}?project=${PROJECT}`);
  const holder = page.locator("p", { hasText: "Claimed by the agent" });
  await expect(holder).toContainText(AGENT, { timeout: 15_000 });
  await expect(holder.locator(".badge")).toHaveText("Busy");
});

test.fixme(
  "T-E2-01: the request detail shows the progress messages the agent reported, in order [fixme: needs the progress list on GET /requests/{code}]",
  async ({ page, request }) => {
    test.setTimeout(120_000);
    await expectIdentity(request, "e2e-admin");
    const code = await createDashboardRequest(request, newSummary("t-e2-01"));
    simulatedAgent(["submit-diff", code]); // reports "Editing the workspace (simulated agent)" at 50%
    await page.goto(`/requests/${code}?project=${PROJECT}`);
    const progress = page.getByRole("region", { name: "Request progress messages" });
    await expect(progress).toContainText("Editing the workspace (simulated agent)", { timeout: 15_000 });
    await expect(progress).toContainText("50%");
  },
);

test.fixme(
  "T-E3-01: the request detail shows no agent holding a request whose lease has ended [fixme: needs an end-of-lease step in the simulated agent]",
  async ({ page, request }) => {
    test.setTimeout(120_000);
    await expectIdentity(request, "e2e-admin");
    const code = await createDashboardRequest(request, newSummary("t-e3-01"));
    await page.goto(`/requests/${code}?project=${PROJECT}`);
    await expect(page.getByText("No agent holds this request right now.")).toBeVisible({ timeout: 15_000 });
  },
);
