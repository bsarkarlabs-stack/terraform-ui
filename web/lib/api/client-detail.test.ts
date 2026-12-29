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

  it("does not return a string detail for other statuses", () => {
    expect(failureFor(404, { detail: TEXT })).toEqual({ kind: "not_found" });
    expect(failureFor(409, { detail: TEXT })).toEqual({ kind: "conflict" });
  });
});
