import { afterEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { proxy } from "./proxy";

// proxy.ts imports through the "@/" alias, which vitest does not resolve here; map it to the real modules.
vi.mock("@/lib/api/client", () => import("./lib/api/client"));
vi.mock("@/lib/catalog-api", () => import("./lib/catalog-api"));

function request(path: string): NextRequest {
  return new NextRequest(`http://localhost:3000${path}`);
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("proxy malformed percent-encoding", () => {
  it.each(["/projects/%E0%A4", "/projects/%zz/settings", "/requests/%E0%A4%A?project=proj-demo"])(
    "%s gets a 400, not a 500",
    async (path) => {
      const spy = vi.spyOn(globalThis, "fetch");
      const response = await proxy(request(path));
      expect(response.status).toBe(400);
      expect(spy).not.toHaveBeenCalled();
    },
  );

  it("a catalog type with malformed encoding gets a 400", async () => {
    const response = await proxy(request("/catalog/aws_%E0%A4"));
    expect(response.status).toBe(400);
  });

  it("a project id that decodes to a path with a separator gets a 400", async () => {
    const spy = vi.spyOn(globalThis, "fetch");
    const response = await proxy(request("/projects/%2e%2e%2fadmin"));
    expect(response.status).toBe(400);
    expect(spy).not.toHaveBeenCalled();
  });
});
