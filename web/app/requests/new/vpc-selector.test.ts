import { describe, expect, it } from "vitest";
import { SELECTOR_KINDS } from "../../../lib/selector-fields";
import { selectorSource } from "../../../lib/selector-source";

// A02 F1: the VPC choice of every change form (instance, subnet, security group) comes from the target's VPC list, the
// same list the dedicated subnet and security-group forms use. The inventory selector returned no VPC on a fresh stack.
describe("New change selector source (A02, F1)", () => {
  it("reads the VPC choice from the target's VPC list", () => {
    expect(selectorSource("vpc")).toBe("vpc_list");
  });

  it("keeps the inventory selector for every other kind", () => {
    const others = SELECTOR_KINDS.filter((kind) => kind !== "vpc");
    expect(others.length).toBeGreaterThan(0);
    for (const kind of others) expect(selectorSource(kind)).toBe("inventory");
  });
});
