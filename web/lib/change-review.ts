// The typed review of a generic change request (A02, EC2 form). Pure, so it is unit tested. It shows the values that
// will be sent and blocks an empty summary, an empty required field or a modify without an inventory item. The server
// still checks every value when the request is created, including secret-looking text.
import type { FormField } from "./catalog-api";
import { MODIFY_NEEDS_ITEM_MESSAGE } from "./change-reference";
import { summaryError } from "./network-submit";

export type ReviewInput = {
  targetLabel: string;
  resourceType: string;
  operation: "create" | "modify";
  summary: string;
  // The fields this operation sends (changeFields), in form order.
  fields: readonly FormField[];
  values: Record<string, string | boolean>;
  existingItemId: string | null;
  // The label of the chosen inventory item, for a modify.
  modifyLabel: string | null;
};

// key is optional. The A02 review rows set it (a field name or a fixed name); other callers fall back to the label.
export type ReviewRow = { key?: string; label: string; value: string };

// Field errors for the form, keyed like the server's (summary, one key per field name, existing_item_id).
export function reviewProblems(input: ReviewInput): Record<string, string> {
  const errors: Record<string, string> = {};
  const problem = summaryError(input.summary);
  if (problem) errors.summary = problem;
  for (const field of input.fields) {
    if (field.kind === "bool" || !field.required) continue;
    const raw = input.values[field.name];
    if (typeof raw !== "string" || raw.trim() === "") errors[field.name] = "This field is required.";
  }
  if (input.operation === "modify" && input.existingItemId === null) {
    errors.existing_item_id = MODIFY_NEEDS_ITEM_MESSAGE;
  }
  return errors;
}

export function reviewRows(input: ReviewInput): ReviewRow[] {
  const rows: ReviewRow[] = [
    { key: "target", label: "Target", value: input.targetLabel },
    { key: "resource-type", label: "Resource type", value: input.resourceType },
    { key: "operation", label: "Operation", value: input.operation === "modify" ? "Modify" : "Create" },
  ];
  if (input.operation === "modify") {
    rows.push({ key: "existing-resource", label: "Existing resource", value: input.modifyLabel ?? "Not set" });
  }
  for (const field of input.fields) {
    const raw = input.values[field.name];
    const value =
      field.kind === "bool" ? (raw === true ? "Yes" : "No") : typeof raw === "string" && raw.trim() !== "" ? raw.trim() : "Not set";
    rows.push({ key: `field:${field.name}`, label: field.name, value });
  }
  rows.push({ key: "summary", label: "Summary", value: input.summary.trim() });
  return rows;
}
