// TEST-ONLY mock of the platform API for the GAP-2 form specs. It is a small in-process HTTP server with fixed
// answers, so the web app can be checked without the Docker stack, the database or any AWS or GitHub call.
// The web server must be started with API_BASE_URL pointing at this server (see gap2-target-stack-forms.spec.ts).
// Only the routes the Environments page and its forms call are answered. Every other route is a 404.
//
// The POST answers follow the GAP-1 contract confirmed on gap/backend-followup (f551fcc):
// - targets: 201 on success; 400 {detail:{field,reason}} for a bad field (unknown aws_account_label); 409 with a string
//   detail for a duplicate key; 422 for an unknown field or a malformed key; 403 for a non-admin.
// - stacks: 201 on success; 400 {detail:{field,reason}} for target_key, source_dir, repository_label or state_key_ref;
//   409 with a string detail for a duplicate (target_key, source_dir) or state_key_ref; 422 for an unknown field; 403.
import { createServer, type IncomingMessage, type Server, type ServerResponse } from "node:http";

export const MOCK_PROJECT = "proj-demo";

export type MockReply = { status: number; body: unknown };

export type MockTarget = { key: string; label: string; environment: string; region_label: string; status: string };

export type MockStack = { target_key: string; source_dir: string; state_key_ref: string | null; status: string };

export type MockScenario = {
  // The caller's role in the project. Only an admin sees the forms, and the API answers 403 to anyone else.
  role: "admin" | "member";
  // AWS account references for the target form. An empty list shows the empty state; "error" fails the call.
  accounts: string[] | "error";
  // Repository references for the optional stack field.
  repositories: string[];
  targets: MockTarget[];
  stacks: MockStack[];
  // A forced answer for the next POST. null means the contract answer below is used.
  postTarget: MockReply | null;
  postStack: MockReply | null;
};

export function freshScenario(): MockScenario {
  return {
    role: "admin",
    accounts: ["uat-account"],
    repositories: ["platform-terraform"],
    targets: [],
    stacks: [],
    postTarget: null,
    postStack: null,
  };
}

export type MockApi = { url: string; scenario: MockScenario; close: () => Promise<void> };

const TARGET_FIELDS = ["key", "label", "aws_account_label", "environment", "region_label", "branch"];
const STACK_FIELDS = ["target_key", "source_dir", "repository_label", "state_key_ref"];
const KEY_PATTERN = /^[a-z0-9][a-z0-9-]{0,62}$/;

function send(response: ServerResponse, status: number, body: unknown): void {
  response.writeHead(status, { "content-type": "application/json" });
  response.end(JSON.stringify(body));
}

async function readJson(request: IncomingMessage): Promise<Record<string, unknown>> {
  const chunks: Buffer[] = [];
  for await (const chunk of request) chunks.push(chunk as Buffer);
  const text = Buffer.concat(chunks).toString("utf8");
  const parsed: unknown = text === "" ? {} : JSON.parse(text);
  return parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : {};
}

// FastAPI-style 422 list for the unknown fields of a body.
function unknownFields(input: Record<string, unknown>, allowed: string[]): { loc: string[]; msg: string; type: string }[] {
  return Object.keys(input)
    .filter((name) => !allowed.includes(name))
    .map((name) => ({ loc: ["body", name], msg: "Extra inputs are not permitted", type: "extra_forbidden" }));
}

function projectOf(scenario: MockScenario) {
  return {
    slug: MOCK_PROJECT,
    name: "Demo project",
    role: scenario.role,
    description: "",
    policy_label: "Default",
  };
}

