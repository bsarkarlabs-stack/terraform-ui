// TEST-ONLY mock of the platform API for the GAP-2 form specs. It is a small in-process HTTP server with fixed
// answers, so the web app can be checked without the Docker stack, the database or any AWS or GitHub call.
// The web server must be started with API_BASE_URL pointing at this server (see gap2-target-stack-forms.spec.ts).
// Only the routes the Environments page and its forms call are answered. Every other route is a 404.
import { createServer, type IncomingMessage, type Server, type ServerResponse } from "node:http";

export const MOCK_PROJECT = "proj-demo";

export type MockReply = { status: number; body: unknown };

export type MockTarget = { key: string; label: string; environment: string; region_label: string; status: string };

export type MockScenario = {
  // The caller's role in the project. Only an admin sees the forms, and the API answers 403 to anyone else.
  role: "admin" | "member";
  // AWS account references for the target form. An empty list shows the empty state; "error" fails the call.
  accounts: string[] | "error";
  targets: MockTarget[];
  // The answer to the next POST. null means the create succeeds and the record is added to the list.
  postTarget: MockReply | null;
  postStack: MockReply | null;
};

export function freshScenario(): MockScenario {
  return {
    role: "admin",
    accounts: ["uat-account"],
    targets: [],
    postTarget: null,
    postStack: null,
  };
}

export type MockApi = { url: string; scenario: MockScenario; close: () => Promise<void> };

function send(response: ServerResponse, status: number, body: unknown, headers: Record<string, string> = {}): void {
  response.writeHead(status, { "content-type": "application/json", ...headers });
  response.end(JSON.stringify(body));
}

async function readJson(request: IncomingMessage): Promise<unknown> {
  const chunks: Buffer[] = [];
  for await (const chunk of request) chunks.push(chunk as Buffer);
  const text = Buffer.concat(chunks).toString("utf8");
  return text === "" ? null : JSON.parse(text);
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
      return send(response, 200, { aws_accounts, repositories: [] });
    }

    if (method === "POST" && path === `${projectBase}/targets`) {
      if (scenario.role !== "admin") return send(response, 403, { detail: "Forbidden" });
      const reply = scenario.postTarget;
      if (reply) return send(response, reply.status, reply.body);
      const input = (await readJson(request)) as { label: string; environment: string; region_label: string };
      const key = input.label.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
      const created = { key, label: input.label, environment: input.environment, region_label: input.region_label, status: "active" };
      scenario.targets.push(created);
      return send(response, 201, created);
    }

    if (method === "POST" && path === `${projectBase}/stacks`) {
      if (scenario.role !== "admin") return send(response, 403, { detail: "Forbidden" });
      const reply = scenario.postStack;
      if (reply) return send(response, reply.status, reply.body);
      const input = (await readJson(request)) as { target_key: string; source_dir: string };
      return send(response, 201, { target_key: input.target_key, source_dir: input.source_dir, status: "active" });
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
