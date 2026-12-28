// The typed reference to an existing resource for a modify request (C4-5). The API applies the same rule and
// stores the reference with reference_verified=false. Until Stage D inventory exists, nothing checks that the
// resource is real, so the portal shows the reference as unverified.

const REFERENCE_NAME = "[A-Za-z_][A-Za-z0-9_-]{0,62}";

function escapeForRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

export function referenceMatches(resourceType: string, reference: string): boolean {
  return new RegExp(`^${escapeForRegExp(resourceType)}\\.${REFERENCE_NAME}$`).test(reference);
}

export function referenceExample(resourceType: string): string {
  return `${resourceType}.web`;
}
