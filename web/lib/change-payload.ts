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
