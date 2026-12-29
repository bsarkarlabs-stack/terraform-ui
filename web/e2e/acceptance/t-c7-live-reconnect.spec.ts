// A8 / C6-5 (live-update reconnect, browser part, with C6-3). TEST-ONLY. Runs against the sbe-e2e stack (web
// 127.0.0.1:13000, API 127.0.0.1:18000), as the test identity e2e-admin. Not run in this task.
//
// Mechanism: Playwright request interception on the dashboard's event stream route, the web proxy /api/events that the
// browser opens (LiveUpdates.tsx). The route is registered before the page loads, and it starts in the "drop" mode:
// every stream request is aborted, so the page shows "Reconnecting to live updates" and the browser keeps retrying.
// Two requests are created through the API during the drop. The route is then switched to "restore", the next retry
// passes through to the real API stream, and the page must catch up without a reload.
//
// Limitation: Playwright cannot cut a stream that route.continue() has already handed to the browser, so the drop starts
// with the page load and is not a mid-stream cut. The full outage (API stopped, then started) is covered by
// t-c7-outage-recovery.spec.ts. The assertions here are the reconnect, the catch-up and the no-duplicate rule.
//
// No existing live-update test hook is used: the rows are counted in the visible "Recent requests" table, and the
// page must keep the same window object (no full reload).
import { expect, test } from "@playwright/test";
import { PROJECT, createDashboardRequest, expectIdentity, newSummary } from "./support";

type StreamMode = "drop" | "restore";

// The web proxy path only. Query strings (project, last_event_id) are not part of the match.
const isEventStream = (url: URL) => url.pathname === "/api/events";

const RECONNECTING = /Reconnecting to live updates/;
const LIVE = "Live updates on";

test("A8 / C6-5: a dropped event stream reconnects, catches up on the missed requests, and shows no duplicates", async ({
  page,
  request,
}) => {
  test.setTimeout(240_000);
  await expectIdentity(request, "e2e-admin");

  let mode: StreamMode = "drop";
  let aborted = 0;
  let passed = 0;
  await page.route(isEventStream, async (route) => {
    if (mode === "drop") {
      aborted += 1;
      await route.abort("internetdisconnected");
      return;
    }
    passed += 1;
    await route.continue();
  });

  await page.goto(`/?project=${PROJECT}`);
  const status = page.getByRole("status").filter({ hasText: /Live updates|Reconnecting|Connecting/ });
  await expect(status, "a dropped stream must show the reconnecting status").toContainText(RECONNECTING, {
    timeout: 20_000,
  });
  expect(aborted, "the page must have tried to open the stream").toBeGreaterThan(0);

  // Marks this page instance. A full reload would clear the marker.
  await page.evaluate(() => {
    (window as unknown as Record<string, unknown>).__t_c7_reconnect_marker = "same-page";
  });

  // Requests created through the API while the stream is down. The page cannot see them yet.
  const summaries = [newSummary("t-c7-a"), newSummary("t-c7-b")];
  const codes: string[] = [];
  for (const summary of summaries) codes.push(await createDashboardRequest(request, summary));
  for (const code of codes) {
    await expect(page.getByRole("row").filter({ hasText: code })).toHaveCount(0);
  }

  // The browser keeps retrying into the interception while the drop lasts.
  const abortedBeforeHold = aborted;
  await page.waitForTimeout(3_000);
  expect(aborted, "the browser must keep retrying while the stream is dropped").toBeGreaterThan(abortedBeforeHold);
  await expect(status).toContainText(RECONNECTING);

  // Restore the route. The next retry reaches the real API stream, which replays everything after the last id.
  mode = "restore";
  await expect(status, "the dashboard must recover to live updates without a reload").toContainText(LIVE, {
    timeout: 90_000,
  });
  expect(passed, "the restored stream must be served through the route").toBeGreaterThan(0);

  for (const code of codes) {
    await expect(page.getByRole("row").filter({ hasText: code }), `request ${code} must appear after the catch-up`).toHaveCount(
      1,
      { timeout: 30_000 },
    );
  }

  // Let the replayed events settle, then check again: each missed request is shown once, never twice.
  await page.waitForTimeout(3_000);
  for (const code of codes) {
    await expect(page.getByRole("row").filter({ hasText: code }), `request ${code} must not be duplicated`).toHaveCount(1);
  }

  const marker = await page.evaluate(
    () => (window as unknown as Record<string, unknown>).__t_c7_reconnect_marker,
  );
  expect(marker, "the page must not have been reloaded").toBe("same-page");
});
