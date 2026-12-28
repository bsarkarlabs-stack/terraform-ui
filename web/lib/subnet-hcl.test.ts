import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { buildSubnetTfvars, SUBNET_MAIN_TF } from "./subnet-hcl";

// Tests run with cwd = web/, so the shared fixture is one folder up.
const fixturePath = path.resolve(process.cwd(), "..", "tests", "fixtures", "hcl", "valid-subnet", "main.tf");

describe("subnet HCL", () => {
  it("fixture drift: SUBNET_MAIN_TF matches the reference fixture exactly", () => {
    const fixture = readFileSync(fixturePath, "utf8").replace(/\r\n/g, "\n");
    expect(SUBNET_MAIN_TF).toBe(fixture);
  });

  it("builds tfvars with aligned keys (terraform fmt style)", () => {
    const text = buildSubnetTfvars(
      {
        vpcId: "vpc-mock-01",
        subnetName: "pt-test-private-a",
        cidr: "10.10.3.0/24",
        az: "mock-az-a",
        routeTableId: "rtb-mock-private",
      },
      "mock-region",
    );
    const lines = text.trimEnd().split("\n");
    expect(lines).toHaveLength(6);
    // Every "=" lines up in the same column, which is what terraform fmt expects.
    const columns = new Set(lines.map((line) => line.indexOf("=")));
    expect(columns.size).toBe(1);
    expect(text).toContain('availability_zone = "mock-az-a"');
  });

  it("escapes quotes and backslashes in values", () => {
    const text = buildSubnetTfvars(
      {
        vpcId: "vpc-mock-01",
        subnetName: 'a"b\\c',
        cidr: "10.10.3.0/24",
        az: "mock-az-a",
        routeTableId: "rtb-mock-private",
      },
      "mock-region",
    );
    expect(text).toContain('subnet_name       = "a\\"b\\\\c"');
  });
});
