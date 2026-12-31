// The body of POST /requests for the New change form (phase 02d, D.10-3). Pure, so it is unit tested.
// A modify request must name an inventory item of the target (D.7, D7-1). The API refuses a modify without one
// (MODIFY_NEEDS_ITEM), so no body is built for it: the caller refuses it first and the API is never called.
import type { CreateRequestIn } from "./api/types";
import type { FormField } from "./catalog-api";
import type { SelectorKind } from "./selector-fields";

// A field of the change form. options is a fixed list of values. selector names the inventory selector of a field that
// selectorKindFor does not know by name.
export type ChangeField = FormField & { options?: readonly string[]; selector?: SelectorKind };

// The rule fields of a security group (SECURITY_GROUP_FIELDS in api/app/services/resource_rules.py). The API refuses a
// configuration with any other key, so the provider's own arguments (name, description) cannot carry a modify.
const SECURITY_GROUP_FIELDS: readonly ChangeField[] = [
  { name: "vpc_id", kind: "text", required: true, description: "The VPC of the group." },
  { name: "group_name", kind: "text", required: true, description: "The name of the group." },
  { name: "direction", kind: "text", required: true, description: "Inbound or outbound.", options: ["ingress", "egress"] },
  { name: "protocol", kind: "text", required: true, description: "The protocol of the rule.", options: ["tcp", "udp", "icmp", "all"] },
  { name: "from_port", kind: "number", required: false, description: "First port. For tcp and udp only." },
  { name: "to_port", kind: "number", required: false, description: "Last port. For tcp and udp only." },
  { name: "cidr", kind: "text", required: false, description: "The CIDR range. Give this or a security group, not both." },
  {
    name: "source_group_id",
    kind: "text",
    required: false,
    description: "A security group of the same VPC, in place of a CIDR range.",
    selector: "security_group",
  },
  {
    name: "affected_consumers",
    kind: "text",
    required: true,
    description: "The applications or resources this rule affects. The group may be shared.",
  },
];

// The fields the change form shows and sends. A create uses the catalog fields. A modify changes a resource that already
// has its values, so no catalog field is required: an empty one is left out, and the API checks what is sent.
export function changeFields(
  resourceType: string,
  operation: "create" | "modify",
  catalogFields: readonly FormField[],
): readonly ChangeField[] {
  if (operation === "create") return catalogFields;
  if (resourceType === "aws_security_group") return SECURITY_GROUP_FIELDS;
  return catalogFields.map((field) => ({ ...field, required: false }));
}

export type ChangeDraft = {
  targetKey: string;
  operation: "create" | "modify";
  resourceType: string;
  summary: string;
  configuration: Record<string, unknown>;
  // The inventory item chosen in the modify selector, or null.
  existingItemId: string | null;
};

// The request body, or null for a modify without a chosen inventory item.
export function createRequestBody(draft: ChangeDraft): CreateRequestIn | null {
  if (draft.operation === "modify" && !draft.existingItemId) return null;
  const body: CreateRequestIn = {
    target_key: draft.targetKey,
    operation: draft.operation,
    resource_type: draft.resourceType,
    summary: draft.summary,
    configuration: draft.configuration,
  };
  // existing_item_id is sent only for a modify. A create never carries it.
  if (draft.operation === "modify" && draft.existingItemId) body.existing_item_id = draft.existingItemId;
  return body;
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

// The API keeps one open request per stack (api/app/services/stack_conflict.py). Its 409 names the open request, so the
// form says which request holds the stack. It is not a refused item, so no inventory field is marked.
const STACK_OPEN_DETAIL = /^stack already has open request (req-[A-Za-z0-9-]{1,64})$/;
// D-041: for a different actor the API names no request, code, state, summary or origin. The detail must match exactly
// (no prefix), so a future different message is not taken for it.
const STACK_OTHER_ACTOR_DETAIL = "stack already has open request held by another actor";
export const STACK_OTHER_ACTOR_MESSAGE =
  "This stack already has an open change request from someone else in this project. Finish or reject it before you send another change to this stack.";

export function stackConflictMessage(failure: { kind: string; detail?: string }): string | null {
  if (failure.kind !== "conflict" || failure.detail === undefined) return null;
  if (failure.detail === STACK_OTHER_ACTOR_DETAIL) return STACK_OTHER_ACTOR_MESSAGE;
  const match = STACK_OPEN_DETAIL.exec(failure.detail);
  if (!match) return null;
  return `This stack already has an open change request (${match[1]}). Finish or reject it before you send another change to this stack.`;
}
