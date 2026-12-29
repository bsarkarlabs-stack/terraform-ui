// T-C10 (browser part): the states of the connected pages. Empty and error states are checked here. The not-found
// state for an unknown project is in e2e/pages.spec.ts (T-C10). The loading state (the Suspense fallback
// "Loading this page") is not checked: it appears only while the server renders, and the stack has no slow-API hook to
// hold it open, so a browser assertion would be timing-dependent. Not run yet: the stack is held by the senior
// reliability developer. The API is always started again at the end, even when the test fails.
import { expect, test } from "@playwright/test";
import { API_URL, PROJECT, RUN, expectIdentity, stack } from "./support";

test("T-C10: an empty project shows the empty states on its pages, not a blank page", async ({ page, request }) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");

  const slug = `e2e-c10-${RUN}`.toLowerCase().replace(/[^a-z0-9-]/g, "").slice(0, 60);
  const created = await request.post(`${API_URL}/api/v1/projects`, {
    data: { slug, name: `E2E C10 empty ${RUN}`, description: "" },
  });
  expect(created.status(), await created.text()).toBe(201);

  await page.goto(`/projects/${slug}`);
  await expect(page.getByText("No targets yet")).toBeVisible();

  await page.goto(`/requests?project=${slug}`);
  await expect(page.getByText("No change requests yet")).toBeVisible();
});

test("T-C10: when the API cannot be reached, the page shows the error state, not a crash", async ({ page, request }) => {
  test.setTimeout(180_000);
  await expectIdentity(request, "e2e-admin");

  let apiStopped = false;
  try {
    stack(["stop-api"]);
    apiStopped = true;

    await page.goto(`/requests?project=${PROJECT}`);
    // Scoped to main: the Next.js route announcer is also role="alert" and made the bare locator ambiguous.
    await expect(page.locator("main").getByRole("alert")).toContainText("The platform API is not reachable", {
      timeout: 30_000,
    });
  } finally {
    if (apiStopped) stack(["start-api"]);
  }
});

test("T-C10: an unknown project shows the Project not found state on a connected page", async ({ page, request }) => {
  test.setTimeout(60_000);
  await expectIdentity(request, "e2e-admin");

  await page.goto("/requests?project=no-such-project-xyz");
  await expect(page.locator("main")).toContainText("Project not found");
});
