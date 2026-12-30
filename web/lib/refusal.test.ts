import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { getRequest, getRequestDiff } from "./api/requests";
import { submitOutcome } from "./network-submit";
import { KNOWN_REFUSALS, refusalFor } from "./refusal";

const api = (path: string) => readFileSync(join(__dirname, "..", "..", "api", "app", path), "utf8");

describe("refusal texts (C01)", () => {
  // The texts are the API's. A reworded API text must fail here, not turn into a generic message on the page.
  it("are the texts the API writes", () => {
    const source = api("services/requests_db.py").replace(/"\s*\n\s*"/g, "");
    for (const text of Object.keys(KNOWN_REFUSALS)) expect(source, text).toContain(text);
    expect(api("services/resource_rules.py")).toContain('"configuration refused: {text}"'.slice(1, -1));
  });

  it("keeps a semicolon inside one rule message", () => {
    const refused = refusalFor({
      kind: "invalid",
      fields: null,
      detail: "configuration refused: subnet_name: 3 to 63 letters; must start with a letter.; vpc_id: Unknown.",
    });
    expect(refused?.fields).toEqual({ subnet_name: "3 to 63 letters; must start with a letter.", vpc_id: "Unknown." });
  });

  it("ignores an inherited object key", () => {
    expect(refusalFor({ kind: "invalid", fields: null, detail: "toString" })).toBeNull();
  });

  it("reaches the network forms", () => {
    const result = submitOutcome("alpha", { ok: false, kind: "invalid", fields: null, detail: "configuration refused: cidr: Too broad." });
    expect(result).toEqual({
      ok: false,
      message: "The platform did not accept these values. cidr: Too broad.",
      fields: { cidr: "Too broad." },
    });
  });

  // Malformed input policy: a request code that cannot be a path segment is answered as not found, with no API call.
  it("treats a malformed request code as not found", async () => {
    const spy = vi.spyOn(globalThis, "fetch");
    for (const code of ["../x", "a/b", "%2e%2e", ""]) {
      expect(await getRequest("alpha", code)).toEqual({ ok: false, kind: "not_found" });
      expect(await getRequestDiff("alpha", code)).toEqual({ ok: false, kind: "not_found" });
    }
    expect(spy).not.toHaveBeenCalled();
    spy.mockRestore();
  });
});
