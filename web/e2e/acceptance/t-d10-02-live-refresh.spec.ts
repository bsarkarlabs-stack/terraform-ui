// T-D10-02 (phase 02d, D.10-4): with the inventory page open and live updates on, a discovery run started through the
// API produces inventory.updated and the page shows the new run without a manual reload. The target is client-sandbox:
// the app seed gives it an AWS account with no read role, so the run ends as failed (NotConfigured) inside the API,
// before any AWS call. The run never reaches AWS. Run with the API as e2e-admin. Uses the E2E API (E2E_API_URL).
import { expect, test } from "@playwright/test";
import { API_URL, PROJECT, RUN, expectIdentity, stack } from "./support";

const TARGET = "client-sandbox";

// A run from an earlier pass would leave the target with a run already, so the first assertion below would fail. The
// test-only reset removes the unreferenced runs of this target before each pass. Nothing else is changed.
test.beforeAll(() => {
  stack(["reset-discovery"]);
});

test("T-D10-02: a discovery run started through the API refreshes the inventory page without a reload", async ({
  page,
  request,
}) => {
  await expectIdentity(request, "e2e-admin");

  const response = await page.goto(`/inventory?project=${PROJECT}&target=${TARGET}`);
  expect(response?.status()).toBe(200);
  const panel = page.getByRole("status").filter({ hasText: "Discovery for Client sandbox" });
  await expect(panel).toContainText("No discovery run has been started for this target yet.");

  // The live stream must be open before the run starts, or its inventory.updated event could be missed.
  await expect(page.getByRole("status").filter({ hasText: "Live updates on" })).toBeVisible({ timeout: 30_000 });

  // Marks this page instance. A full reload would clear the marker, so the marker proves there was no reload.
  await page.evaluate(() => {
    (window as unknown as { __t_d10_02_marker?: string }).__t_d10_02_marker = "same-page";
  });

  const started = await request.post(`${API_URL}/api/v1/projects/${PROJECT}/discovery/runs`, {
    headers: { "Idempotency-Key": `e2e-d10-02-${RUN}-${Math.floor(Math.random() * 1e9)}-key` },
    data: { target: TARGET },
  });
  expect(started.status(), await started.text()).toBe(202);

  // The run ends as failed in the background; the page shows the new state without a reload.
  await expect(panel).toContainText(
    "The last run ended as failed (NotConfigured). No run has succeeded for this target yet.",
    { timeout: 60_000 },
  );
  const marker = await page.evaluate(() => (window as unknown as { __t_d10_02_marker?: string }).__t_d10_02_marker);
  expect(marker, "the page must not have been reloaded").toBe("same-page");
});
