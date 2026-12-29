import { describe, expect, it } from "vitest";
import { approverWarning, MIN_APPROVERS, PLACEHOLDER_BADGE } from "./owner-placeholders";

describe("approverWarning (DEV-15)", () => {
  it("requires at least two approvers", () => {
    expect(MIN_APPROVERS).toBe(2);
  });

  it("returns no warning for two or more approvers", () => {
    expect(approverWarning(["a", "b"])).toBeNull();
    expect(approverWarning(["a", "b", "c"])).toBeNull();
  });

  it("returns a warning that names the count for one approver", () => {
    expect(approverWarning(["a"])).toBe("At least 2 approvers are required; 1 listed. Owner to confirm.");
  });

  it("returns a warning that says none are listed for an empty list", () => {
    expect(approverWarning([])).toBe("At least 2 approvers are required; none listed. Owner to confirm.");
  });
});

describe("placeholder badge text (DEV-15)", () => {
  it("is the exact badge text the owner asked for", () => {
    expect(PLACEHOLDER_BADGE).toBe("Placeholder: owner to confirm");
  });
});
