// Stage K browser check for the disconnect of a connection reference (K05). Runs against the laptop stack (web 3000,
// API 8000), not the sbe-e2e stack, and does not use the stack driver:
//   E2E_BASE_URL=http://127.0.0.1:3000 E2E_API_URL=http://127.0.0.1:8000 \
//     npx playwright test --project=stages e2e/stages/k/k05-disconnect-localhost.spec.ts
// K05 creates its own project and its own connection reference (RUN keeps reruns apart), then removes that reference
// through the UI. It lives in its own file so that running the K04 spec never creates a project.
import { expect, test, type APIRequestContext } from "@playwright/test";

const API = process.env.E2E_API_URL ?? "http://127.0.0.1:8000";
const RUN = Date.now().toString(36);
const SLUG = `e2e-k05-${RUN}`;
const REF = { kind: "git", label: `e2e-git-${RUN}`, reference: `e2e-git-ref-${RUN}` };

async function createProject(request: APIRequestContext): Promise<void> {
  const created = await request.post(`${API}/api/v1/projects`, {
    data: { slug: SLUG, name: `E2E K05 ${RUN}`, description: "Stage K browser test project (localhost)." },
  });
  expect(created.status(), await created.text()).toBe(201);
}

async function listReferences(request: APIRequestContext): Promise<{ label: string }[]> {
  const listed = await request.get(`${API}/api/v1/projects/${SLUG}/connection-refs`);
  expect(listed.status(), await listed.text()).toBe(200);
  return listed.json();
}

test.describe("K05: disconnect a connection reference (localhost)", () => {
  test.describe.configure({ mode: "serial" });
  test.setTimeout(120_000);

  test.beforeAll(async ({ playwright }) => {
    const request = await playwright.request.newContext();
    await createProject(request);
    const added = await request.post(`${API}/api/v1/projects/${SLUG}/connection-refs`, { data: REF });
    expect(added.status(), await added.text()).toBe(201);
    await request.dispose();
  });

  test("Keep leaves the reference in place", async ({ page, request }) => {
    await page.goto(`/onboarding?step=connect&project=${SLUG}`);
    await page.getByRole("button", { name: `Disconnect ${REF.label}` }).click();
    await expect(page.getByRole("button", { name: `Confirm disconnect ${REF.label}` })).toBeVisible();
    await page.getByRole("button", { name: `Keep ${REF.label}` }).click();
    await expect(page.getByRole("button", { name: `Disconnect ${REF.label}` })).toBeVisible();
    expect((await listReferences(request)).map((r) => r.label)).toContain(REF.label);
  });

  test("a second click confirms and removes the reference", async ({ page, request }) => {
    await page.goto(`/onboarding?step=connect&project=${SLUG}`);
    await page.getByRole("button", { name: `Disconnect ${REF.label}` }).click();
    await page.getByRole("button", { name: `Confirm disconnect ${REF.label}` }).click();
    await expect(page.getByText("No connection references are saved for this project.")).toBeVisible();
    expect((await listReferences(request)).map((r) => r.label)).not.toContain(REF.label);
  });
});
