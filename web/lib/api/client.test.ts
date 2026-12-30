import { afterEach, describe, expect, it, vi } from "vitest";
import { apiCall, apiGet, apiPost, failureFor, fieldErrors, refusalFrom, segment } from "./client";
import { createRequest } from "./requests";
import { getProject } from "./projects";

function respond(status: number, body: unknown = null): Response {
  if (status === 204) return new Response(null, { status });
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("status mapping (C1-1, C8-3)", () => {
  it.each([
    [404, { kind: "not_found" }],
    [403, { kind: "forbidden" }],
    [401, { kind: "unauthorized" }],
    [409, { kind: "conflict" }],
    [500, { kind: "unavailable" }],
    [503, { kind: "unavailable" }],
  ])("%i becomes %j", (status, expected) => {
    expect(failureFor(status, null)).toEqual(expected);
  });

  it("400 and 422 carry field names only, never the API text", () => {
    const body = {
      detail: [{ loc: ["body", "cidr"], msg: "internal validator text", type: "value_error" }],
    };
    const result = failureFor(422, body);
    expect(result).toEqual({ kind: "invalid", fields: { cidr: "Check this value." } });
    expect(JSON.stringify(result)).not.toContain("internal validator text");
  });

  it("a plain string detail gives no field list", () => {
    expect(fieldErrors({ detail: "Request not found" })).toBeNull();
  });
});

describe("field errors (C2-3, C8-3)", () => {
  it("maps a FastAPI validation list to its field names", () => {
    const body = { detail: [{ loc: ["body", "summary"], msg: "x" }] };
    expect(fieldErrors(body)).toEqual({ summary: "Check this value." });
  });

  it("maps a single business-rule refusal to its field name only", () => {
    const body = { detail: { field: "repo_ref", reason: "Use owner/name." } };
    expect(fieldErrors(body)).toEqual({ repo_ref: "Check this value." });
    expect(JSON.stringify(fieldErrors(body))).not.toContain("owner/name");
  });

  it("returns null for a plain string detail", () => {
    expect(fieldErrors({ detail: "not found" })).toBeNull();
  });
});

describe("business-rule refusal text (GAP-3, UI part)", () => {
  it("keeps the single-field reason the API wrote, for the form to show", () => {
    const body = { detail: { field: "read_role_ref", reason: "Use a reference name, not an ID or ARN." } };
    expect(failureFor(400, body)).toEqual({
      kind: "invalid",
      fields: { read_role_ref: "Check this value." },
      refusal: { field: "read_role_ref", reason: "Use a reference name, not an ID or ARN." },
    });
  });

  it("does not add a refusal for a validation list or a plain string", () => {
    expect(failureFor(422, { detail: [{ loc: ["body", "label"], msg: "x" }] })).not.toHaveProperty("refusal");
    // A plain string detail is kept only for the caller's own fixed-copy match (DEF-R1), never shown as a refusal.
    expect(failureFor(400, { detail: "plain text" })).toEqual({ kind: "invalid", fields: null, detail: "plain text" });
    expect(failureFor(400, { detail: "plain text" })).not.toHaveProperty("refusal");
  });

  it("ignores a reason that is not a string or is empty", () => {
    expect(failureFor(400, { detail: { field: "label", reason: 7 } })).not.toHaveProperty("refusal");
    expect(refusalFrom({ detail: { field: "label", reason: "" } })).toBeNull();
  });

  it("caps a long reason at 200 characters", () => {
    const refusal = refusalFrom({ detail: { field: "label", reason: "x".repeat(500) } });
    expect(refusal?.reason).toHaveLength(200);
  });
});

describe("apiCall", () => {
  it("returns the data on 200 and never caches", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(respond(200, [{ slug: "p1" }]));
    const result = await apiGet<{ slug: string }[]>("/api/v1/projects");
    expect(result).toEqual({ ok: true, data: [{ slug: "p1" }] });
    expect(spy.mock.calls[0][1]?.cache).toBe("no-store");
  });

  it("a network error is unavailable, with no message", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("ECONNREFUSED 10.0.0.5:8000 secret path"));
    const result = await apiGet("/api/v1/projects");
    expect(result).toEqual({ ok: false, kind: "unavailable" });
    expect(JSON.stringify(result)).not.toContain("ECONNREFUSED");
  });

  it("a non-JSON 200 body is unavailable, not a crash", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("<html>", { status: 200 }));
    expect(await apiGet("/api/v1/projects")).toEqual({ ok: false, kind: "unavailable" });
  });

  it("204 returns ok with no data", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(respond(204));
    expect(await apiCall("POST", "/api/v1/x")).toEqual({ ok: true, data: undefined });
  });
});

describe("path segments (traversal)", () => {
  it("refuses a traversal slug before any request is sent", () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(respond(200, {}));
    expect(() => segment("../admin")).toThrow();
    expect(() => getProject("../admin")).toThrow();
    expect(spy).not.toHaveBeenCalled();
  });

  it("refuses '..' on its own", () => {
    expect(() => segment("..")).toThrow();
  });

  it("refuses a value with a path separator", () => {
    expect(() => segment("a/b")).toThrow();
    expect(() => segment("a\\b")).toThrow();
  });

  it("refuses an encoded dot pair and the lone dot", () => {
    expect(() => segment("%2e%2e")).toThrow();
    expect(() => segment("%2E%2e")).toThrow();
    expect(() => segment(".")).toThrow();
    expect(() => segment("")).toThrow();
  });

  it("leaves a normal slug unchanged", () => {
    expect(segment("proj-demo")).toBe("proj-demo");
    expect(segment("octo-cat-2")).toBe("octo-cat-2");
  });

  it("encodes spaces and other characters that are not traversal", () => {
    expect(segment("a b")).toBe("a%20b");
  });
});

describe("resource functions", () => {
  it("encodes the project slug so it cannot change the route", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(respond(200, {}));
    // A value that could leave its prefix is refused before any call, even encoded.
    for (const value of ["../admin", "a/b", "a\\b", "%2e%2e", ".", ""]) {
      expect(() => getProject(value), value).toThrow("Unsafe path segment");
    }
    expect(spy).not.toHaveBeenCalled();
    await getProject("a b?c#d");
    expect(String(spy.mock.calls[0][0])).toContain("/api/v1/projects/a%20b%3Fc%23d");
    expect(segment("a b")).toBe("a%20b");
  });

  it("sends a normal slug to the project route", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(respond(200, { slug: "proj-demo" }));
    await getProject("proj-demo");
    expect(String(spy.mock.calls[0][0])).toContain("/api/v1/projects/proj-demo");
  });

  it("sends the Idempotency-Key and a JSON body on create", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(respond(201, { code: "req-0500" }));
    const body = { target_key: "unified-uat", operation: "create" as const, resource_type: "aws_subnet", summary: "s" };
    await createRequest("proj-demo", body, "key-123");
    const init = spy.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("POST");
    expect((init.headers as Record<string, string>)["Idempotency-Key"]).toBe("key-123");
    expect(JSON.parse(init.body as string)).toEqual(body);
  });

  it("apiPost maps a 409 duplicate to conflict", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(respond(409, { detail: "duplicate" }));
    expect(await apiPost("/api/v1/x", {})).toEqual({ ok: false, kind: "conflict", detail: "duplicate" });
  });
});
