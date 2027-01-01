// Stage K browser check for the disconnect of a connection reference (K05). It WRITES: it creates a project and a
// connection reference on the API it is pointed at. It is therefore guarded and runs only on a disposable QA stack:
//   E2E_QA_MARKER=sbe-qa-disposable-k05-v1 \
//   E2E_DISPOSABLE_TARGET=<the exact E2E_API_URL of the disposable stack> \
//   E2E_BASE_URL=<its web URL> E2E_API_URL=<its API URL> \
//     npx playwright test --project=stages e2e/stages/k/k05-disconnect-localhost.spec.ts
// Two guards apply. The environment guard (marker, matching target, no laptop defaults) skips the tests with the reason.
// The network guard, run before any write, refuses a target that resolves to this machine on the laptop ports (8000 for
// the API, 3000 for the web) and any host.docker.internal target. The laptop's own data is never written by this file.
import { lookup } from "node:dns/promises";
import { networkInterfaces } from "node:os";
import { expect, test, type APIRequestContext } from "@playwright/test";

const QA_MARKER = "sbe-qa-disposable-k05-v1";
const LAPTOP_DEFAULTS = ["http://127.0.0.1:8000", "http://127.0.0.1:3000", "http://localhost:8000", "http://localhost:3000"];
const LAPTOP_PORTS = ["8000", "3000"];
const API = process.env.E2E_API_URL ?? "http://127.0.0.1:8000";
const RUN = Date.now().toString(36);
const SLUG = `e2e-k05-${RUN}`;
const REF = { kind: "git", label: `e2e-git-${RUN}`, reference: `e2e-git-ref-${RUN}` };

// Returns the reason the environment guard refuses, or "" when the target is a disposable QA stack. Pure.
export function disposableGuardReason(env: Record<string, string | undefined> = process.env): string {
  if (env.E2E_QA_MARKER !== QA_MARKER) return `E2E_QA_MARKER is not set to ${QA_MARKER}`;
  const target = env.E2E_DISPOSABLE_TARGET ?? "";
  if (!target) return "E2E_DISPOSABLE_TARGET is not set (it must equal E2E_API_URL of the disposable stack)";
  if (target !== (env.E2E_API_URL ?? "")) return "E2E_DISPOSABLE_TARGET does not match E2E_API_URL";
  if (LAPTOP_DEFAULTS.some((d) => target.startsWith(d))) return "the target is the laptop stack, which this file never writes to";
  if (new URL(target).hostname === "host.docker.internal") return "the target is host.docker.internal, the laptop stack";
  return "";
}

// Returns the reason the network guard refuses one URL, or "". Pure: the addresses are looked up by the caller.
// addresses: what the URL's host resolves to. localAddresses: this machine's own interface addresses.
export function laptopTargetReason(url: string, addresses: string[], localAddresses: string[]): string {
  const parsed = new URL(url);
  const port = parsed.port || (parsed.protocol === "https:" ? "443" : "80");
  if (parsed.hostname === "host.docker.internal") return `${url} is host.docker.internal, the laptop stack`;
  const onThisMachine = addresses.some((a) => a.startsWith("127.") || a === "::1" || localAddresses.includes(a));
  if (LAPTOP_PORTS.includes(port) && onThisMachine) return `${url} answers on the laptop port ${port}`;
  return "";
}

async function networkReason(url: string): Promise<string> {
  if (!url) return "";
  const addresses = (await lookup(new URL(url).hostname, { all: true })).map((a) => a.address);
  const localAddresses = Object.values(networkInterfaces()).flatMap((list) => (list ?? []).map((i) => i.address));
  return laptopTargetReason(url, addresses, localAddresses);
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
    // Network guard first: it must run before any write, and it throws so the run reports the refusal.
    const reasons = [await networkReason(API), await networkReason(process.env.E2E_BASE_URL ?? "")].filter(Boolean);
    if (reasons.length > 0) throw new Error(`K05 refused before any write: ${reasons.join("; ")}`);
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
  test("the environment guard refuses without the marker, the laptop defaults and a mismatched target", () => {
    expect(disposableGuardReason({})).toContain("E2E_QA_MARKER");
    const laptop = { E2E_QA_MARKER: QA_MARKER, E2E_API_URL: "http://127.0.0.1:8000", E2E_DISPOSABLE_TARGET: "http://127.0.0.1:8000" };
    expect(disposableGuardReason(laptop)).toContain("laptop stack");
    const mismatch = { E2E_QA_MARKER: QA_MARKER, E2E_API_URL: "http://qa.example:8000", E2E_DISPOSABLE_TARGET: "http://qa.example:9000" };
    expect(disposableGuardReason(mismatch)).toContain("does not match");
    const docker = { E2E_QA_MARKER: QA_MARKER, E2E_API_URL: "http://host.docker.internal:18000", E2E_DISPOSABLE_TARGET: "http://host.docker.internal:18000" };
    expect(disposableGuardReason(docker)).toContain("host.docker.internal");
  });

  test("the environment guard accepts only the exact marker and a matching non-laptop target", () => {
    const qa = { E2E_QA_MARKER: QA_MARKER, E2E_API_URL: "http://qa.example:18000", E2E_DISPOSABLE_TARGET: "http://qa.example:18000" };
    expect(disposableGuardReason(qa)).toBe("");
    expect(disposableGuardReason({ ...qa, E2E_QA_MARKER: "wrong" })).toContain("E2E_QA_MARKER");
  });

  test("the network guard refuses a laptop address on the laptop ports, and a LAN address on them too", () => {
    const local = ["192.168.1.20"];
    expect(laptopTargetReason("http://127.0.0.1:8000", ["127.0.0.1"], local)).toContain("laptop port 8000");
    expect(laptopTargetReason("http://localhost:3000", ["127.0.0.1"], local)).toContain("laptop port 3000");
    expect(laptopTargetReason("http://192.168.1.20:8000", ["192.168.1.20"], local)).toContain("laptop port 8000");
    expect(laptopTargetReason("http://host.docker.internal:18000", ["192.168.65.254"], local)).toContain("host.docker.internal");
  });

  test("the network guard allows a disposable stack on its own ports, even on this machine", () => {
    const local = ["192.168.1.20"];
    expect(laptopTargetReason("http://127.0.0.1:18000", ["127.0.0.1"], local)).toBe("");
    expect(laptopTargetReason("http://192.168.1.20:13000", ["192.168.1.20"], local)).toBe("");
    expect(laptopTargetReason("http://qa.example:8000", ["203.0.113.10"], local)).toBe("");
  });
});
