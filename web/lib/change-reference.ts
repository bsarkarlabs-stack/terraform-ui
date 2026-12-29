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

// The API's D7-1 message, shown when a modify has no inventory item (the typed reference alone is never enough).
export const MODIFY_NEEDS_ITEM_MESSAGE = "A modify request must reference an inventory item of this target.";

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// The inventory item id a modify must carry (D.7). Returns null when it is missing or not an id, so the portal
// refuses the modify before it calls the API.
export function modifyItemId(existingItemId: string | undefined): string | null {
  const id = (existingItemId ?? "").trim();
  return UUID_PATTERN.test(id) ? id : null;
}
