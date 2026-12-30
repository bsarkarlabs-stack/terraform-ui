import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

// The catalog form's copy and wiring. Contract test on the source text, as the live-events test does; the form itself
// has no component test harness.
const catalogPage = readFileSync(join(process.cwd(), "app", "catalog", "[type]", "page.tsx"), "utf8");
const requestForm = readFileSync(join(process.cwd(), "components", "ResourceRequestForm.tsx"), "utf8");

describe("catalog form copy (A02)", () => {
  it("no longer says that creating a request is not connected", () => {
    expect(catalogPage).not.toContain("not connected yet");
    expect(requestForm).not.toContain("not connected yet");
    expect(catalogPage).toContain('href="/requests/new"');
  });

  it("submits through the New change action, after a review step", () => {
    expect(requestForm).toContain("submitChange({");
    expect(requestForm).toContain("<ReviewSummary");
  });

  it("drops the choices of another target", () => {
    expect(catalogPage).toContain("${request.context.slug}:${request.context.targetKey}");
  });
});
