// T-C17 (browser part, C1-4): the route guard. A signed-in non-member, or a signed-out visitor, must not reach a project
// page. TEST-ONLY. Runs against the sbe-e2e stack (web 127.0.0.1:13000, API 127.0.0.1:18000).
//
// Guard layers:
// - proxy.ts answers the project overview, project settings, request detail, diff and plan routes. When the API answers
//   403 or 404 for the project, the proxy answers 404 with a rewrite to /__not-found__ (DEF-07). Next renders the app's
//   styled not-found page (app/not-found.tsx, "Page not found") inside the shell with HTTP 404. The proxy writes no text
//   of its own and the target carries no project data. This spec reads the status and that page. It fails when proxy.ts
//   is removed, because a project route then answers 200 with the project data or an error state.
// - The SSE proxy (/api/events) passes the API's 403, 404 or 401 through as a status only. The spec checks the status.
// - The list pages (/requests, /users) decide in the page itself. The spec checks that no project data is shown.
//
// Visitors:
// - Signed-in non-member: the admin creates a project, and the stack runs as e2e-requester, who is not a member of it.
//   A positive control at the end switches back to the admin and shows that the same project page opens for a member,
//   so the 404 above is the refusal of a non-member and not a broken route.
// - Signed-out visitor: the browser has no session of its own. The API resolves the test login on every request and
//   answers 401 when that login is inactive. The spec sets e2e-requester to "disabled" in the sbe-e2e database, through
//   the stack's own database container, and restores "active" in a finally block. proxy.ts passes a 401 through, so
//   for a signed-out visitor the guard is the API plus the page, and the spec checks that no project data is shown.
//
// Not covered here: the mutations (server actions in web/app/projects/actions.ts) and the diff revision check (C5-4).
import { execFileSync } from "node:child_process";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { API_URL, RUN, expectIdentity, stack } from "./support";

// The not-found page the guard renders (web/app/not-found.tsx, reached through the rewrite in web/proxy.ts). A change of
// that heading must change this spec too.
const GUARD_NOT_FOUND_COPY = "Page not found";
// The code is not created: the API checks membership before the request, so any code gets the same refusal.
const REQUEST_CODE = "REQ-C17-0001";

function slugFor(tag: string): string {
  return `e2e-${tag}-${RUN}`.toLowerCase().replace(/[^a-z0-9-]/g, "").slice(0, 60);
}

// The admin creates the project. The admin is its only member.
async function createPrivateProject(request: APIRequestContext, slug: string, name: string): Promise<void> {
  const created = await request.post(`${API_URL}/api/v1/projects`, {
    data: { slug, name, description: "Only the admin who created it is a member." },
  });
  expect(created.status(), await created.text()).toBe(201);
}

// Sets the status of the e2e-requester login. The command runs inside the database container of the sbe-e2e project,
// with the container's own POSTGRES_USER and POSTGRES_DB. No password or connection string is passed from this spec.
function setRequesterStatus(status: "active" | "disabled"): void {
  const ids = execFileSync(
    "docker",
    [
      "ps",
      "-q",
      "--no-trunc",
      "--filter",
      "label=com.docker.compose.project=sbe-e2e",
      "--filter",
      "label=com.docker.compose.service=db",
    ],
    { encoding: "utf8", timeout: 30_000 },
  )
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line.length > 0);
  if (ids.length !== 1) throw new Error(`expected one database container in sbe-e2e, found ${ids.length}`);
  execFileSync(
    "docker",
    ["exec", "-i", ids[0], "sh", "-c", 'psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
    {
      encoding: "utf8",
      input: `UPDATE users SET status = '${status}' WHERE login = 'e2e-requester';\n`,
      timeout: 60_000,
    },
  );
}

// The project name and the overview labels must not be in the page HTML (the rendered DOM and the data sent with it).
async function expectNoProjectData(page: Page, path: string, name: string): Promise<void> {
  const html = await page.content();
  expect(html, `${path} must not contain the project name`).not.toContain(name);
  expect(html, `${path} must not contain the project overview`).not.toContain("Your role");
}

