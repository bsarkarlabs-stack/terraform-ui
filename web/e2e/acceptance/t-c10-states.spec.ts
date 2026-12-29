// T-C10 (browser part): the states of the connected pages. Loading, empty and error states are checked here. The
// not-found state for an unknown project is in e2e/pages.spec.ts (T-C10). The loading state is the Suspense fallback
// "Loading this page" (Streamed.tsx). It is checked deterministically: the API container is paused for a few seconds
// (test-only, docker pause), so the web server's API call stays open while the page shell shows the fallback. The API
// client gives up after 8 s, so the pause is released as soon as the fallback is seen. The API is always started
// again at the end, even when the test fails.
import { execFileSync } from "node:child_process";
import { expect, test } from "@playwright/test";
import { API_URL, PROJECT, RUN, expectIdentity, stack } from "./support";

// The API container of the sbe-e2e project (docker compose -p sbe-e2e, service api).
const API_CONTAINER = "sbe-e2e-api-1";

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

test("T-C10: while the API data is loading, the page shows the loading state, then the content", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await expectIdentity(request, "e2e-admin");

  let paused = false;
  try {
    execFileSync("docker", ["pause", API_CONTAINER], { stdio: "ignore" });
    paused = true;

    // The commit is the first byte of the page; the shell with the fallback follows at once.
    await page.goto(`/audit?project=${PROJECT}`, { waitUntil: "commit" });
    await expect(page.getByText("Loading this page")).toBeVisible({ timeout: 6_000 });
  } finally {
    if (paused) execFileSync("docker", ["unpause", API_CONTAINER], { stdio: "ignore" });
  }

  await expect(page.getByRole("heading", { name: "Audit log" })).toBeVisible({ timeout: 30_000 });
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
    // 45 s, not 30 s: the whole run took 32.8 s with stop-api and start-api, so 30 s left no margin (harness timing only).
    await expect(page.locator("main").getByRole("alert")).toContainText("The platform API is not reachable", {
      timeout: 45_000,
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
