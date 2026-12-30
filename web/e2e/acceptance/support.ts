// Shared helpers for the Stage C acceptance specs (T-C4, T-C5, T-C7, T-C8, T-C9). TEST-ONLY.
// The specs run against the sbe-e2e stack (web 127.0.0.1:13000, API 127.0.0.1:18000). The Python driver in
// api/tests/e2e does the stack work: identity switch, API stop and start, outage rows, and the simulated agent (the
// MCP client that stands in for Cursor).
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join, resolve } from "node:path";
import type { APIRequestContext } from "@playwright/test";
import { expect } from "@playwright/test";

export const API_URL = process.env.E2E_API_URL ?? "http://127.0.0.1:18000";
export const PROJECT = "proj-demo";

const API_FOLDER = resolve(__dirname, "..", "..", "..", "api");

// The Python that runs the driver. E2E_PYTHON wins (any Python 3; the driver uses only the standard library). Without it,
// the api/.venv of this worktree is used if present. A new worktree has no .venv, so the error says what to set.
function pythonPath(): string {
  const fromEnv = process.env.E2E_PYTHON?.trim();
  if (fromEnv) return fromEnv;
  const venv = join(API_FOLDER, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
  if (existsSync(venv)) return venv;
  throw new Error(
    `No Python for the acceptance driver: E2E_PYTHON is not set and ${venv} does not exist. Set E2E_PYTHON to a Python 3 executable.`,
  );
}

// Runs the stack driver (api/tests/e2e/stack.py) and returns its stdout. The driver reads E2E_COMPOSE_PROJECT for
// seed-inventory (required there, no default), so a spec that seeds its own stack names that stack in the environment.
export function stack(args: string[]): string {
  return execFileSync(pythonPath(), ["-m", "tests.e2e.stack", ...args], {
    cwd: API_FOLDER,
    encoding: "utf8",
    timeout: 900_000,
  });
}

// Runs the simulated agent (MCP client) once and returns its JSON reply.
// `fail` claims, prints JSON, then waits for one stdin line before marking Failed. execFileSync closes stdin
// unless `input` is set, so fail would exit 1 with "stdin closed before the go-ahead line".
export function simulatedAgent(args: string[]): Record<string, unknown> {
  const out = execFileSync(pythonPath(), ["-m", "tests.e2e.simulated_agent", ...args], {
    cwd: API_FOLDER,
    encoding: "utf8",
    timeout: 120_000,
    ...(args[0] === "fail" ? { input: "\n" } : {}),
  });
  return JSON.parse(out.trim().split("\n").pop() ?? "{}") as Record<string, unknown>;
}

// The login the running API resolves. A spec checks it first, so it never reports on the wrong identity.
export async function expectIdentity(request: APIRequestContext, login: string): Promise<void> {
  const me = await request.get(`${API_URL}/api/v1/me`);
  expect(me.status(), "the API must answer for the test identity").toBe(200);
  expect((await me.json()).login).toBe(login);
}

export const RUN = `${Date.now().toString(36)}${Math.floor(Math.random() * 1000)}`;

export function newSummary(tag: string): string {
  return `E2E ${tag} ${RUN}${Math.floor(Math.random() * 1000)}`;
}

// Mock VPC is 10.10.0.0/16. Seeded subnets occupy 10.10.1.0/24 and 10.10.2.0/24. Each call takes a distinct /24
// inside that VPC so helper-created requests do not overlap each other or the seed. An identical open request is refused.
let nextInVpcOctet = 40 + (Date.now() % 80);
function cidrInsideMockVpc(): string {
  const octet = nextInVpcOctet++;
  return `10.10.${octet}.0/24`;
}

// A valid aws_subnet configuration matching SUBNET_FIELDS and the mock VPC contract used by flows.spec.ts.
export function subnetConfiguration(): Record<string, string> {
  return {
    vpc_id: "vpc-mock-01",
    subnet_name: `e2e-acc-${RUN}${Math.floor(Math.random() * 1000)}`,
    cidr_block: cidrInsideMockVpc(),
    availability_zone: "mock-az-a",
    route_table_id: "rtb-mock-private",
  };
}

// Creates a dashboard request through the REST API as the running identity. Returns the request code.
export async function createDashboardRequest(request: APIRequestContext, summary: string): Promise<string> {
  const key = `e2e-${RUN}-${Math.floor(Math.random() * 1e9)}-key`;
  const created = await request.post(`${API_URL}/api/v1/projects/${PROJECT}/requests`, {
    headers: { "Idempotency-Key": key },
    data: {
      target_key: "unified-uat",
      operation: "create",
      resource_type: "aws_subnet",
      summary,
      configuration: subnetConfiguration(),
    },
  });
  expect(created.status(), await created.text()).toBe(201);
  return (await created.json()).code as string;
}
