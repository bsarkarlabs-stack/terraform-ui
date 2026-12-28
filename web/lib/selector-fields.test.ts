import { describe, expect, it } from "vitest";
import { SELECTOR_KINDS, selectorKindFor } from "./selector-fields";

describe("selector fields", () => {
  it("offers a selector for each form field that holds an AWS value", () => {
    expect(selectorKindFor("vpc_id")).toBe("vpc");
    expect(selectorKindFor("subnet_id")).toBe("subnet");
    expect(selectorKindFor("vpc_security_group_ids")).toBe("security_group");
    expect(selectorKindFor("route_table_id")).toBe("route_table");
    expect(selectorKindFor("iam_instance_profile")).toBe("instance_profile");
    expect(selectorKindFor("ami")).toBe("ami");
  });

  it("keeps a typed input for fields with no selector", () => {
    expect(selectorKindFor("cidr_block")).toBeNull();
    expect(selectorKindFor("availability_zone")).toBeNull();
    expect(selectorKindFor("summary")).toBeNull();
  });

  it("lists only the six selector kinds the API serves", () => {
    expect([...SELECTOR_KINDS].sort()).toEqual(
      ["ami", "instance_profile", "route_table", "security_group", "subnet", "vpc"].sort(),
    );
  });
});
