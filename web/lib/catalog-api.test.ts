import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CATALOG_TIMEOUT_MS, fetchCatalog, fetchResourceForm } from "./catalog-api";

// The network is replaced: each test decides what the API answers, or that it never answers.
let serverLog: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  serverLog = vi.spyOn(console, "error").mockImplementation(() => {});
});
afterEach(() => {
  serverLog.mockRestore();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function stubFetch(impl: (url: string, init: RequestInit) => Promise<Response>) {
  const spy = vi.fn(impl);
  vi.stubGlobal("fetch", spy);
  return spy;
}

// A hung API: the request only ends when the caller aborts it, the way fetch behaves with an AbortSignal.
function hangingFetch(_url: string, init: RequestInit): Promise<Response> {
  return new Promise((_resolve, reject) => {
    init.signal?.addEventListener("abort", () => reject(new Error("aborted")));
  });
}

describe("catalog timeout (web security review, low item 2)", () => {
  it("has a 10 second default", () => {
    expect(CATALOG_TIMEOUT_MS).toBe(10_000);
  });

  it("aborts a hung request at 10 seconds and returns no status", async () => {
    vi.useFakeTimers();
    const spy = stubFetch(hangingFetch);
    const pending = fetchCatalog();
    const signal = spy.mock.calls[0][1].signal as AbortSignal;

    await vi.advanceTimersByTimeAsync(9_999);
    expect(signal.aborted).toBe(false);
    await vi.advanceTimersByTimeAsync(1);

    expect(signal.aborted).toBe(true);
    expect(await pending).toEqual({ ok: false, status: null });
    expect(serverLog).toHaveBeenCalledWith(expect.stringContaining(`timed out after ${CATALOG_TIMEOUT_MS} ms`));
  });

  it("does not abort a fast answer later on", async () => {
    vi.useFakeTimers();
    const spy = stubFetch(async () => Response.json({ provider_version: "5.0", items: [] }));
    const result = await fetchCatalog();
    const signal = spy.mock.calls[0][1].signal as AbortSignal;

    await vi.advanceTimersByTimeAsync(CATALOG_TIMEOUT_MS * 2);

    expect(result).toEqual({ ok: true, data: { provider_version: "5.0", items: [] } });
    expect(signal.aborted).toBe(false);
  });
});

describe("catalog answers (web security review, low item 3)", () => {
  it("encodes the resource type in the form path", async () => {
    const spy = stubFetch(async () => Response.json({ resource_type: "aws_subnet", fields: [] }));
    await fetchResourceForm("aws_subnet");
    expect(spy.mock.calls[0][0]).toMatch(/\/api\/v1\/catalog\/resources\/aws_subnet\/form$/);
  });

  it("returns the status of a 500 and never the body, which goes to the server log", async () => {
    stubFetch(async () => new Response('{"detail":"internal failure at db.internal:5432"}', { status: 500 }));
    const result = await fetchResourceForm("aws_subnet");
    expect(result).toEqual({ ok: false, status: 500 });
    expect(JSON.stringify(result)).not.toContain("db.internal");
    expect(serverLog).toHaveBeenCalledWith(expect.stringContaining("db.internal:5432"));
  });

  it("returns the status of a 404 without logging the body", async () => {
    stubFetch(async () => new Response('{"detail":"not found"}', { status: 404 }));
    expect(await fetchResourceForm("aws_nope")).toEqual({ ok: false, status: 404 });
    expect(serverLog).not.toHaveBeenCalled();
  });

  it("returns no status when the answer is not JSON", async () => {
    stubFetch(async () => new Response("<html>not json</html>", { status: 200 }));
    expect(await fetchCatalog()).toEqual({ ok: false, status: null });
  });
});
