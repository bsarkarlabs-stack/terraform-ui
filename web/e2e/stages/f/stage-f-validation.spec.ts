// Stage F browser specs (phase 02f). TEST-ONLY. Run on the sbe-e2e stack as the admin identity:
//   npx playwright test --project=stages --grep @stage-f
// Validation (F.1 to F.4) is not wired to the request page on main: the request page says "Checks are not built yet",
// and components/ValidationProgress.tsx is a display-only panel that no page renders. Every spec here therefore waits
// for the Stage F wiring named in its title. The assertions are real and must not be weakened when a test is enabled.
// API-only IDs (F1, F2, F3, F4 logic, F6, F7, F9, F10-2 to 5 timing, F11-4 pusher, F13) belong to pytest.
import { expect, test } from "@playwright/test";
import { PROJECT, createDashboardRequest, expectIdentity, newSummary, simulatedAgent } from "../../acceptance/support";

const VALIDATION_HEADING = "Validation progress";
const PROGRESS_CURRENT = 'ol[aria-label="Request progress"] li.current';

test.describe("F-stage: validation, isolated workspace and local request branch", { tag: "@stage-f" }, () => {
  test.describe.configure({ mode: "serial" });
  test.setTimeout(300_000);

  test.fixme(
    "F5-1: the simulated agent claims, edits and submits; the request reaches Validated and shows the commit id, over SSE, without a reload [fixme: needs F.1 to F.12 wired into submit_code_diff, and the validation panel on the request page]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("f5-1"));
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.getByRole("status").filter({ hasText: /Live updates/ })).toContainText("Live updates on");
      await page.evaluate(() => {
        (window as unknown as { stageMarker?: string }).stageMarker = "kept";
      });
      simulatedAgent(["submit-diff", code]);
      await expect(page.locator(PROGRESS_CURRENT)).toHaveText("Validated", { timeout: 120_000 });
      await expect(page.getByText(/Commit/)).toBeVisible();
      expect(await page.evaluate(() => (window as unknown as { stageMarker?: string }).stageMarker)).toBe("kept");
    },
  );

  test.fixme(
    "F12-2: the request page shows the validation panel: current check, failed checks, retry history, branch name and commit SHA [fixme: needs the ValidationProgress panel rendered on the request page, wired to the validation API (F12-2)]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("f12-2"));
      simulatedAgent(["submit-diff", code]);
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      const panel = page.getByRole("heading", { name: VALIDATION_HEADING });
      await expect(panel).toBeVisible({ timeout: 15_000 });
      await expect(page.getByText("Current check:")).toBeVisible();
      await expect(page.getByRole("heading", { name: "Failed checks" })).toBeVisible();
      await expect(page.getByText("Retries")).toBeVisible();
      await expect(page.getByText("Branch")).toBeVisible();
      await expect(page.getByText("Commit")).toBeVisible();
    },
  );

  test.fixme(
    "F12-1 (T-F12-01): validation events arrive in order, including a retry, on the request history [fixme: needs the request.validation_* events written and shown in request history]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("f12-1"));
      simulatedAgent(["submit-diff", code]);
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      const history = page.getByRole("region", { name: "Request history" });
      const names = await history.getByRole("row").allTextContents();
      const started = names.findIndex((text) => text.includes("request.validation_started"));
      const finished = names.findIndex((text) => text.includes("request.validation_finished"));
      expect(started).toBeGreaterThanOrEqual(0);
      expect(finished).toBeGreaterThan(started);
    },
  );

  test.fixme(
    "F10-1 (T-F10-01): a failed check lists its code on the panel, with no file contents [fixme: needs validation_failed results shown in the Failed checks list]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("f10-1"));
      simulatedAgent(["submit-diff", code]);
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      const failed = page.getByRole("list").filter({ has: page.locator("code") });
      await expect(failed.first()).toBeVisible({ timeout: 120_000 });
      await expect(page.getByText("No failed checks.")).toHaveCount(0);
    },
  );

  test.fixme(
    "F10-2 (T-F10-02): an attempt beyond the retry limit moves the request to Failed with the reason retry_limit [fixme: needs the validator wired and the reason shown on the request page]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("f10-2"));
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.locator(PROGRESS_CURRENT)).toHaveText("Failed", { timeout: 300_000 });
      await expect(page.getByText("retry_limit")).toBeVisible();
      await expect(page.getByText("No retries left.")).toBeVisible();
    },
  );

  test.fixme(
    "F11-1 (T-F11-02): base moved with overlapping changes moves the request to NeedsCorrection with the reason base_moved [fixme: needs base verification wired into the commit step]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("f11-1"));
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.locator(PROGRESS_CURRENT)).toHaveText("Needs correction", { timeout: 300_000 });
      await expect(page.getByText("base_moved")).toBeVisible();
    },
  );

  test.fixme(
    "F11-2 and F11-3 (T-F11-03): the branch name req/<code> and the commit SHA are shown on the request page, and a rerun with the same tree reuses the commit [fixme: needs the local branch commit (F.3) wired and shown on the request page]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("f11-2"));
      simulatedAgent(["submit-diff", code]);
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.getByText(`req/${code}`)).toBeVisible({ timeout: 120_000 });
      await expect(page.getByText(/[0-9a-f]{40}/)).toBeVisible();
    },
  );

  test.fixme(
    "F4-1 (T-F4-01): a second open request for the same stack is blocked, and the message names the other request code [fixme: needs the conflict check (F.4) and the request.conflict message on the new-request form]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const first = await createDashboardRequest(request, newSummary("f4-1-first"));
      await page.goto(`/requests/new?project=${PROJECT}&target=unified-uat&type=aws_subnet`);
      await page.getByLabel("Summary (required)").fill(newSummary("f4-1-second"));
      await page.locator("select#field-vpc_id").selectOption("vpc-mock-01");
      await page.locator("#field-cidr_block").fill("10.250.4.0/24");
      await page.locator("#field-availability_zone").fill("mock-az-a");
      await page.getByRole("button", { name: "Review request" }).click();
      await page.getByRole("button", { name: "Submit request" }).click();
      await expect(page.getByRole("alert")).toContainText(first);
    },
  );

  test.fixme(
    "F8-3 (T-F8-01): a tflint finding in a new block is shown with its rule id, resource address, file and line, and no file contents [fixme: needs the lint findings list (F.8) on the validation panel]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("f8-3"));
      simulatedAgent(["submit-diff", code]);
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.getByRole("list", { name: "Validation findings" })).toBeVisible({ timeout: 120_000 });
    },
  );

  test.fixme(
    "F12-3 (T-F12-02): a restart during a validation run marks it interrupted, removes the workspace and returns the request to CodeReady [fixme: needs validation_runs and the restart step on the e2e stack]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("f12-3"));
      simulatedAgent(["submit-diff", code]);
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.getByText("interrupted")).toBeVisible({ timeout: 120_000 });
      await expect(page.locator(PROGRESS_CURRENT)).toHaveText("Code ready");
    },
  );

  test.fixme(
    "F12-4 (T-F12-03): the sanitized log excerpt on the panel has no secret-looking value [fixme: needs the log excerpt shown on the validation panel]",
    async ({ page, request }) => {
      await expectIdentity(request, "e2e-admin");
      const code = await createDashboardRequest(request, newSummary("f12-4"));
      simulatedAgent(["submit-diff", code]);
      await page.goto(`/requests/${code}?project=${PROJECT}`);
      await expect(page.getByRole("heading", { name: VALIDATION_HEADING })).toBeVisible({ timeout: 120_000 });
      await expect(page.getByText(/AKIA[0-9A-Z]{16}/)).toHaveCount(0);
      await expect(page.getByText(/ghp_[A-Za-z0-9]{20,}/)).toHaveCount(0);
    },
  );

  test.fixme(
    "F5-3 (owner run): the real Cursor agent's diff goes through F.1 to F.4 and the dashboard shows Validated [fixme: owner-run on the real Cursor setup, after E11; not automated]",
    async () => {
      // Owner step: Cursor submits a diff for a dashboard request. Recorded separately from F5-1 in status.md.
    },
  );
});