// Starts the mock on 127.0.0.1 and the given port. The caller mutates `scenario` between steps.
export async function startMockApi(port: number): Promise<MockApi> {
  const scenario = freshScenario();
  const server: Server = createServer(async (request, response) => {
    const path = (request.url ?? "/").split("?")[0];
    const method = request.method ?? "GET";
    const projectBase = `/api/v1/projects/${MOCK_PROJECT}`;

    if (method === "GET" && path === "/api/v1/projects") return send(response, 200, [projectOf(scenario)]);
    if (method === "GET" && path === "/api/v1/me") return send(response, 200, { login: "gap2-mock", platform_admin: false });
    if (method === "GET" && path === projectBase) return send(response, 200, projectOf(scenario));
    if (method === "GET" && path === `${projectBase}/targets`) return send(response, 200, scenario.targets);

    if (method === "GET" && path === `${projectBase}/connections`) {
      if (scenario.accounts === "error") return send(response, 500, { detail: "mock failure" });
      const aws_accounts = scenario.accounts.map((label) => ({
        label,
        environment: "uat",
        connection_status: "ok",
        status: "active",
      }));
      const repositories = scenario.repositories.map((label) => ({
        label,
        repo_ref: "mock-source",
        default_branch: "main",
        status: "active",
      }));
      return send(response, 200, { aws_accounts, repositories });
    }

    if (method === "POST" && path === `${projectBase}/targets`) {
      if (scenario.role !== "admin") return send(response, 403, { detail: "Forbidden" });
      const input = await readJson(request);
      if (scenario.postTarget) return send(response, scenario.postTarget.status, scenario.postTarget.body);
      const extra = unknownFields(input, TARGET_FIELDS);
      if (extra.length > 0) return send(response, 422, { detail: extra });
      const key = String(input.key ?? "");
      if (!KEY_PATTERN.test(key)) {
        return send(response, 422, { detail: [{ loc: ["body", "key"], msg: "String should match pattern", type: "string_pattern_mismatch" }] });
      }
      const accountList = Array.isArray(scenario.accounts) ? scenario.accounts : [];
      if (!accountList.includes(String(input.aws_account_label))) {
        return send(response, 400, {
          detail: { field: "aws_account_label", reason: "Choose an AWS account reference that exists in this project." },
        });
      }
      if (scenario.targets.some((t) => t.key === key)) {
        return send(response, 409, { detail: "An environment target with this key already exists." });
      }
      const created: MockTarget = {
        key,
        label: String(input.label),
        environment: String(input.environment),
        region_label: String(input.region_label),
        status: "active",
      };
      scenario.targets.push(created);
      return send(response, 201, created);
    }

    if (method === "POST" && path === `${projectBase}/stacks`) {
      if (scenario.role !== "admin") return send(response, 403, { detail: "Forbidden" });
      const input = await readJson(request);
      if (scenario.postStack) return send(response, scenario.postStack.status, scenario.postStack.body);
      const extra = unknownFields(input, STACK_FIELDS);
      if (extra.length > 0) return send(response, 422, { detail: extra });
      const targetKey = String(input.target_key ?? "");
      if (!scenario.targets.some((t) => t.key === targetKey)) {
        return send(response, 400, { detail: { field: "target_key", reason: "Choose an environment target of this project." } });
      }
      const repository = input.repository_label;
      if (repository !== null && repository !== undefined && !scenario.repositories.includes(String(repository))) {
        return send(response, 400, { detail: { field: "repository_label", reason: "Choose a repository of this project." } });
      }
      const sourceDir = String(input.source_dir ?? "");
      if (scenario.stacks.some((s) => s.target_key === targetKey && s.source_dir === sourceDir)) {
        return send(response, 409, { detail: "A stack for this target and folder already exists." });
      }
      const created: MockStack = {
        target_key: targetKey,
        source_dir: sourceDir,
        state_key_ref: input.state_key_ref === undefined ? null : (input.state_key_ref as string | null),
        status: "active",
      };
      scenario.stacks.push(created);
      return send(response, 201, created);
    }

    return send(response, 404, { detail: "Not Found" });
  });

  await new Promise<void>((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () => resolve());
  });

  return {
    url: `http://127.0.0.1:${port}`,
    scenario,
    close: () => new Promise<void>((resolve) => server.close(() => resolve())),
  };
}
