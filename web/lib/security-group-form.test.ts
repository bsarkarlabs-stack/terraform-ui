import { describe, expect, it } from "vitest";
import { securityGroupBody, type SecurityGroupDraft } from "./security-group-form";

const draft: SecurityGroupDraft = {
  vpcId: "vpc-mock-01",
  groupName: " app-web ",
  direction: "ingress",
  protocol: "tcp",
  fromPort: "443",
  toPort: "443",
  source: "cidr",
  cidr: " 10.10.0.0/16 ",
  groupId: "sg-mock-01",
  consumers: " web ",
};

describe("securityGroupBody (T-A02, T-D03)", () => {
  it("trims text and sends the CIDR source", () => {
    expect(securityGroupBody("unified-uat", draft)).toEqual({
      target_key: "unified-uat",
      vpc_id: "vpc-mock-01",
      group_name: "app-web",
      direction: "ingress",
      protocol: "tcp",
      from_port: 443,
      to_port: 443,
      cidr: "10.10.0.0/16",
      source_group_id: null,
      affected_consumers: "web",
    });
  });

  it("drops ports for icmp and sends the chosen group, not the CIDR", () => {
    expect(
      securityGroupBody("unified-uat", { ...draft, protocol: "icmp", source: "group", fromPort: "1", toPort: "2" }),
    ).toMatchObject({ from_port: null, to_port: null, cidr: null, source_group_id: "sg-mock-01" });
  });

  it("treats a blank CIDR as missing so the API can refuse it", () => {
    expect(securityGroupBody("unified-uat", { ...draft, cidr: "  " }).cidr).toBeNull();
  });
});
