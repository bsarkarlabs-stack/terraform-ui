"use server";

// Submits a create request to the platform API (C4-1, C4-2). Server-only: the browser sends the form values here,
// and this action checks them against the catalog form before the API is called.
import { createRequest } from "@/lib/api/requests";
import {
  ITEM_NOT_AVAILABLE,
  changeFields,
  createRequestBody,
  itemRefusalMessage,
  stackConflictMessage,
} from "@/lib/change-payload";
import { MODIFY_NEEDS_ITEM_MESSAGE, referenceMatches } from "@/lib/change-reference";
import { fetchResourceForm } from "@/lib/catalog-api";
import { summaryError } from "@/lib/network-submit";
import { projectQuery } from "@/lib/project-session";
import { REFUSED, refusalFor } from "@/lib/refusal";

export type ChangeInput = {
  slug: string;
  targetKey: string;
  resourceType: string;
  operation: "create" | "modify";
  // Only for modify: the typed reference to the existing resource (unverified until Stage D).
  resourceReference: string;
  // Only for modify: the inventory item chosen in the selector (D.10-3), or null.
  existingItemId: string | null;
  summary: string;
  values: Record<string, string | boolean>;
  idempotencyKey: string;
};

export type ChangeResult =
  | { ok: true; href: string }
  | { ok: false; message: string; fields: Record<string, string> };

const KEY_PATTERN = /^[A-Za-z0-9-]{8,64}$/;
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function submitChange(input: ChangeInput): Promise<ChangeResult> {
  const fail = (message: string, fields: Record<string, string> = {}): ChangeResult => ({
    ok: false,
    message,
    fields,
  });

  if (!KEY_PATTERN.test(input.idempotencyKey)) {
    return fail("The form could not be sent. Reload the page and try again.");
  }

  const summary = input.summary.trim();
  const fields: Record<string, string> = {};
  const summaryProblem = summaryError(summary);
  if (summaryProblem) fields.summary = summaryProblem;

  // Only the fields the form defines for this operation are sent. Anything else in the input is ignored.
  const form = await fetchResourceForm(input.resourceType);
  if (!form.ok) return fail("The resource type could not be checked. Try again in a moment.");

  const configuration: Record<string, string | number | boolean> = {};
  for (const field of changeFields(input.resourceType, input.operation, form.data.fields)) {
    const raw = input.values[field.name];
    if (field.kind === "bool") {
      configuration[field.name] = raw === true;
      continue;
    }
    const text = typeof raw === "string" ? raw.trim() : "";
    if (text === "") {
      if (field.required) fields[field.name] = "This field is required.";
      continue;
    }
    if (field.kind === "number") {
      const value = Number(text);
      if (!Number.isFinite(value)) {
        fields[field.name] = "Enter a number.";
        continue;
      }
      configuration[field.name] = value;
    } else {
      configuration[field.name] = text;
    }
  }
  const existingItemId = input.operation === "modify" ? input.existingItemId : null;
  if (existingItemId !== null && !UUID_PATTERN.test(existingItemId)) {
    fields.existing_item_id = ITEM_NOT_AVAILABLE;
  }
  // D-1 (QA): a chosen item is sent with its Terraform address as resource_reference. The API needs both fields.
  if (existingItemId !== null) {
    const chosenReference = input.resourceReference.trim();
    if (referenceMatches(input.resourceType, chosenReference)) {
      configuration.resource_reference = chosenReference;
    } else {
      fields.existing_item_id ??= ITEM_NOT_AVAILABLE;
    }
  }
  // D.7: a modify names an inventory item. A typed reference alone is refused here, before the API is called.
  if (input.operation === "modify" && existingItemId === null) {
    fields.resource_reference = MODIFY_NEEDS_ITEM_MESSAGE;
  }
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  const body = createRequestBody({
    targetKey: input.targetKey,
    operation: input.operation,
    resourceType: input.resourceType,
    summary,
    configuration,
    existingItemId,
  });
  // createRequestBody returns null for a modify without an inventory item. It is refused here, before the API.
  if (body === null) return fail(MODIFY_NEEDS_ITEM_MESSAGE, { resource_reference: MODIFY_NEEDS_ITEM_MESSAGE });
  const created = await createRequest(input.slug, body, input.idempotencyKey);
  if (!created.ok) {
    // The API's own reason comes first (C01). The item and fallback texts apply when it gave none.
    const refused = refusalFor(created);
    if (refused) return fail(refused.message, refused.fields);
    // One open request per stack: the API names it. This is not a refused item, so no field is marked.
    const stackOpen = stackConflictMessage(created);
    if (stackOpen) return fail(stackOpen);
    // A refusal of the chosen item is shown as fixed text. Only the API's known refusal texts are shown verbatim.
    const itemMessage = existingItemId !== null ? itemRefusalMessage(created) : null;
    if (itemMessage) return fail(itemMessage, { existing_item_id: itemMessage });
    if (created.kind === "conflict") {
      return fail(
        "This change is already open for this target, or this attempt was sent with different values. Change the values, or start again.",
      );
    }
    if (created.kind === "invalid") return fail(REFUSED);
    if (created.kind === "not_found") return fail("This project or target is not available to you.");
    if (created.kind === "forbidden") return fail("Your role in this project does not allow creating changes.");
    return fail("The change could not be sent. Try again in a moment.");
  }
  return { ok: true, href: `/requests/${encodeURIComponent(created.data.code)}?${projectQuery(input.slug)}` };
}
