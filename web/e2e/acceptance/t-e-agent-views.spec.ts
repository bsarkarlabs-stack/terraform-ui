// Stage E browser acceptance for the agent status views (E.20) and the request detail (E.2, E.3). TEST-ONLY.
// Not run yet: the sbe-e2e stack is held by the senior reliability developer. Run it on the stack in api/tests/e2e
// with the admin identity (`stack.py identity admin`).
//
// A test that waits for a missing step or field is written as test.fixme with that step or field named in the title.
// Enable each one when it is on the branch under test. No test here is skipped silently.
import { spawn } from "node:child_process";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { API_URL, PROJECT, createDashboardRequest, expectIdentity, newSummary, simulatedAgent } from "./support";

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

type AgentSession = {
  session_id: string;
  status_label: string;
  active_request_code: string | null;
  name?: string;
  source?: string;
  last_attempt_failed?: boolean;
};

// The one session that holds this request's lease, from GET /agents. Its id stays the same after the lease ends.
async function sessionHolding(request: APIRequestContext, code: string): Promise<AgentSession> {
  const response = await request.get(`${API_URL}/api/v1/projects/${PROJECT}/agents?page_size=100`);
  expect(response.status()).toBe(200);
  const holders = ((await response.json()) as AgentSession[]).filter((s) => s.active_request_code === code);
  expect(holders, "exactly one session holds the request").toHaveLength(1);
  return holders[0];
}

function sessionRow(page: Page, sessionId: string): Locator {
  return page.getByRole("region", { name: AGENTS_REGION }).locator(`tr[data-session-id="${sessionId}"]`);
}

// The badge in the Status column (Agent, Execution, Status, Last heartbeat). The simulated-agent badge is in Agent.
function statusBadge(row: Locator): Locator {
  return row.getByRole("cell").nth(2).locator(".badge");
}

// One simulated agent that claims, waits for a line on stdin, then submits. The session credential lives only in its
// process, so claim and submit must share one process for the page to be read while the lease is held.
const CLAIM_WAIT_SUBMIT = `
import sys
from tests.e2e.client import SimulatedAgent
code = sys.argv[1]
agent = SimulatedAgent()
print(agent.claim(code)["state"], flush=True)
if sys.stdin.readline():
    agent.edit_marker(code)
    print(agent.submit_diff(code)["state"], flush=True)
`;

function holdLease(code: string) {
  const api = resolve(__dirname, "..", "..", "..", "api");
  const venv = join(api, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
  const child = spawn(process.env.E2E_PYTHON?.trim() || venv, ["-c", CLAIM_WAIT_SUBMIT, code], {
    cwd: api,
    stdio: ["pipe", "pipe", "inherit"],
  });
  const failed = new Promise<never>((_, reject) => child.once("error", reject));
  failed.catch(() => undefined); // reported by next(); this only stops an unhandled rejection
  const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
  return {
    // The next state the agent prints. It is undefined when the agent stopped early; its error is on stderr.
    next: async () => (await Promise.race([lines.next(), failed])).value as string | undefined,
    submit: () => child.stdin.write("submit\n"),
    stop: () => child.kill(),
  };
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
  // This case is about the execution label. The exact connection state is asserted in T-E20-02 and T-E20-03.
  // The name cell also has the simulated-agent badge, so the status badge is the Connected|Busy one.
  await expect(row.locator(".badge").filter({ hasText: STATUS_BADGE })).toHaveText(STATUS_BADGE);
});

test("T-E20-02: an agent holding an active lease shows Busy on the project page", async ({ page, request }) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");
  const code = await createDashboardRequest(request, newSummary("t-e20-02"));
  expect(simulatedAgent(["claim", code]).state).toBe("Claimed");
  const held = await sessionHolding(request, code);
  expect(held.status_label).toBe("busy");

  await page.goto(`/projects/${PROJECT}`);
  const row = sessionRow(page, held.session_id);
  await expect(row).toHaveCount(1, { timeout: 15_000 });
  await expect(row).toContainText(AGENT);
  await expect(statusBadge(row)).toHaveText("Busy");
  await expect(row.getByRole("link", { name: code })).toBeVisible();
});

test("T-E20-03: after the lease ends the agent shows Connected, not Busy", async ({ page, request }) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");
  const code = await createDashboardRequest(request, newSummary("t-e20-03"));
  const agent = holdLease(code);
  try {
    expect(await agent.next()).toBe("Claimed");
    const held = await sessionHolding(request, code);
    const row = sessionRow(page, held.session_id);

    await page.goto(`/projects/${PROJECT}`);
    await expect(row).toHaveCount(1, { timeout: 15_000 });
    await expect(statusBadge(row)).toHaveText("Busy");

    agent.submit(); // an accepted submit ends the lease
    expect(await agent.next()).toBe("CodeReady");

    // The same session, found by its id: the row has no request code once the lease has ended.
    await page.goto(`/projects/${PROJECT}`);
    await expect(row).toHaveCount(1, { timeout: 15_000 });
    await expect(row).toContainText(AGENT);
    await expect(statusBadge(row)).toHaveText("Connected");
    await expect(row).not.toContainText("Busy");
    await expect(row).not.toContainText(code);
  } finally {
    agent.stop();
  }
});

test.fixme(
  "T-E20-04: after a failed attempt GET /agents stays connected with last_attempt_failed, and Status shows Failed [fixme: independent helper QA aborted; rebuilt browser run held]",
  async ({ page, request }) => {
    test.setTimeout(120_000);
    await expectIdentity(request, "e2e-admin");
    const code = await createDashboardRequest(request, newSummary("t-e20-04"));
    // fail claims, then marks Failed after the helper's stdin line. The printed reply is the claim, not Failed.
    simulatedAgent(["fail", code]);

    // Enabled label rule: status_label stays "connected"; the failure is last_attempt_failed, not a Failed API label.
    const response = await request.get(`${API_URL}/api/v1/projects/${PROJECT}/agents?page_size=100`);
    expect(response.status()).toBe(200);
    const failed = ((await response.json()) as AgentSession[]).filter(
      (s) => s.name === AGENT && s.source === "simulated_agent" && s.last_attempt_failed === true,
    );
    expect(failed, "exactly one simulated session reports last_attempt_failed").toHaveLength(1);
    expect(failed[0].status_label).toBe("connected");
    expect(failed[0].last_attempt_failed).toBe(true);

    await page.goto(`/projects/${PROJECT}`);
    const row = sessionRow(page, failed[0].session_id);
    await expect(row).toHaveCount(1, { timeout: 15_000 });
    await expect(row).toContainText(AGENT);
    // The Status column maps connected + last_attempt_failed to the Failed badge.
    await expect(statusBadge(row)).toHaveText("Failed");
    await expect(statusBadge(row)).not.toHaveText("Connected");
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
