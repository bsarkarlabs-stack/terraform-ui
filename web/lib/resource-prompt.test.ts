import { describe, expect, it } from "vitest";
import { buildPrompt, missingRequiredFields } from "./resource-prompt";
import type { FormField } from "./catalog-api";

const fields: FormField[] = [
  { name: "ami", kind: "text", required: true, description: "" },
  { name: "instance_type", kind: "text", required: false, description: "" },
  { name: "count", kind: "number", required: false, description: "" },
  { name: "monitoring", kind: "bool", required: false, description: "" },
];

describe("missingRequiredFields", () => {
  it("reports an empty required text field and ignores optional ones", () => {
    expect(missingRequiredFields(fields, { ami: "  " })).toEqual(["ami"]);
  });

  it("is empty when every required field has a value", () => {
    expect(missingRequiredFields(fields, { ami: "ami-123" })).toEqual([]);
  });
});

describe("buildPrompt", () => {
  it("quotes text values, writes numbers and includes only set booleans", () => {
    const result = buildPrompt({
      resourceType: "aws_instance",
      providerVersion: "5.100.0",
      fields,
      values: { ami: "ami-123", instance_type: "t3.micro", count: "2", monitoring: true },
    });
    expect(result.text).toContain('- ami = "ami-123"');
    expect(result.text).toContain('- instance_type = "t3.micro"');
    expect(result.text).toContain("- count = 2");
    expect(result.text).toContain("- monitoring = true");
    expect(result.missingRequired).toEqual([]);
  });

  it("leaves out empty optional fields and unchecked booleans", () => {
    const result = buildPrompt({
      resourceType: "aws_instance",
      providerVersion: "5.100.0",
      fields,
      values: { ami: "ami-123", instance_type: "", monitoring: false },
    });
    expect(result.text).not.toContain("instance_type =");
    expect(result.text).not.toContain("monitoring =");
  });

  it("tells the agent to stop and ask when a required field is empty", () => {
    const result = buildPrompt({
      resourceType: "aws_instance",
      providerVersion: "5.100.0",
      fields,
      values: {},
    });
    expect(result.missingRequired).toEqual(["ami"]);
    expect(result.text).toContain("These required fields are empty: ami");
  });

  it("keeps the safety rules: no apply, no git, no cloud calls", () => {
    const { text } = buildPrompt({ resourceType: "aws_instance", providerVersion: "5.100.0", fields, values: {} });
    expect(text).toContain("Do not run terraform init, plan or apply");
    expect(text).toContain("Do not run git add, git commit or git push");
    expect(text).toContain("wait for my OK before you submit");
  });
});
