import { describe, expect, it } from "vitest";
import { failureFor } from "./api/client";
import {
  ITEM_NOT_AVAILABLE,
  ITEM_REFUSED,
  createRequestBody,
  itemRefusalMessage,
  usesTypedReference,
  type ChangeDraft,
} from "./change-payload";

const BASE: ChangeDraft = {
  targetKey: "unified-uat",
  operation: "create",
  resourceType: "aws_subnet",
  summary: "Add a subnet",
  configuration: { cidr_block: "10.0.1.0/24" },
  existingItemId: null,
};

const ITEM = "11111111-1111-4111-8111-111111111111";

describe("create request body (D.10-3)", () => {
  it("has no existing_item_id for a create request, even when an item is set", () => {
    const body = createRequestBody({ ...BASE, existingItemId: ITEM });
    expect(body).not.toHaveProperty("existing_item_id");
    expect(JSON.parse(JSON.stringify(body))).not.toHaveProperty("existing_item_id");
  });

  it("sends the body fields the API expects", () => {
    expect(createRequestBody(BASE)).toEqual({
      target_key: "unified-uat",
      operation: "create",
      resource_type: "aws_subnet",
      summary: "Add a subnet",
      configuration: { cidr_block: "10.0.1.0/24" },
    });
  });
});

describe("modify request body (D.10-3)", () => {
  const MODIFY = { ...BASE, operation: "modify" as const };

  it("has no existing_item_id when no inventory item was chosen (Stage C typed path)", () => {
    const body = createRequestBody(MODIFY);
    expect(body).not.toHaveProperty("existing_item_id");
    expect(JSON.parse(JSON.stringify(body))).not.toHaveProperty("existing_item_id");
  });

  it("sends existing_item_id when an inventory item was chosen", () => {
    const body = createRequestBody({ ...MODIFY, existingItemId: ITEM });
    expect(body.existing_item_id).toBe(ITEM);
    expect(JSON.parse(JSON.stringify(body))).toMatchObject({ operation: "modify", existing_item_id: ITEM });
  });

  it("maps the API refusals of a chosen item to fixed copy: 404 shared, 400 and 409 refused", () => {
    // 404: another project's item, an unknown id or a foreign target. One shared message for all of them.
    expect(itemRefusalMessage({ kind: "not_found" })).toBe(ITEM_NOT_AVAILABLE);
    // 400: unverified, not-deployed or wrong-type item (the API's detail text is not used).
    expect(itemRefusalMessage({ kind: "invalid", fields: null })).toBe(ITEM_REFUSED);
    // 409: a refused item, or the same change already open.
    expect(itemRefusalMessage({ kind: "conflict" })).toBe(ITEM_REFUSED);
  });

  it("leaves field errors and other failures to the normal path", () => {
    expect(itemRefusalMessage({ kind: "invalid", fields: { cidr_block: "Check this value." } })).toBeNull();
    expect(itemRefusalMessage({ kind: "forbidden" })).toBeNull();
    expect(itemRefusalMessage({ kind: "unavailable" })).toBeNull();
  });

  it("the refusal copy never names the API's internal reason or any ARN or account id", () => {
    for (const message of [ITEM_NOT_AVAILABLE, ITEM_REFUSED]) {
      expect(message).not.toMatch(/inventory item|request's target|arn:|\d{12}/i);
    }
  });

  it("uses the typed reference only when no item was chosen", () => {
    expect(usesTypedReference({ operation: "modify", existingItemId: null })).toBe(true);
    expect(usesTypedReference({ operation: "modify", existingItemId: ITEM })).toBe(false);
    expect(usesTypedReference({ operation: "create", existingItemId: null })).toBe(false);
  });
});

// DEF-1 (QA-02): the API answers 400 with a string detail for a refused item. The page shows the API's exact text.
describe("refused modify item shows the API's fixed text (DEF-1)", () => {
  // Verbatim from MODIFY_REFERENCE_MESSAGES in api/app/services/inventory.py.
  const NOT_VERIFIED = "the inventory item is not verified; reference a verified item";
  const NOT_MANAGED =
    "the inventory item is not managed by Terraform; bring it under Terraform with the Import workflow";

  // The message shown for a 400 response with the given string detail, as the action builds it.
  const shownFor = (detail: string) => itemRefusalMessage(failureFor(400, { detail }));

  it("shows the exact not_verified text for a managed item that is not verified or pending", () => {
    expect(shownFor(NOT_VERIFIED)).toBe("the inventory item is not verified; reference a verified item");
  });

  it("shows the exact not_managed text, with the Import pointer, for an unmanaged item", () => {
    expect(shownFor(NOT_MANAGED)).toBe(NOT_MANAGED);
    expect(shownFor(NOT_MANAGED)).toContain("Import workflow");
  });

  it("shows the other fixed 400 texts verbatim", () => {
    for (const text of [
      "the inventory item is not of the request's resource type",
      "only a modify request can reference an existing resource",
      "this request already references an inventory item",
    ]) {
      expect(shownFor(text)).toBe(text);
    }
  });

  it("shows the generic text for an unknown refusal and never the raw detail", () => {
    const raw = "role arn:aws:iam::EXAMPLE:role/internal failed";
    expect(shownFor("an unknown refusal")).toBe(ITEM_REFUSED);
    expect(shownFor(raw)).toBe(ITEM_REFUSED);
    expect(shownFor(raw)).not.toContain("arn:aws");
  });

  it("keeps the 404 and 409 copy unchanged", () => {
    expect(itemRefusalMessage(failureFor(404, { detail: NOT_VERIFIED }))).toBe(ITEM_NOT_AVAILABLE);
    expect(itemRefusalMessage(failureFor(409, { detail: NOT_VERIFIED }))).toBe(ITEM_REFUSED);
  });
});
