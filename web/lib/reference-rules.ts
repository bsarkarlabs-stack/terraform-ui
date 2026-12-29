// Reference-name rules for the AWS forms (GAP-3, UI part). Pure: no network, no React.
// They mirror the API so the browser refuses the same values the API refuses:
// - role reference: validate_role_ref in api/app/integrations/aws_discovery.py (short name only, no ARN, no 12-digit
//   AWS account ID);
// - other reference fields: no ARN and no 12-digit AWS account ID (api/app/discovery/config.py, D1-1).
// The refusal texts are the API's own texts for the same refusals, so the messages match what the API returns.
// A value that is refused here is never sent, and the API still checks every value it receives.

export const REFERENCE_REFUSAL = "Use a reference name, not an ID or ARN.";
export const ROLE_REF_FORMAT_REFUSAL =
  "Use a short reference name: lowercase letters, digits and hyphens, 63 characters at most.";

// A role reference is one name: a lowercase letter or digit, then up to 62 lowercase letters, digits or hyphens.
const ROLE_REF_PATTERN = /^[a-z0-9][a-z0-9-]{0,62}$/;
const ACCOUNT_ID_ANYWHERE = /\d{12}/;

// Refused in every reference field: an ARN (any "arn:" text) or a 12-digit AWS account ID anywhere in the value.
export function referenceRefusal(value: string): string | null {
  const trimmed = value.trim();
  if (/arn:/i.test(trimmed) || ACCOUNT_ID_ANYWHERE.test(trimmed)) return REFERENCE_REFUSAL;
  return null;
}

// An empty role reference means none is set, so it is allowed. A set value must be a short name.
export function roleRefRefusal(value: string): string | null {
  const trimmed = value.trim();
  if (trimmed === "") return null;
  const reference = referenceRefusal(trimmed);
  if (reference) return reference;
  return ROLE_REF_PATTERN.test(trimmed) ? null : ROLE_REF_FORMAT_REFUSAL;
}
