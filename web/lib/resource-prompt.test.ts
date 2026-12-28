import { describe, expect, it } from "vitest";
import { MAX_TEXT_LENGTH, buildPrompt, missingRequiredFields, validateValues } from "./resource-prompt";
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

describe("validateValues", () => {
  it("flags an empty required field and passes an empty optional one", () => {
    const errors = validateValues(fields, {});
    expect(errors).toEqual([{ name: "ami", message: "This field is required." }]);
  });

  it("rejects a number that is not finite", () => {
    const errors = validateValues(fields, { ami: "ami-1", count: "abc" });
    expect(errors).toEqual([{ name: "count", message: "Enter a number, for example 2." }]);
  });

  it("accepts a valid decimal number", () => {
    expect(validateValues(fields, { ami: "ami-1", count: "2.5" })).toEqual([]);
  });

  it("limits text length and refuses control characters", () => {
    const long = "x".repeat(MAX_TEXT_LENGTH + 1);
    expect(validateValues(fields, { ami: long })[0].message).toBe(`Keep it under ${MAX_TEXT_LENGTH} characters.`);
    expect(validateValues(fields, { ami: "ami\n1" })[0].message).toBe("Use a single line with no control characters.");
  });
});

describe("buildPrompt", () => {
  it("never writes NaN: an invalid number is left out and reported", () => {
    const result = buildPrompt({
      resourceType: "aws_instance",
      providerVersion: "5.100.0",
      fields,
      values: { ami: "ami-123", count: "abc" },
    });
    expect(result.text).not.toContain("NaN");
    expect(result.text).not.toContain("count =");
    expect(result.text).toContain("These values are invalid and were left out: count.");
    expect(result.errors.map((e) => e.name)).toEqual(["count"]);
  });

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
