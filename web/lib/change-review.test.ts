import { describe, expect, it } from "vitest";
import { MODIFY_NEEDS_ITEM_MESSAGE } from "./change-reference";
import type { FormField } from "./catalog-api";
import { reviewProblems, reviewRows, type ReviewInput } from "./change-review";

const fields: FormField[] = [
  { name: "ami", kind: "text", required: true, description: "" },
  { name: "instance_type", kind: "text", required: true, description: "" },
  { name: "monitoring", kind: "bool", required: false, description: "" },
  { name: "count", kind: "number", required: false, description: "" },
];

const valid: ReviewInput = {
  targetLabel: "Unified UAT (uat)",
  resourceType: "aws_instance",
  operation: "create",
  summary: "Web tier instance",
  fields,
  values: { ami: "ami-0123", instance_type: "t3.micro", monitoring: false, count: "" },
  existingItemId: null,
  modifyLabel: null,
};

describe("generic change review (A02, EC2 review screen)", () => {
  it("accepts a complete create and shows every reviewed value", () => {
    expect(reviewProblems(valid)).toEqual({});
    expect(reviewRows(valid)).toEqual([
      { key: "target", label: "Target", value: "Unified UAT (uat)" },
      { key: "resource-type", label: "Resource type", value: "aws_instance" },
      { key: "operation", label: "Operation", value: "Create" },
      { key: "field:ami", label: "ami", value: "ami-0123" },
      { key: "field:instance_type", label: "instance_type", value: "t3.micro" },
      { key: "field:monitoring", label: "monitoring", value: "No" },
      { key: "field:count", label: "count", value: "Not set" },
      { key: "summary", label: "Summary", value: "Web tier instance" },
    ]);
  });

  it("refuses a short summary and an empty required field, and names the field", () => {
    const errors = reviewProblems({ ...valid, summary: " ab ", values: { ...valid.values, ami: "   " } });
    expect(errors.summary).toBe("Enter a short summary (at least 3 characters).");
    expect(errors.ami).toBe("This field is required.");
    expect(errors.instance_type).toBeUndefined();
  });

  it("does not require optional fields or booleans", () => {
    expect(reviewProblems({ ...valid, values: { ami: "ami-1", instance_type: "t3.micro" } })).toEqual({});
  });

  it("requires an inventory item for a modify and shows it by label", () => {
    const modify: ReviewInput = { ...valid, operation: "modify", fields: fields.map((f) => ({ ...f, required: false })) };
    expect(reviewProblems(modify)).toEqual({ existing_item_id: MODIFY_NEEDS_ITEM_MESSAGE });
    const chosen = { ...modify, existingItemId: "item-1", modifyLabel: "web (i-mock)" };
    expect(reviewProblems(chosen)).toEqual({});
    expect(reviewRows(chosen)[2]).toEqual({ key: "operation", label: "Operation", value: "Modify" });
    expect(reviewRows(chosen)[3]).toEqual({ key: "existing-resource", label: "Existing resource", value: "web (i-mock)" });
  });
});
