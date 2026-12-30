import { afterEach, describe, expect, it, vi } from "vitest";
import { submitSecurityGroupAction } from "../app/catalog/security-group/actions";
import { submitSubnetAction } from "../app/catalog/subnet/actions";
import { createSecurityGroupRequest } from "./api/security-groups";
import { createSubnetRequest } from "./api/subnets";
import { checkOutcome, submitOutcome } from "./network-submit";
import { securityGroupBody, type SecurityGroupDraft } from "./security-group-form";

vi.mock("./api/subnets", () => ({
  createSubnetRequest: vi.fn(),
  validateSubnetRequest: vi.fn(),
}));
vi.mock("./api/security-groups", () => ({ createSecurityGroupRequest: vi.fn(), validateSecurityGroup: vi.fn() }));

afterEach(() => vi.clearAllMocks());

const subnet = {
  target_key: "uat",
  vpc_id: "vpc-1",
  subnet_name: "app-a",
  cidr: "10.0.1.0/24",
  az: "az-a",
  route_table_id: "rtb-1",
};
const draft: SecurityGroupDraft = {
  vpcId: "vpc-1",
  groupName: " app-web ",
  direction: "ingress",
  protocol: "tcp",
  fromPort: "443",
  toPort: "443",
  source: "cidr",
  cidr: "10.0.0.0/16",
  groupId: "sg-stale",
  consumers: "web",
};
const created = { ok: true as const, data: { code: "req-1" } as never };

describe("subnet submit", () => {
  it("sends the values, the trimmed summary and the idempotency key", async () => {
    vi.mocked(createSubnetRequest).mockResolvedValue(created);
    const result = await submitSubnetAction("demo", subnet, "  Add subnet ", "key-12345678");
    expect(createSubnetRequest).toHaveBeenCalledWith("demo", { ...subnet, summary: "Add subnet" }, "key-12345678");
    expect(result).toMatchObject({ ok: true });
    expect(result.ok && result.href).toContain("/requests/req-1?");
  });

  it("calls nothing for a missing summary or a bad key", async () => {
    expect(await submitSubnetAction("demo", subnet, " ", "key-12345678")).toMatchObject({ ok: false });
    expect(await submitSubnetAction("demo", subnet, "Add subnet", "x")).toMatchObject({ ok: false });
    expect(createSubnetRequest).not.toHaveBeenCalled();
  });
});

describe("answers", () => {
  it("keeps the API's field errors", () => {
    const failure = { ok: false as const, kind: "invalid" as const, fields: { cidr: "Overlaps" } };
    expect(checkOutcome(failure)).toEqual({ status: "invalid", errors: { cidr: "Overlaps" } });
    expect(submitOutcome("demo", failure)).toMatchObject({ ok: false, fields: { cidr: "Overlaps" } });
  });
});

describe("security group", () => {
  it("sends only the chosen source, and ports only for tcp and udp", () => {
    expect(securityGroupBody("uat", draft)).toMatchObject({ group_name: "app-web", from_port: 443, source_group_id: null });
    expect(securityGroupBody("uat", { ...draft, protocol: "icmp", source: "group" })).toMatchObject({
      from_port: null,
      to_port: null,
      cidr: null,
      source_group_id: "sg-stale",
    });
  });

  it("submits through the security-group route", async () => {
    vi.mocked(createSecurityGroupRequest).mockResolvedValue(created);
    await submitSecurityGroupAction("demo", securityGroupBody("uat", draft), "Add group", "key-12345678");
    expect(createSecurityGroupRequest).toHaveBeenCalledOnce();
  });
});
