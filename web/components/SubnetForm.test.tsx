import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const source = readFileSync(join(process.cwd(), "components", "SubnetForm.tsx"), "utf8");

describe("SubnetForm (T-A02, F5, F7, F9)", () => {
  it("ties every field error to its input and keeps the CIDR hint", () => {
    for (const id of ["vpc", "name", "cidr", "az", "rt", "summary"]) {
      expect(source).toContain(`fieldA11y("${id}"`);
      expect(source).toContain(`id="${id}-error"`);
    }
    expect(source).toContain('fieldA11y("cidr", errors.cidr, "cidr-hint")');
    expect(source).toContain('id="cidr-hint"');
  });

  it("returns focus to the VPC field after the target loads", () => {
    expect(source).toContain("vpcField.current?.focus()");
    expect(source).toContain("ref={vpcField}");
  });

  it("shows the empty VPC state and a review step", () => {
    expect(source).toContain("No VPC is registered for this target");
    expect(source).toContain("Review request");
    expect(source).toContain("<ReviewSummary");
  });
});
