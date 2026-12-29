"use server";

// Submits a create request to the platform API (C4-1, C4-2). Server-only: the browser sends the form values here,
// and this action checks them against the catalog form before the API is called.
import { createRequest } from "@/lib/api/requests";
import { createRequestBody, usesTypedReference } from "@/lib/change-payload";
import { referenceExample, referenceMatches } from "@/lib/change-reference";
import { fetchResourceForm } from "@/lib/catalog-api";
import { projectQuery } from "@/lib/project-session";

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

const SUMMARY_MAX = 200;
const KEY_PATTERN = /^[A-Za-z0-9-]{8,64}$/;
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// Fixed text for an inventory refusal. The API's own detail text is never shown (see lib/api/client.ts).
const ITEM_NOT_AVAILABLE = "This resource is not available to you for a change. Choose another resource from the list.";
const ITEM_REFUSED =
  "This resource cannot be changed. A direct change needs a Terraform-managed resource that is deployed. A configuration-only change needs a Terraform-managed resource that is not yet deployed. Unmanaged or unverified resources cannot be changed. Choose another resource.";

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
  if (summary === "") fields.summary = "Enter a short summary.";
  else if (summary.length > SUMMARY_MAX) fields.summary = `Keep the summary under ${SUMMARY_MAX} characters.`;

  // Only the fields the catalog form defines are sent. Anything else in the input is ignored.
  const form = await fetchResourceForm(input.resourceType);
  if (!form.ok) return fail("The resource type could not be checked. Try again in a moment.");

  const configuration: Record<string, string | number | boolean> = {};
  for (const field of form.data.fields) {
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
  if (usesTypedReference({ operation: input.operation, existingItemId })) {
    const reference = input.resourceReference.trim();
    if (!referenceMatches(input.resourceType, reference)) {
      fields.resource_reference = `Enter a reference like ${referenceExample(input.resourceType)}.`;
    } else {
      configuration.resource_reference = reference;
    }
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
  const created = await createRequest(input.slug, body, input.idempotencyKey);
  if (!created.ok) {
    // A refusal of the chosen item has no field list (the API names the reason in plain text), so it is shown as fixed text.
    if (existingItemId !== null && created.kind === "not_found") {
      return fail(ITEM_NOT_AVAILABLE, { existing_item_id: ITEM_NOT_AVAILABLE });
    }
    if (existingItemId !== null && created.kind === "invalid" && created.fields === null) {
      return fail(ITEM_REFUSED, { existing_item_id: ITEM_REFUSED });
    }
    if (created.kind === "conflict") {
      return fail(
        "This change is already open for this target, or this attempt was sent with different values. Change the values, or start again.",
      );
    }
    if (created.kind === "invalid") {
      return fail("The platform did not accept these values.", created.fields ?? {});
    }
    if (created.kind === "not_found") return fail("This project or target is not available to you.");
    if (created.kind === "forbidden") return fail("Your role in this project does not allow creating changes.");
    return fail("The change could not be sent. Try again in a moment.");
  }
  return { ok: true, href: `/requests/${encodeURIComponent(created.data.code)}?${projectQuery(input.slug)}` };
}
