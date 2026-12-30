// C01: the generic forms show why the platform refused a request. The API answer is faked at the HTTP layer, so the
// real client mapping is used.
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api/requests", async () => await import("../../../lib/api/requests"));
vi.mock("@/lib/change-payload", async () => await import("../../../lib/change-payload"));
vi.mock("@/lib/change-reference", async () => await import("../../../lib/change-reference"));
vi.mock("@/lib/network-submit", async () => await import("../../../lib/network-submit"));
vi.mock("@/lib/refusal", async () => await import("../../../lib/refusal"));
vi.mock("@/lib/project-session", () => ({ projectQuery: (slug: string) => `project=${slug}` }));
vi.mock("@/lib/catalog-api", () => ({
  fetchResourceForm: async () => ({ ok: true, data: { fields: [{ name: "ami", kind: "text", required: false }] } }),
}));

import { submitChange } from "./actions";

const input = {
  slug: "alpha",
  targetKey: "uat",
  resourceType: "aws_instance",
  operation: "create" as const,
  resourceReference: "",
  existingItemId: null,
  summary: "add a host",
  values: { ami: "ami-mock" },
  idempotencyKey: "abcdefgh-1234",
};

function answer(status: number, body: unknown) {
  return vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(body), { status }));
}

afterEach(() => vi.restoreAllMocks());

describe("submitChange refusals (C01)", () => {
  it("shows the reason of a secret-looking summary on the summary field", async () => {
    answer(400, { detail: "summary contains a secret-looking value" });
    const result = await submitChange(input);
    expect(result).toMatchObject({ ok: false, fields: { summary: "summary contains a secret-looking value" } });
    expect(result.ok === false && result.message).toContain("secret-looking");
  });

  it("shows each rule refusal, and marks its field", async () => {
    answer(400, { detail: "configuration refused: ami: Not available.; cidr: Broad ingress is denied." });
    const result = await submitChange(input);
    expect(result).toMatchObject({ fields: { ami: "Not available.", cidr: "Broad ingress is denied." } });
    expect(result.ok === false && result.message).toBe(
      "The platform did not accept these values. ami: Not available. cidr: Broad ingress is denied.",
    );
  });

  it("names a schema error whose field has no input", async () => {
    answer(400, { valid: false, errors: { target_key: "String should have at most 64 characters" } });
    const result = await submitChange(input);
    expect(result.ok === false && result.message).toContain("target_key: String should have at most 64 characters");
  });

  it("keeps an unknown refusal text off the page", async () => {
    answer(400, { detail: "Traceback: internal.host:5432" });
    const result = await submitChange(input);
    expect(result).toEqual({ ok: false, message: "The platform did not accept these values.", fields: {} });
  });

  it("says an identical request is already open", async () => {
    answer(409, { detail: "an identical request is already open for this target" });
    const result = await submitChange(input);
    expect(result.ok === false && result.message).toBe("an identical request is already open for this target");
  });

  it("shows why a modify named no inventory item", async () => {
    const detail =
      "a modify request must reference an inventory item of this target (existing_item_id); its resource_reference is taken from that item";
    answer(400, { detail });
    const result = await submitChange({
      ...input,
      operation: "modify",
      existingItemId: "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
      resourceReference: "aws_instance.web",
    });
    expect(result).toMatchObject({ ok: false, message: detail, fields: { resource_reference: detail } });
  });

  it("shows a stale inventory source on a modify", async () => {
    const detail = "the latest source read no longer saw this resource; refresh discovery";
    answer(409, { detail });
    const result = await submitChange({
      ...input,
      operation: "modify",
      existingItemId: "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
      resourceReference: "aws_instance.web",
    });
    expect(result).toMatchObject({ ok: false, message: detail, fields: { existing_item_id: detail } });
  });

  it("applies the API's summary length before calling it", async () => {
    const spy = answer(201, {});
    const result = await submitChange({ ...input, summary: "ab" });
    expect(result).toMatchObject({ ok: false, fields: { summary: expect.stringContaining("at least 3") } });
    expect(spy).not.toHaveBeenCalled();
  });
});
