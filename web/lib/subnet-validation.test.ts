import { describe, expect, it } from "vitest";
import { MockSubnetInput, vpcs } from "./mock-data";
import { validateSubnet } from "./subnet-validation";

const vpc = vpcs[0];

const valid: MockSubnetInput = {
  vpcId: vpc.id,
  subnetName: "pt-test-private-a",
  cidr: "10.10.3.0/24",
  az: "mock-az-a",
  routeTableId: "rtb-mock-private",
};

describe("validateSubnet", () => {
  it("accepts a valid request", () => {
    expect(validateSubnet(valid, vpc)).toEqual({});
  });

  // T1-02: CIDR outside the VPC range is rejected
  it("T1-02 rejects a CIDR outside the VPC range", () => {
    const errors = validateSubnet({ ...valid, cidr: "10.11.0.0/24" }, vpc);
    expect(errors.cidr).toContain("inside the VPC range");
  });

  // T1-03: CIDR overlapping an existing subnet is rejected
  it("T1-03 rejects a CIDR that overlaps an existing subnet", () => {
    const errors = validateSubnet({ ...valid, cidr: "10.10.2.128/25" }, vpc);
    expect(errors.cidr).toContain("mock-private-b");
  });

  // T1-04: AZ outside the VPC region is rejected
  it("T1-04 rejects an AZ that is not in the VPC", () => {
    const errors = validateSubnet({ ...valid, az: "mock-az-z" }, vpc);
    expect(errors.az).toBeDefined();
  });

  it("rejects a route table that belongs to another VPC", () => {
    const errors = validateSubnet({ ...valid, routeTableId: "rtb-other-vpc" }, vpc);
    expect(errors.routeTableId).toBeDefined();
  });

  it("rejects a prefix longer than /28", () => {
    const errors = validateSubnet({ ...valid, cidr: "10.10.3.0/29" }, vpc);
    expect(errors.cidr).toContain("/16 and /28");
  });

  it("rejects a subnet name with spaces", () => {
    const errors = validateSubnet({ ...valid, subnetName: "bad name" }, vpc);
    expect(errors.subnetName).toBeDefined();
  });

  it("reports a missing VPC without checking other fields", () => {
    const errors = validateSubnet(valid, undefined);
    expect(Object.keys(errors)).toEqual(["vpcId"]);
  });
});
