// The Terraform address of a chosen inventory item for a modify request (C4-5, D-1). The address must be of the same
// resource type. The API checks the item itself; this rule only keeps a malformed address out of the request.
// A modify is never sent with a typed address alone: it needs the inventory item (D.7, D7-1, see change-payload.ts).

const REFERENCE_NAME = "[A-Za-z_][A-Za-z0-9_-]{0,62}";

function escapeForRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

export function referenceMatches(resourceType: string, reference: string): boolean {
  return new RegExp(`^${escapeForRegExp(resourceType)}\\.${REFERENCE_NAME}$`).test(reference);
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
