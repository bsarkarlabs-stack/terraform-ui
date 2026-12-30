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
    const requestsDb = api("services/requests_db.py");
    const source = `${requestsDb}\n${api("services/inventory.py")}`.replace(/"\s*\n\s*"/g, "");
    const fromFString = "resource_reference does not match the inventory item's Terraform address";
    for (const text of Object.keys(KNOWN_REFUSALS)) {
      if (text === fromFString) continue;
      expect(source, text).toContain(text);
    }
    expect(api("services/resource_rules.py")).toContain('"configuration refused: {text}"'.slice(1, -1));
    expect(requestsDb).toContain('f"{REFERENCE_KEY} must look like {resource_type}.<name>"');
    expect(requestsDb).toContain(`f"{REFERENCE_KEY} does not match the inventory item's Terraform address"`);
  });

  it("shows a modify that named no inventory item", () => {
    const detail =
      "a modify request must reference an inventory item of this target (existing_item_id); its resource_reference is taken from that item";
    expect(refusalFor({ kind: "invalid", fields: null, detail })).toEqual({
      message: detail,
      fields: { resource_reference: detail },
    });
  });

  it("shows a stale inventory source on a modify", () => {
    const detail = "the latest source read no longer saw this resource; refresh discovery";
    expect(refusalFor({ kind: "conflict", detail })).toEqual({
      message: detail,
      fields: { existing_item_id: detail },
    });
  });

  it("shows a malformed or mismatched resource_reference, and hides a hostile look-alike", () => {
    expect(
      refusalFor({ kind: "invalid", fields: null, detail: "resource_reference must look like aws_instance.<name>" }),
    ).toEqual({
      message: "resource_reference must look like aws_instance.<name>",
      fields: { resource_reference: "resource_reference must look like aws_instance.<name>" },
    });
    expect(
      refusalFor({
        kind: "invalid",
        fields: null,
        detail: "resource_reference does not match the inventory item's Terraform address",
      }),
    ).toMatchObject({ fields: { resource_reference: expect.stringContaining("does not match") } });
    expect(
      refusalFor({
        kind: "invalid",
        fields: null,
        detail: "resource_reference must look like ../../etc.<name>",
      }),
    ).toBeNull();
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
