import { describe, expect, it } from "vitest";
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
