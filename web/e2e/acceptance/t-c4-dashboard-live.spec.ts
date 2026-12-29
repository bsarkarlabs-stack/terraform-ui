// T-C4 (browser part): the simulated agent (MCP client) claims a dashboard request, and the dashboard status changes
// live over SSE. The page is not reloaded: a marker set on the window survives the change.
import { expect, test } from "@playwright/test";
import { PROJECT, createDashboardRequest, expectIdentity, newSummary, simulatedAgent } from "./support";

test("T-C4: a claim by the simulated agent changes the dashboard status live, without a reload", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");

  const code = await createDashboardRequest(request, newSummary("t-c4"));
  await page.goto(`/?project=${PROJECT}`);
  await expect(page.getByRole("status").filter({ hasText: /Live updates/ })).toContainText("Live updates on", {
    timeout: 15_000,
  });

  const row = page.getByRole("row").filter({ hasText: code });
  await expect(row).toContainText("Pending", { timeout: 10_000 });
  await page.evaluate(() => {
    (window as unknown as Record<string, unknown>).__e2eNoReloadMarker = "kept";
  });

  const claimed = simulatedAgent(["claim", code]);
  expect(claimed.state).toBe("Claimed");

  await expect(row).toContainText("Claimed", { timeout: 10_000 });
  const marker = await page.evaluate(() => (window as unknown as Record<string, unknown>).__e2eNoReloadMarker);
  expect(marker, "the page was reloaded instead of refreshed in the background").toBe("kept");
});
