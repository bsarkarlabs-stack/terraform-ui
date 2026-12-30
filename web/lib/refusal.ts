// Why the platform refused a create request (C01). Only the fixed texts the API writes are shown; any other detail
// stays off the page. A test compares these texts with the API source.
import type { ApiFailure } from "./api/client";

// Text of the API, and the form field it belongs to (null: no single field).
export const KNOWN_REFUSALS: Readonly<Record<string, string | null>> = {
  "an AWS account ID is not allowed in a request; use a reference name instead": null,
  "summary contains a secret-looking value": "summary",
  "configuration is too large": null,
  "configuration contains a secret-looking name or value; reference a secret by name instead": null,
  "resource type is not available in the catalog": null,
  "resource_reference is only used for modify requests": "resource_reference",
  "only a modify request can reference an inventory item": null,
  "unknown target": null,
  "idempotency key was already used with different input": null,
  "an identical request is already open for this target": null,
};

// Rule refusals of subnets and security groups: "configuration refused: <field>: <message>; <field>: <message>".
const RULES_PREFIX = "configuration refused: ";
const NEXT_RULE = /; (?=[a-z_]+: )/;

export const REFUSED = "The platform did not accept these values.";

export type Refused = { message: string; fields: Record<string, string> };

function listed(fields: Record<string, string>): string {
  return `${REFUSED} ${Object.entries(fields)
    .map(([field, reason]) => `${field}: ${reason}`)
    .join(" ")}`;
}

// The message and field errors of a refusal, or null when the API gave no reason that may be shown.
export function refusalFor(failure: ApiFailure): Refused | null {
  if (failure.kind !== "invalid" && failure.kind !== "conflict") return null;
  if (failure.kind === "invalid" && failure.fields) return { message: listed(failure.fields), fields: failure.fields };
  const detail = failure.detail;
  if (detail === undefined) return null;
  if (detail.startsWith(RULES_PREFIX)) {
    const fields: Record<string, string> = {};
    for (const part of detail.slice(RULES_PREFIX.length).split(NEXT_RULE)) {
      const at = part.indexOf(": ");
      if (at > 0) fields[part.slice(0, at)] = part.slice(at + 2);
    }
    return Object.keys(fields).length > 0 ? { message: listed(fields), fields } : null;
  }
  if (!Object.hasOwn(KNOWN_REFUSALS, detail)) return null;
  const field = KNOWN_REFUSALS[detail];
  return { message: detail, fields: field ? { [field]: detail } : {} };
}
