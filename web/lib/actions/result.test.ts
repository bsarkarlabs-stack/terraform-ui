import { describe, expect, it } from "vitest";
import { failureFor } from "../api/client";
import { PROJECT_SLUG_TAKEN, explainFailure } from "./result";

describe("explainFailure: not-found text is per action (review item 3)", () => {
  it("uses the caller's text for a 404 when one is given", () => {
    const result = explainFailure(failureFor(404, null), "changing roles", undefined, "This member is not in this project.");
    expect(result).toEqual({ ok: false, message: "This member is not in this project.", fields: {} });
  });

  it("keeps the project wording for a 404 when no text is given", () => {
    expect(explainFailure(failureFor(404, null), "adding members")).toEqual({
      ok: false,
      message: "This project is not available to you.",
      fields: {},
    });
  });
});

describe("project slug conflict wording (review item 4)", () => {
  it("names the slug, which is what the API's 409 is about", () => {
    expect(PROJECT_SLUG_TAKEN).toBe("A project with this slug already exists.");
    expect(PROJECT_SLUG_TAKEN).not.toMatch(/name/);
  });
});
