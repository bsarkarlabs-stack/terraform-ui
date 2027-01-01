// Stage K browser check for the disconnect of a connection reference (K05). It WRITES: it creates a project and a
// connection reference on the API it is pointed at. It is therefore guarded and runs only on a disposable QA stack:
//   E2E_QA_MARKER=sbe-qa-disposable-k05-v1 \
//   E2E_DISPOSABLE_TARGET=<the exact E2E_API_URL of the disposable stack> \
//   E2E_BASE_URL=<its web URL> E2E_API_URL=<its API URL> \
//     npx playwright test --project=stages e2e/stages/k/k05-disconnect-localhost.spec.ts
// The guard refuses the laptop defaults (web 127.0.0.1:3000, API 127.0.0.1:8000) and any run without the marker, and
// it checks that the API answers /health before any write. When the guard refuses, the tests are skipped with the reason
// and nothing is created. The laptop's own data is never written by this file.
import { expect, test, type APIRequestContext } from "@playwright/test";

const QA_MARKER = "sbe-qa-disposable-k05-v1";
const LAPTOP_DEFAULTS = ["http://127.0.0.1:8000", "http://127.0.0.1:3000", "http://localhost:8000", "http://localhost:3000"];
const API = process.env.E2E_API_URL ?? "http://127.0.0.1:8000";
const RUN = Date.now().toString(36);
const SLUG = `e2e-k05-${RUN}`;
const REF = { kind: "git", label: `e2e-git-${RUN}`, reference: `e2e-git-ref-${RUN}` };

// Returns the reason the guard refuses, or "" when the target is a disposable QA stack. Pure: no network, no writes.
export function disposableGuardReason(env: NodeJS.ProcessEnv = process.env): string {
  if (env.E2E_QA_MARKER !== QA_MARKER) return `E2E_QA_MARKER is not set to ${QA_MARKER}`;
  const target = env.E2E_DISPOSABLE_TARGET ?? "";
  if (!target) return "E2E_DISPOSABLE_TARGET is not set (it must equal E2E_API_URL of the disposable stack)";
  if (target !== (env.E2E_API_URL ?? "")) return "E2E_DISPOSABLE_TARGET does not match E2E_API_URL";
  if (LAPTOP_DEFAULTS.some((d) => target.startsWith(d))) return "the target is the laptop stack, which this file never writes to";
  return "";
}

const refused = disposableGuardReason();

async function createProject(request: APIRequestContext): Promise<void> {
  const created = await request.post(`${API}/api/v1/projects`, {
    data: { slug: SLUG, name: `E2E K05 ${RUN}`, description: "Stage K browser test project (disposable QA stack)." },
  });
  expect(created.status(), await created.text()).toBe(201);
}

async function listReferences(request: APIRequestContext): Promise<{ label: string }[]> {
  const listed = await request.get(`${API}/api/v1/projects/${SLUG}/connection-refs`);
  expect(listed.status(), await listed.text()).toBe(200);
  return listed.json();
}

test.describe("K05: disconnect a connection reference (disposable QA stack only)", () => {
  test.skip(refused !== "", `K05 is guarded and did not run: ${refused}`);
  test.describe.configure({ mode: "serial" });
  test.setTimeout(120_000);

  test.beforeAll(async ({ playwright }) => {
    const request = await playwright.request.newContext();
    // Verify the target answers before any write.
    const health = await request.get(`${API}/health`);
    expect(health.status(), "the disposable API must answer /health before K05 writes").toBe(200);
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

test.describe("guard", () => {
  test("refuses without the marker, the laptop defaults and a mismatched target", () => {
    expect(disposableGuardReason({})).toContain("E2E_QA_MARKER");
    const laptop = { E2E_QA_MARKER: QA_MARKER, E2E_API_URL: "http://127.0.0.1:8000", E2E_DISPOSABLE_TARGET: "http://127.0.0.1:8000" };
    expect(disposableGuardReason(laptop)).toContain("laptop stack");
    const mismatch = { E2E_QA_MARKER: QA_MARKER, E2E_API_URL: "http://qa.example:8000", E2E_DISPOSABLE_TARGET: "http://qa.example:9000" };
    expect(disposableGuardReason(mismatch)).toContain("does not match");
  });

  test("accepts only the exact marker and a matching non-laptop target", () => {
    const qa = { E2E_QA_MARKER: QA_MARKER, E2E_API_URL: "http://qa.example:8000", E2E_DISPOSABLE_TARGET: "http://qa.example:8000" };
    expect(disposableGuardReason(qa)).toBe("");
    expect(disposableGuardReason({ ...qa, E2E_QA_MARKER: "wrong" })).toContain("E2E_QA_MARKER");
  });
});
