import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { fieldA11y } from "./field-a11y";

describe("fieldA11y", () => {
  it("links the hint and the error", () => {
    expect(fieldA11y("a", "bad", "a-hint")).toEqual({ "aria-invalid": true, "aria-describedby": "a-hint a-error" });
    expect(fieldA11y("a", undefined)).toEqual({ "aria-invalid": undefined, "aria-describedby": undefined });
  });

  // F5: in these forms every fieldA11y("x", ...) has an element with id="x-error".
  it.each(["SubnetForm", "SecurityGroupForm", "TargetForms", "ManageForms"])("%s has an element for each error id", (name) => {
    const source = readFileSync(join(__dirname, "..", "components", `${name}.tsx`), "utf8");
    const ids = [...source.matchAll(/fieldA11y\("([\w-]+)"/g)].map((m) => m[1]);
    expect(ids.length).toBeGreaterThan(0);
    for (const id of ids) expect(source, id).toContain(`id="${id}-error"`);
    expect(source).not.toMatch(/aria-invalid=/);
  });
});
