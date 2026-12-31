import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { failureFor } from "./api/client";
import {
  ITEM_NOT_AVAILABLE,
  ITEM_NOT_FOUND_TEXT,
  ITEM_NO_OBSERVED_RUN_TEXT,
  ITEM_REFUSED,
  changeFields,
  createRequestBody,
  itemRefusalMessage,
  stackConflictMessage,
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

  it("builds no body for a modify without an inventory item, so the API is never sent a typed-only modify", () => {
    expect(createRequestBody(MODIFY)).toBeNull();
    expect(createRequestBody({ ...MODIFY, existingItemId: null })).toBeNull();
  });

  it("sends existing_item_id when an inventory item was chosen", () => {
    const body = createRequestBody({ ...MODIFY, existingItemId: ITEM });
    expect(body?.existing_item_id).toBe(ITEM);
    expect(JSON.parse(JSON.stringify(body))).toMatchObject({ operation: "modify", existing_item_id: ITEM });
  });

  it("maps a refused chosen item without a known API text to fixed copy", () => {
    // 404 with no known text: fixed copy.
    expect(itemRefusalMessage({ kind: "not_found" })).toBe(ITEM_NOT_AVAILABLE);
    // 400 with no string detail: fixed copy.
    expect(itemRefusalMessage({ kind: "invalid", fields: null })).toBe(ITEM_REFUSED);
    // 409 with no known text (a refused item, or the same change already open): fixed copy.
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
});

// C02: the fields a change form shows and sends.
describe("change form fields (C02)", () => {
  const CATALOG = [
    { name: "vpc_id", kind: "text" as const, required: true, description: "" },
    { name: "name", kind: "text" as const, required: false, description: "" },
  ];

  // SECURITY_GROUP_FIELDS in api/app/services/resource_rules.py: any other key is refused.
  function apiGroupFields(): string[] {
    const source = readFileSync(join(__dirname, "..", "..", "api", "app", "services", "resource_rules.py"), "utf8");
    const names = ["_GROUP_TEXT", "_GROUP_OPTIONAL_TEXT", "_GROUP_PORTS"].flatMap((constant) => {
      const tuple = new RegExp(`^${constant} = \\(([^)]*)\\)`, "m").exec(source);
      if (!tuple) throw new Error(`${constant} not found in resource_rules.py`);
      return [...tuple[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    });
    return ["vpc_id", ...names];
  }

  it("offers exactly the API's rule fields for a security group modify", () => {
    const fields = changeFields("aws_security_group", "modify", CATALOG);
    expect(fields.map((f) => f.name).sort()).toEqual(apiGroupFields().sort());
    expect(fields.find((f) => f.name === "source_group_id")?.selector).toBe("security_group");
  });

  it("requires no catalog field of another type on a modify: the resource already has a value", () => {
    expect(changeFields("aws_subnet", "modify", CATALOG).map((f) => [f.name, f.required])).toEqual([
      ["vpc_id", false],
      ["name", false],
    ]);
  });

  it("keeps the catalog fields as they are for a create", () => {
    expect(changeFields("aws_subnet", "create", CATALOG)).toEqual(CATALOG);
    expect(changeFields("aws_security_group", "create", CATALOG)).toEqual(CATALOG);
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

});

// DEF-R1: the API's 404 and 409 texts for a refused inventory item are shown verbatim (D.7, D.10-3).
describe("refused modify item shows the API's 404 and 409 text (DEF-R1)", () => {
  // The message shown for a failed create call, as the action builds it from the API response.
  const shownFor = (status: number, detail: unknown) => itemRefusalMessage(failureFor(status, { detail }));

  it("shows the API's not-found text for a 404", () => {
    expect(ITEM_NOT_FOUND_TEXT).toBe("the inventory item was not found for this request's target");
    expect(shownFor(404, ITEM_NOT_FOUND_TEXT)).toBe("the inventory item was not found for this request's target");
  });

  it("shows the API's no-observed-run text for a 409", () => {
    expect(ITEM_NO_OBSERVED_RUN_TEXT).toBe(
      "the inventory item has no observed discovery run; run discovery again before referencing it",
    );
    expect(shownFor(409, ITEM_NO_OBSERVED_RUN_TEXT)).toBe(
      "the inventory item has no observed discovery run; run discovery again before referencing it",
    );
  });

  it("shows the fixed copy for any other 404 text or no detail", () => {
    expect(shownFor(404, "project not found")).toBe(ITEM_NOT_AVAILABLE);
    expect(itemRefusalMessage(failureFor(404, null))).toBe(ITEM_NOT_AVAILABLE);
  });

  it("shows the fixed copy for any other 409, such as the same change already open", () => {
    expect(shownFor(409, "duplicate")).toBe(ITEM_REFUSED);
    expect(itemRefusalMessage(failureFor(409, null))).toBe(ITEM_REFUSED);
    // A 404 text is not a 409 text, and a 409 text is not a 404 text.
    expect(shownFor(409, ITEM_NOT_FOUND_TEXT)).toBe(ITEM_REFUSED);
    expect(shownFor(404, ITEM_NO_OBSERVED_RUN_TEXT)).toBe(ITEM_NOT_AVAILABLE);
  });

  it("never shows a raw detail that is not a known text", () => {
    const raw = "role arn:aws:iam::123456789012:role/internal failed";
    expect(shownFor(404, raw)).not.toContain("arn:aws");
    expect(shownFor(409, raw)).not.toContain("arn:aws");
  });
});

describe("stackConflictMessage (one open request per stack)", () => {
  it("names the open request for the stack conflict 409", () => {
    const failure = failureFor(409, { detail: "stack already has open request req-fbc181ae" });
    expect(stackConflictMessage(failure)).toContain("req-fbc181ae");
  });

  it("is null for any other failure, so the item and copy paths keep their own text", () => {
    expect(stackConflictMessage(failureFor(409, { detail: "an identical request is already open for this target" }))).toBeNull();
    expect(stackConflictMessage(failureFor(409, { detail: "stack already has open request req-fbc181ae extra" }))).toBeNull();
    expect(stackConflictMessage(failureFor(400, { detail: "stack already has open request req-fbc181ae" }))).toBeNull();
    expect(stackConflictMessage(failureFor(409, null))).toBeNull();
  });
});

// D-041: a different actor gets the generic detail, with no request code, state, summary or origin.
describe("stackConflictMessage for another actor's open request (D-041)", () => {
  const GENERIC = "stack already has open request held by another actor";
  const EXPECTED =
    "This stack already has an open change request from someone else in this project. Finish or reject it before you send another change to this stack.";

  it("gives the fixed other-actor text, with no req- code", () => {
    const message = stackConflictMessage(failureFor(409, { detail: GENERIC }));
    expect(message).toBe(EXPECTED);
    expect(message).not.toMatch(/req-/);
  });

  it("is exact, so a longer or prefixed detail is not taken for the other-actor text", () => {
    expect(stackConflictMessage(failureFor(409, { detail: `${GENERIC} req-fbc181ae` }))).toBeNull();
    expect(stackConflictMessage(failureFor(409, { detail: `${GENERIC}.` }))).toBeNull();
    expect(stackConflictMessage(failureFor(409, { detail: GENERIC.toUpperCase() }))).toBeNull();
  });

  it("is not given for a 400 with the same detail", () => {
    expect(stackConflictMessage(failureFor(400, { detail: GENERIC }))).toBeNull();
  });

  it("keeps the same-actor branch unchanged", () => {
    const message = stackConflictMessage(failureFor(409, { detail: "stack already has open request req-fbc181ae" }));
    expect(message).toBe(
      "This stack already has an open change request (req-fbc181ae). Finish or reject it before you send another change to this stack.",
    );
  });
});
