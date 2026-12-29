import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

// The catalog form's copy must match the product: the database step is done, and this form still creates no request.
// Contract test on the source text, as the live-events test does; the form itself has no component test harness.
const catalogPage = readFileSync(join(process.cwd(), "app", "catalog", "[type]", "page.tsx"), "utf8");
const requestForm = readFileSync(join(process.cwd(), "components", "ResourceRequestForm.tsx"), "utf8");

describe("catalog form copy (Stage C)", () => {
  it("no longer says the request waits for the database step (D3), which is done", () => {
    expect(catalogPage).not.toContain("waits for the database step");
    expect(catalogPage).not.toContain("phase B");
    expect(requestForm).not.toContain("waits for the database step");
    expect(requestForm).not.toContain("D3");
  });

  it("says the form is not connected yet and points to New change", () => {
    expect(catalogPage).toContain("is not connected yet");
    expect(catalogPage).toContain('href="/requests/new"');
    expect(requestForm).toContain("Create request (not connected yet)");
  });

  it("keeps the create button disabled (behaviour unchanged)", () => {
    expect(requestForm).toMatch(/<button type="button" disabled>\s*Create request \(not connected yet\)\s*<\/button>/);
  });
});
