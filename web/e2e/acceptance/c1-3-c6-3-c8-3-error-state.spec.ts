// C1-3, C6-3, C8-3: error-state check. TEST-ONLY. Runs against the sbe-e2e stack (web 127.0.0.1:13000, API
// 127.0.0.1:18000), as the test identity e2e-admin. Not run in this task.
//
// Mechanism: Playwright request interception forces a 503 from one connected route the browser calls itself, the
// dashboard's live-update proxy /api/events. 503 is the status the proxy itself answers when the API is unavailable
// (app/api/events/route.ts). A non-200 answer closes the stream (readyState CLOSED), so the browser stops retrying, and
// LiveUpdates.tsx reopens the stream with a backoff. The check is:
//   - the page shows its error state (the reconnecting status), not a blank page and not the app error boundary;
//   - the page keeps its content and does not show the raw error text;
//   - when the route is restored, the page recovers to live updates without a reload.
//
// Limitation: the server-rendered pages call the API from the Next.js server, so a browser-side interception cannot
// reach them. Their "API not reachable" error state is covered by T-C10 in t-c10-states.spec.ts (the API is stopped).
// A 500 from a server-rendered page would need a test-only fault in the stack driver, which this spec does not add.
import { expect, test } from "@playwright/test";
import { PROJECT, expectIdentity } from "./support";

const isEventStream = (url: URL) => url.pathname === "/api/events";

// The text the test route answers with. It must never reach the page.
const RAW_TEST_TEXT = "TEST-ONLY internal error body";

test("C1-3, C6-3, C8-3: a 503 from the live-update route shows the error state, keeps the page, and recovers", async ({
  page,
  request,
}) => {
  test.setTimeout(180_000);
  await expectIdentity(request, "e2e-admin");

  let failing = true;
  let failed = 0;
  let passed = 0;
  await page.route(isEventStream, async (route) => {
    if (failing) {
      failed += 1;
      await route.fulfill({ status: 503, contentType: "text/plain; charset=utf-8", body: RAW_TEST_TEXT });
      return;
    }
    passed += 1;
    await route.continue();
  });

  const response = await page.goto(`/?project=${PROJECT}`);
  expect(response?.status(), "the page itself must still render").toBe(200);

  const status = page.getByRole("status").filter({ hasText: /Live updates|Reconnecting|Connecting/ });
  await expect(status, "a 503 on the live route must show the reconnecting error state").toContainText(
    /Reconnecting to live updates/,
    { timeout: 20_000 },
  );
  expect(failed, "the route must have answered 503").toBeGreaterThan(0);

  // Not a blank page, not the app error boundary, and no raw error text.
  const main = page.locator("main");
  await expect(main.getByRole("heading", { name: "Recent requests" })).toBeVisible();
  await expect(main.getByRole("heading", { name: "Targets" })).toBeVisible();
  await expect(page.getByText("Something went wrong on this page")).toHaveCount(0);
  await expect(page.getByText(RAW_TEST_TEXT)).toHaveCount(0);

  // Marks this page instance. A full reload would clear the marker.
  await page.evaluate(() => {
    (window as unknown as Record<string, unknown>).__t_c1_error_marker = "same-page";
  });

  // Restore the route. The page reopens the stream after its backoff (at most 15 s between attempts).
  failing = false;
  await expect(status, "the page must recover to live updates after the route is restored").toContainText(
    "Live updates on",
    { timeout: 90_000 },
  );
  expect(passed, "the restored stream must be served through the route").toBeGreaterThan(0);
  await expect(main.getByRole("heading", { name: "Recent requests" })).toBeVisible();

  const marker = await page.evaluate(() => (window as unknown as Record<string, unknown>).__t_c1_error_marker);
  expect(marker, "the page must not have been reloaded").toBe("same-page");
});
