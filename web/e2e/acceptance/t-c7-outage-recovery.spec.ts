// T-C7 (browser part): the API is stopped for about 20 s and started again. The dashboard shows a reconnecting
// status during the outage, then recovers without a reload, and the events written during the outage appear.
// The outage events are written with psql as the owner role (api/tests/e2e/outage_events.sql), because a stopped API
// cannot write them. The API is always started again at the end, even when the test fails.
import { expect, test } from "@playwright/test";
import { PROJECT, RUN, expectIdentity, stack } from "./support";

const OUTAGE_SECONDS = 20;

test("T-C7: the API is stopped for 20 s; the dashboard reconnects, recovers, and shows the missed events", async ({
  page,
  request,
}) => {
  test.setTimeout(300_000);
  await expectIdentity(request, "e2e-admin");

  // Outage tag: lower-case letters and digits, at most 12 characters (the driver checks it).
  const tag = `t${RUN}`.toLowerCase().replace(/[^a-z0-9]/g, "").slice(0, 12);
  const summaries = [1, 2].map((index) => `Outage event ${tag} ${index} (written while the API was stopped)`);

  await page.goto(`/?project=${PROJECT}`);
  const status = page.getByRole("status").filter({ hasText: /Live updates|Reconnecting|Connecting/ });
  await expect(status).toContainText("Live updates on", { timeout: 15_000 });

  let apiStopped = false;
  try {
    const stoppedAt = Date.now();
    stack(["stop-api"]);
    apiStopped = true;

    await expect(status, "the dashboard must show a reconnecting status during the outage").toContainText(
      /Reconnecting to live updates/,
      { timeout: 45_000 },
    );
    stack(["outage-events", tag, "2"]);

    const remaining = stoppedAt + OUTAGE_SECONDS * 1000 - Date.now();
    if (remaining > 0) await page.waitForTimeout(remaining);

    stack(["start-api"]);
    apiStopped = false;

    await expect(status, "the dashboard must recover to live updates without a reload").toContainText(
      "Live updates on",
      { timeout: 90_000 },
    );
    for (const summary of summaries) {
      await expect(page.getByText(summary), "an event written during the outage must appear").toBeVisible({
        timeout: 30_000,
      });
    }
  } finally {
    if (apiStopped) stack(["start-api"]);
  }
});
