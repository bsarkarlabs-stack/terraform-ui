// The body of POST /requests for the New change form (phase 02d, D.10-3). Pure, so it is unit tested.
// existing_item_id is sent only for a modify request that starts from a chosen inventory item. Without a choice the
// Stage C typed reference (configuration.resource_reference, unverified) is used instead, as before.
import type { CreateRequestIn } from "./api/types";

export type ChangeDraft = {
  targetKey: string;
  operation: "create" | "modify";
  resourceType: string;
  summary: string;
  configuration: Record<string, unknown>;
  // The inventory item chosen in the modify selector, or null.
  existingItemId: string | null;
};

export function createRequestBody(draft: ChangeDraft): CreateRequestIn {
  const body: CreateRequestIn = {
    target_key: draft.targetKey,
    operation: draft.operation,
    resource_type: draft.resourceType,
    summary: draft.summary,
    configuration: draft.configuration,
  };
  if (draft.operation === "modify" && draft.existingItemId) body.existing_item_id = draft.existingItemId;
  return body;
}

// The reference is typed by hand only when no inventory item is chosen. A chosen item makes it unused.
export function usesTypedReference(draft: Pick<ChangeDraft, "operation" | "existingItemId">): boolean {
  return draft.operation === "modify" && !draft.existingItemId;
}

// Fixed copy for a refused inventory item (D.7). The API answers 404 for another project's or an unknown item (one
// shared answer, so no item can be probed), and 400 or 409 for an item that is unverified, of another type or not fit
// for the change. Its 409 can also mean the same change is already open.
export const ITEM_NOT_AVAILABLE =
  "This resource is not available to you for this change. Choose another resource from the list.";
export const ITEM_REFUSED =
  "This resource cannot be used for this change. Choose a verified resource of this type that fits the change: a deployed resource takes a direct change, and a managed resource with a verified Terraform source takes a configuration-only change, whatever its deployment status. If the same change is already open, change the values instead.";

// The API's fixed texts for a refused inventory item (MODIFY_REFERENCE_MESSAGES in api/app/services/inventory.py).
// They are shown verbatim (DEF-R1). Any other string detail is not shown: it gets the fixed copy above.
// 404 (not_found): one text for another project's, another target's or an unknown item, so no item can be probed.
export const ITEM_NOT_FOUND_TEXT = "the inventory item was not found for this request's target";
// 409 (no_observed_run): a deployed item with no observed discovery run.
export const ITEM_NO_OBSERVED_RUN_TEXT =
  "the inventory item has no observed discovery run; run discovery again before referencing it";
// The API's fixed 400 texts for a refused inventory item.
export const MODIFY_REFUSAL_TEXTS: ReadonlySet<string> = new Set([
  "the inventory item is not of the request's resource type",
  "only a modify request can reference an existing resource",
  "the inventory item is not managed by Terraform; bring it under Terraform with the Import workflow",
  "the inventory item is not verified; reference a verified item",
  "this request already references an inventory item",
]);

// The message for a failed create call that named an inventory item, or null when the failure is not about the item.
export function itemRefusalMessage(failure: {
  kind: string;
  fields?: Record<string, string> | null;
  detail?: string;
}): string | null {
  // A 404 shows the API text only when it is that text. Any other 404 gets the fixed copy.
  if (failure.kind === "not_found") {
    return failure.detail === ITEM_NOT_FOUND_TEXT ? ITEM_NOT_FOUND_TEXT : ITEM_NOT_AVAILABLE;
  }
  // A 409 shows the API text only for no_observed_run. Any other 409 (a refused item, or the same change already
  // open) gets the fixed copy.
  if (failure.kind === "conflict") {
    return failure.detail === ITEM_NO_OBSERVED_RUN_TEXT ? ITEM_NO_OBSERVED_RUN_TEXT : ITEM_REFUSED;
  }
  if (failure.kind === "invalid" && failure.detail !== undefined) {
    return MODIFY_REFUSAL_TEXTS.has(failure.detail) ? failure.detail : ITEM_REFUSED;
  }
  if (failure.kind === "invalid" && !failure.fields) return ITEM_REFUSED;
  return null;
}