test("T-C17: a signed-in non-member gets the route guard's not-found page on every project route, and no project data", async ({
  page,
  request,
}) => {
  test.setTimeout(300_000);
  await expectIdentity(request, "e2e-admin");

  const slug = slugFor("c17-member");
  const name = `E2E C17 private ${RUN}`;
  await createPrivateProject(request, slug, name);

  let asRequester = false;
  try {
    stack(["identity", "requester"]);
    asRequester = true;
    await expectIdentity(request, "e2e-requester");

    const refused = await request.get(`${API_URL}/api/v1/projects/${slug}`);
    expect([403, 404], "the API must refuse the non-member for the project").toContain(refused.status());

    const guarded = [
      `/projects/${slug}`,
      `/projects/${slug}/settings`,
      `/requests/${REQUEST_CODE}?project=${slug}`,
      `/requests/${REQUEST_CODE}/diff?project=${slug}`,
      `/requests/${REQUEST_CODE}/plan?project=${slug}`,
    ];
    for (const path of guarded) {
      const response = await page.goto(path);
      expect(response?.status(), `${path} must be answered by the route guard with 404`).toBe(404);
      await expect(page.locator("main"), `${path} must show the styled not-found page`).toContainText(GUARD_NOT_FOUND_COPY);
      await expectNoProjectData(page, path, name);
    }

    // The list pages decide in the page itself. The page shows the not-found state, never the project.
    for (const path of [`/requests?project=${slug}`, `/users?project=${slug}`]) {
      const response = await page.goto(path);
      if (response?.status() !== 404) {
        await expect(page.locator("main"), `${path} must show the not-found state`).toContainText("Project not found", {
          timeout: 15_000,
        });
      }
      await expectNoProjectData(page, path, name);
    }

    // The SSE proxy passes the API's refusal through as a status only.
    const stream = await page.request.get(`/api/events?project=${slug}`, { timeout: 15_000 });
    expect([403, 404], "the SSE proxy must refuse the non-member with a status only").toContain(stream.status());

    // Positive control: the same project page opens for its member. The refusal above is the guard's, not a broken route.
    stack(["identity", "admin"]);
    asRequester = false;
    await expectIdentity(request, "e2e-admin");
    const member = await page.goto(`/projects/${slug}`);
    expect(member?.status(), "the member must reach the project page").toBe(200);
    await expect(page.locator("main"), "the member must see the project").toContainText(name, { timeout: 15_000 });
  } finally {
    if (asRequester) stack(["identity", "admin"]);
  }
});

test("T-C17: a signed-out visitor reaches no project page and sees no project data", async ({ page, request }) => {
  test.setTimeout(300_000);
  await expectIdentity(request, "e2e-admin");

  const slug = slugFor("c17-signed-out");
  const name = `E2E C17 signed-out ${RUN}`;
  await createPrivateProject(request, slug, name);

  let asRequester = false;
  let disabled = false;
  try {
    stack(["identity", "requester"]);
    asRequester = true;
    await expectIdentity(request, "e2e-requester");

    // The login becomes inactive, so the API treats the visitor as signed out (401 on every project call).
    setRequesterStatus("disabled");
    disabled = true;
    const signedOut = await request.get(`${API_URL}/api/v1/projects/${slug}`);
    expect(signedOut.status(), "an inactive login must be signed out at the API").toBe(401);

    const routes = [
      `/projects/${slug}`,
      `/projects/${slug}/settings`,
      `/requests/${REQUEST_CODE}?project=${slug}`,
      `/requests/${REQUEST_CODE}/diff?project=${slug}`,
      `/requests?project=${slug}`,
    ];
    for (const path of routes) {
      await page.goto(path);
      await expectNoProjectData(page, path, name);
    }

    // The SSE proxy passes the API's 401 through as a status.
    const stream = await page.request.get(`/api/events?project=${slug}`, { timeout: 15_000 });
    expect(stream.status(), "the SSE proxy must pass the 401 through as a status").toBe(401);
  } finally {
    if (disabled) setRequesterStatus("active");
    if (asRequester) stack(["identity", "admin"]);
  }
});
