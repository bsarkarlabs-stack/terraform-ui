import { describe, expect, it } from "vitest";
import { failureFor } from "./client";

// DEF-1: a 400 with a string detail keeps that text on the failure, so the caller can match it to fixed copy.
describe("failureFor with a string detail (DEF-1)", () => {
  const TEXT = "the inventory item is not managed by Terraform; bring it under Terraform with the Import workflow";

  it("returns the string detail on a 400 failure, with no field errors", () => {
    expect(failureFor(400, { detail: TEXT })).toEqual({ kind: "invalid", fields: null, detail: TEXT });
  });

  it("does not add a detail to a 400 with a list of field errors", () => {
    const body = { detail: [{ loc: ["body", "resource_type"], msg: "bad", type: "value_error" }] };
    expect(failureFor(400, body)).toEqual({ kind: "invalid", fields: { resource_type: "Check this value." } });
  });

});

// DEF-R1: a 404 or 409 with a string detail keeps that text, so the caller can match it to fixed copy.
describe("failureFor 404 and 409 with a string detail (DEF-R1)", () => {
  const NOT_FOUND = "the inventory item was not found for this request's target";
  const NO_RUN = "the inventory item has no observed discovery run; run discovery again before referencing it";
  const TEXT = "a string detail that is not a 404 or 409 text";

  it("keeps the string detail on a 404 and on a 409", () => {
    expect(failureFor(404, { detail: NOT_FOUND })).toEqual({ kind: "not_found", detail: NOT_FOUND });
    expect(failureFor(409, { detail: NO_RUN })).toEqual({ kind: "conflict", detail: NO_RUN });
  });

  it("adds no detail key to a 404 or 409 without a string detail", () => {
    expect(failureFor(404, null)).toStrictEqual({ kind: "not_found" });
    expect(failureFor(409, { detail: [{ loc: ["body", "x"], msg: "x", type: "value_error" }] })).toStrictEqual({
      kind: "conflict",
    });
  });

  it("does not return a string detail for 403, 401 or a 5xx", () => {
    expect(failureFor(403, { detail: TEXT })).toStrictEqual({ kind: "forbidden" });
    expect(failureFor(401, { detail: TEXT })).toStrictEqual({ kind: "unauthorized" });
    expect(failureFor(500, { detail: TEXT })).toStrictEqual({ kind: "unavailable" });
  });
});
