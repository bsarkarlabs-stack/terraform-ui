// Stage E browser specs (phase 02e). TEST-ONLY. Run on the sbe-e2e stack as the admin identity:
//   npx playwright test --project=stages --grep @stage-e
// Only the browser-visible IDs are here. API-only IDs (T-E1, T-E3-02, T-E5, T-E8-01, T-E8-03, T-E12-02, T-E13,
// T-E16-01 to 03, T-E17, T-E18-01/02, T-E23, SEC-E2) belong to pytest in api/tests.
// A test.fixme names the feature it waits for. Its assertions are real and must not be weakened when it is enabled.
import { expect, test } from "@playwright/test";
import { PROJECT, createDashboardRequest, expectIdentity, newSummary, simulatedAgent } from "../../acceptance/support";

const AGENT = "e2e-sim-agent"; // the simulated agent's name (api/tests/e2e/client.py HOLDER)
const AGENTS_REGION = "Cursor agents for this project";
const PROGRESS_CURRENT = 'ol[aria-label="Request progress"] li.current';

test.describe("E-stage: Cursor agent connection, workflow and live status", { tag: "@stage-e" }, () => {
  test.describe.configure({ mode: "serial" });
  test.setTimeout(120_000);

  test("E20-1 (T-E20-01): the project page lists the simulated agent as Manual IDE, with a status from the fixed list", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-admin");
    const code = await createDashboardRequest(request, newSummary("e20-1"));
    expect(simulatedAgent(["claim", code]).state).toBe("Claimed");

    await page.goto(`/projects/${PROJECT}`);
    const row = page.getByRole("region", { name: AGENTS_REGION }).getByRole("row").filter({ hasText: AGENT });
    await expect(row).toContainText("Manual IDE", { timeout: 15_000 });
    await expect(row, "the stored value must not be shown").not.toContainText("manual_ide");
    // The agent holds the lease, so the status is Busy once the lease data is on GET /agents, and Connected until then.
    await expect(row.locator(".badge")).toHaveText(/^(Connected|Busy)$/);
  });

  test.fixme(
    "E20-2 (T-E20-02): an agent holding an active lease shows Busy [fixme: needs busy on GET /agents; the list carries no lease data today]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("e20-2"));
      expect(simulatedAgent(["claim", code]).state).toBe("Claimed");
      await page.goto(`/projects/${PROJECT}`);
      const row = page.getByRole("region", { name: AGENTS_REGION }).getByRole("row").filter({ hasText: AGENT });
      await expect(row.locator(".badge")).toHaveText("Busy", { timeout: 15_000 });
    },
  );

  test.fixme(
    "E20-2 (agent.closed, agent.lost, agent.revoked over SSE): the row changes without a reload [fixme: needs a close, lost and revoke step for the simulated agent, and the E.12 revoke control]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      await page.goto(`/projects/${PROJECT}`);
      await expect(page.getByRole("status").filter({ hasText: /Live updates/ })).toContainText("Live updates on");
      await page.evaluate(() => {
        (window as unknown as { stageMarker?: string }).stageMarker = "kept";
      });
      // The close step is not in the simulated agent yet, so the row cannot change here.
      await expect(page.getByRole("region", { name: AGENTS_REGION })).toContainText("Disconnected", { timeout: 15_000 });
      expect(await page.evaluate(() => (window as unknown as { stageMarker?: string }).stageMarker)).toBe("kept");
    },
  );

  test.fixme(
    "E20-3 (T-E20-03): an agent with no heartbeat past the timeout shows Disconnected [fixme: needs a heartbeat-timeout step on the e2e stack]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      await page.goto(`/projects/${PROJECT}`);
      const row = page.getByRole("region", { name: AGENTS_REGION }).getByRole("row").filter({ hasText: AGENT });
      await expect(row.locator(".badge")).toHaveText("Disconnected", { timeout: 120_000 });
    },
  );

  test.fixme(
    "E20-1 (failed): an agent whose last attempt failed shows Failed [fixme: needs a failing-attempt step in the simulated agent and last_attempt_failed on GET /agents]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      await page.goto(`/projects/${PROJECT}`);
      const row = page.getByRole("region", { name: AGENTS_REGION }).getByRole("row").filter({ hasText: AGENT });
      await expect(row.locator(".badge")).toHaveText("Failed", { timeout: 15_000 });
    },
  );

  test("E20-4 (T-E20-04): the project page says background execution is not configured", async ({ page, request }) => {
    await expectIdentity(request, "e2e-admin");
    await page.goto(`/projects/${PROJECT}`);
    await expect(page.getByText("Background Not Configured")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("main"), "the stored value must not be shown").not.toContainText("background_not_configured");
  });

  test("E2-2: the request detail names the agent that claimed it", async ({ page, request }) => {
    await expectIdentity(request, "e2e-admin");
    const code = await createDashboardRequest(request, newSummary("e2-2"));
    expect(simulatedAgent(["claim", code]).state).toBe("Claimed");

    await page.goto(`/requests/${code}?project=${PROJECT}`);
    await expect(page.locator("p", { hasText: "Claimed by the agent" })).toContainText(AGENT, { timeout: 15_000 });
  });

  test("E2-3 and E2-4: a claimed request whose diff is submitted reaches CodeReady, and its changed files are listed", async ({
    page,
    request,
  }) => {
    await expectIdentity(request, "e2e-admin");
    const code = await createDashboardRequest(request, newSummary("e2-4"));
    const submitted = simulatedAgent(["submit-diff", code]);
    expect(submitted.state).toBe("CodeReady");

    await page.goto(`/requests/${code}?project=${PROJECT}`);
    await expect(page.locator(PROGRESS_CURRENT)).toHaveText("Code ready");

    await page.goto(`/requests/${code}/diff?project=${PROJECT}`);
    // The simulated agent changes two files: the new marker file and main.tf (api/tests/e2e/client.py marker_files).
    const changed = page.getByRole("region", { name: "Changed files" });
    await expect(changed).toContainText("e2e/marker.tf", { timeout: 15_000 });
    await expect(changed).toContainText("main.tf");
  });

  test.fixme(
    "E2-1 (T-E2-01 queued job): a dashboard request shows a queued job in Manual IDE mode [fixme: the request page shows no job row yet]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("e2-1"));
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      const job = page.getByRole("region", { name: "Job" });
      await expect(job).toContainText("Queued");
      await expect(job).toContainText("Manual IDE");
    },
  );

  test.fixme(
    "E7-1 (T-E2-01 progress): the request detail shows the progress messages the agent reported, in order [fixme: needs the progress list on GET /requests/{code}]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("e7-1"));
      simulatedAgent(["submit-diff", code]); // reports "Editing the workspace (simulated agent)" at 50 %
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      const progress = page.getByRole("region", { name: "Request progress messages" });
      await expect(progress).toContainText("Editing the workspace (simulated agent)", { timeout: 15_000 });
    },
  );

  test.fixme(
    "E8-2: the request page shows CodeReady and the diff link after the diff is submitted, without a reload (request.diff_submitted over SSE) [fixme: enable when the request page refreshes on that event]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("e8-2"));
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.getByRole("status").filter({ hasText: /Live updates/ })).toContainText("Live updates on", {
        timeout: 15_000,
      });
      await page.evaluate(() => {
        (window as unknown as { stageMarker?: string }).stageMarker = "kept";
      });
      simulatedAgent(["submit-diff", code]);
      await expect(page.locator(PROGRESS_CURRENT)).toHaveText("Code ready", { timeout: 10_000 });
      await expect(page.getByRole("link", { name: "Open the code diff" })).toBeVisible();
      expect(await page.evaluate(() => (window as unknown as { stageMarker?: string }).stageMarker)).toBe("kept");
    },
  );

  test.fixme(
    "E3-1 and E3-2: a request created by the Cursor agent shows in the dashboard list with origin Cursor and the agent name [fixme: needs the create_request MCP tool and a create-request command in the simulated agent]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      await page.goto(`/requests?project=${PROJECT}`);
      const row = page.getByRole("row").filter({ hasText: "Cursor" }).first();
      await expect(row).toContainText(AGENT, { timeout: 10_000 });
    },
  );

  test.fixme(
    "E12-1: a project admin creates an enrollment code on the project page, shown once [fixme: needs the enrollment control, E.12 UI on branch stage-e/enrollment; the API exists on main]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      await page.goto(`/projects/${PROJECT}`);
      await page.getByRole("button", { name: "Create enrollment code" }).click();
      const code = page.getByRole("status").filter({ hasText: /Enrollment code/ });
      await expect(code).toBeVisible();
      await page.reload();
      await expect(page.getByText(/Enrollment code/)).toHaveCount(0);
    },
  );

  test.fixme(
    "E12-3 and E12-5 (T-E12-05): an admin revokes an agent session; the agent shows revoked and its lease is released [fixme: needs the revoke control and agent.revoked on the agents page]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("e12-5"));
      simulatedAgent(["claim", code]);
      await page.goto(`/projects/${PROJECT}`);
      await page.getByRole("button", { name: `Revoke ${AGENT}` }).click();
      const row = page.getByRole("region", { name: AGENTS_REGION }).getByRole("row").filter({ hasText: AGENT });
      await expect(row).toContainText("Revoked");
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.locator("p", { hasText: "No agent holds this request right now." })).toBeVisible();
    },
  );

  test.fixme(
    "E7-3 (T-E7-02): no heartbeat past the timeout returns the request to Pending [fixme: needs a heartbeat-timeout step on the e2e stack]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("e7-3"));
      simulatedAgent(["claim", code]);
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.locator(PROGRESS_CURRENT)).toHaveText("Pending", { timeout: 300_000 });
    },
  );

  test.fixme(
    "E16-4 (T-E16-04): an idle session's lease expires without renewal and the request returns to Pending [fixme: needs a shortened lease TTL on the e2e stack; the default is 15 min]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("e16-4"));
      simulatedAgent(["claim", code]);
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.getByText("No agent holds this request right now.")).toBeVisible({ timeout: 1_200_000 });
    },
  );

  test.fixme(
    "E18-3 (T-E18-03): request events stay intact after a disconnect and a reclaim [fixme: needs a disconnect and reclaim step, and the request history on the request page]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("e18-3"));
      simulatedAgent(["claim", code]);
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.getByRole("region", { name: "Request history" })).toContainText("request.claimed");
    },
  );

  test.fixme(
    "E19-1 and E19-2 (T-E19-01): simulated subnet creation reaches CodeReady with the right changed-file list [fixme: needs the subnet-create fixture in the simulated agent]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("e19-1"));
      expect(simulatedAgent(["submit-diff", code, "subnet"]).state).toBe("CodeReady");
      await page.goto(`/requests/${code}/diff?project=${PROJECT}`);
      await expect(page.getByRole("region", { name: "Changed files" })).toContainText("aws_subnet");
    },
  );

  test.fixme(
    "E19-2 (T-E19-02): simulated EC2 creation reaches CodeReady with the right changed-file list [fixme: needs the aws_instance fixture in the simulated agent]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("e19-2"));
      expect(simulatedAgent(["submit-diff", code, "instance"]).state).toBe("CodeReady");
      await page.goto(`/requests/${code}/diff?project=${PROJECT}`);
      await expect(page.getByRole("region", { name: "Changed files" })).toContainText("aws_instance");
    },
  );

  test.fixme(
    "E19-3 (T-E19-03): a security-group port change modifies only the targeted rule block [fixme: needs the aws_security_group_rule fixture in the simulated agent]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("e19-3"));
      expect(simulatedAgent(["submit-diff", code, "sg-rule"]).state).toBe("CodeReady");
      await page.goto(`/requests/${code}/diff?project=${PROJECT}`);
      await expect(page.getByRole("region", { name: "Changed files" })).toContainText("aws_security_group_rule");
    },
  );

  test.fixme(
    "E9-3 (T-E9-01): a background request stays queued with the reason NotConfigured [fixme: needs a background-mode request path and the queued reason on the request page]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("e9-3"));
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.getByText("NotConfigured")).toBeVisible();
    },
  );

  test.fixme(
    "T-E-real-01 (owner run): dashboard request to Cursor to diff, in the real Cursor IDE [fixme: owner-run on the real Cursor setup, E11; not automated]",
    async () => {
      // Owner step: Cursor claims a dashboard request, edits the stack folder and submits. Recorded in status.md.
    },
  );

  test.fixme(
    "T-E-real-02 (owner run): a request created in Cursor shows in the dashboard [fixme: owner-run on the real Cursor setup, E11; not automated]",
    async () => {
      // Owner step: the owner asks Cursor to create a request (cursor origin). The dashboard shows it.
    },
  );

  test.fixme(
    "T-E-real-03 (owner run): stopping the Cursor agent by hand leads to lease expiry, not a platform crash [fixme: owner-run on the real Cursor setup, E11; not automated]",
    async () => {
      // Owner step: the owner stops the agent. The request returns to Pending after the lease expires.
    },
  );
});
