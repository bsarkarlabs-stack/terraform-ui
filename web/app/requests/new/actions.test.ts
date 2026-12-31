// C01: the generic forms show why the platform refused a request. The API answer is faked at the HTTP layer, so the
// real client mapping is used.
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api/requests", async () => await import("../../../lib/api/requests"));
vi.mock("@/lib/change-payload", async () => await import("../../../lib/change-payload"));
vi.mock("@/lib/change-reference", async () => await import("../../../lib/change-reference"));
vi.mock("@/lib/network-submit", async () => await import("../../../lib/network-submit"));
vi.mock("@/lib/refusal", async () => await import("../../../lib/refusal"));
vi.mock("@/lib/project-session", () => ({ projectQuery: (slug: string) => `project=${slug}` }));
// The form fields the catalog policy gives each type (api/app/registry/catalog_policy.py).
const text = (name: string, required = false) => ({ name, kind: "text", required });
const FIELDS: Record<string, unknown[]> = {
  aws_instance: [text("ami")],
  aws_subnet: [text("availability_zone"), text("cidr_block"), text("vpc_id", true)],
  aws_security_group: [text("description"), text("name"), text("vpc_id")],
};
vi.mock("@/lib/catalog-api", () => ({
  fetchResourceForm: async (type: string) => ({ ok: true, data: { fields: FIELDS[type] } }),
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

describe("submitChange modify (C02)", () => {
  const ITEM = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee";
  const modify = { ...input, operation: "modify" as const, existingItemId: ITEM };

  async function sent(change: Parameters<typeof submitChange>[0]) {
    const spy = answer(201, { code: "req-0001" });
    const result = await submitChange(change);
    expect(result).toEqual({ ok: true, href: "/requests/req-0001?project=alpha" });
    expect(spy).toHaveBeenCalledTimes(1);
    return JSON.parse(String(spy.mock.calls[0][1]?.body));
  }

  it("sends a security group port change with the API's rule fields only", async () => {
    const body = await sent({
      ...modify,
      resourceType: "aws_security_group",
      resourceReference: "aws_security_group.web",
      values: {
        name: "not a rule field",
        vpc_id: "vpc-mock-01",
        group_name: "app-web",
        direction: "ingress",
        protocol: "tcp",
        from_port: "443",
        to_port: "443",
        cidr: "10.10.0.0/16",
        source_group_id: "",
        affected_consumers: "web service",
      },
    });
    expect(body).toMatchObject({ operation: "modify", existing_item_id: ITEM });
    expect(body.configuration).toEqual({
      resource_reference: "aws_security_group.web",
      vpc_id: "vpc-mock-01",
      group_name: "app-web",
      direction: "ingress",
      protocol: "tcp",
      from_port: 443,
      to_port: 443,
      cidr: "10.10.0.0/16",
      affected_consumers: "web service",
    });
  });

  it("sends a subnet modify that changes only the CIDR", async () => {
    const body = await sent({
      ...modify,
      resourceType: "aws_subnet",
      resourceReference: "aws_subnet.app",
      values: { cidr_block: "10.10.50.0/24", vpc_id: "" },
    });
    expect(body.configuration).toEqual({ resource_reference: "aws_subnet.app", cidr_block: "10.10.50.0/24" });
  });

  it("still requires the VPC on a subnet create", async () => {
    const spy = answer(201, {});
    const result = await submitChange({ ...input, resourceType: "aws_subnet", values: { cidr_block: "10.10.50.0/24" } });
    expect(result).toMatchObject({ ok: false, fields: { vpc_id: "This field is required." } });
    expect(spy).not.toHaveBeenCalled();
  });

  it("refuses a security group modify that left a required field empty, and does not call the API", async () => {
    const spy = answer(201, {});
    const result = await submitChange({
      ...modify,
      resourceType: "aws_security_group",
      resourceReference: "aws_security_group.web",
      values: {
        vpc_id: "vpc-mock-01",
        group_name: "",
        direction: "ingress",
        protocol: "tcp",
        from_port: "443",
        to_port: "443",
        cidr: "10.10.0.0/16",
        affected_consumers: "web service",
      },
    });
    expect(result).toMatchObject({ ok: false, fields: { group_name: "This field is required." } });
    expect(spy).not.toHaveBeenCalled();
  });

  it("shows a VPC that is not on the target on the vpc field", async () => {
    answer(400, { detail: "configuration refused: vpc_id: VPC not found for this target." });
    const result = await submitChange({
      ...modify,
      resourceType: "aws_security_group",
      resourceReference: "aws_security_group.web",
      values: {
        vpc_id: "vpc-missing",
        group_name: "app-web",
        direction: "ingress",
        protocol: "tcp",
        from_port: "443",
        to_port: "443",
        cidr: "10.10.0.0/16",
        affected_consumers: "web service",
      },
    });
    expect(result).toMatchObject({
      ok: false,
      fields: { vpc_id: "VPC not found for this target." },
    });
  });
});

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

  it("says which open request holds the stack, and marks no inventory field", async () => {
    answer(409, { detail: "stack already has open request req-fbc181ae" });
    const result = await submitChange({
      ...input,
      operation: "modify",
      existingItemId: "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
      resourceReference: "aws_instance.web",
    });
    expect(result.ok).toBe(false);
    expect(result.ok === false && result.message).toContain("req-fbc181ae");
    expect(result.ok === false && result.fields).toEqual({});
  });

  // D-041: a different actor's open request gets the generic detail. The form shows no request code.
  it("says a stack is held by someone else, with no request code, and marks no inventory field (D-041)", async () => {
    answer(409, { detail: "stack already has open request held by another actor" });
    const result = await submitChange({
      ...input,
      operation: "modify",
      existingItemId: "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
      resourceReference: "aws_instance.web",
    });
    expect(result).toEqual({
      ok: false,
      message:
        "This stack already has an open change request from someone else in this project. Finish or reject it before you send another change to this stack.",
      fields: {},
    });
    expect(result.ok === false && result.message).not.toMatch(/req-|already open for this target/);
  });

  it("keeps the generic already-open text for an unrelated 409 detail", async () => {
    answer(409, { detail: "some unrelated conflict" });
    const result = await submitChange(input);
    expect(result.ok === false && result.message).toBe(
      "This change is already open for this target, or this attempt was sent with different values. Change the values, or start again.",
    );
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
