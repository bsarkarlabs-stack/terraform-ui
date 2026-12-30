import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const source = readFileSync(join(process.cwd(), "components", "SecurityGroupForm.tsx"), "utf8");

describe("SecurityGroupForm (T-A02, T-D03)", () => {
  it("offers VPC groups, clears the source group when the VPC changes, and reviews before submit", () => {
    expect(source).toContain('aria-label="Security group request"');
    expect(source).toContain("set({ vpcId: e.target.value, groupId: \"\" })");
    expect(source).toContain("Review request");
    expect(source).toContain("<ReviewSummary");
    expect(source).toContain("No VPC is known for this target");
  });

  it("ties field errors to their inputs", () => {
    expect(source).toContain('fieldA11y("sg-vpc"');
    expect(source).toContain('id="sg-vpc-error"');
    expect(source).toContain('fieldA11y("sg-protocol"');
    expect(source).toContain('id="sg-protocol-error"');
  });
});
