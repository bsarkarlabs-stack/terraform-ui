// T-C5 (browser part): the simulated agent submits a diff through MCP, and the diff page shows the changed files and
// the diff text, attributed to the Cursor Agent.
import { expect, test } from "@playwright/test";
import { PROJECT, createDashboardRequest, expectIdentity, newSummary, simulatedAgent } from "./support";

test("T-C5: the diff page shows the changed files and the diff submitted through MCP", async ({ page, request }) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");

  const code = await createDashboardRequest(request, newSummary("t-c5"));
  const submitted = simulatedAgent(["submit-diff", code]);
  expect(submitted.state).toBe("CodeReady");

  await page.goto(`/requests/${code}/diff?project=${PROJECT}`);
  await expect(page.getByRole("heading", { name: `${code}: code diff` })).toBeVisible();

  const files = page.getByRole("region", { name: "Changed files" });
  await expect(files).toContainText("e2e/marker.tf");
  await expect(files).toContainText("main.tf");

  const diff = page.getByRole("region", { name: `Code diff for ${code}` });
  await expect(diff).toContainText(`# e2e marker ${code}`);
  await expect(page.getByText("Written by Cursor Agent")).toBeVisible();
});
