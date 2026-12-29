import { describe, expect, it } from "vitest";
import { modifyItemId, referenceExample, referenceMatches } from "./change-reference";

describe("referenceMatches (C4-5)", () => {
  it("accepts a Terraform address of the same resource type", () => {
    expect(referenceMatches("aws_subnet", "aws_subnet.app_a")).toBe(true);
    expect(referenceMatches("aws_instance", "aws_instance.web-1")).toBe(true);
  });

  it("refuses another type, a missing name, paths, spaces and dotted names", () => {
    expect(referenceMatches("aws_subnet", "aws_instance.web")).toBe(false);
    expect(referenceMatches("aws_subnet", "aws_subnet")).toBe(false);
    expect(referenceMatches("aws_subnet", "aws_subnet.app a")).toBe(false);
    expect(referenceMatches("aws_subnet", "aws_subnet.../../etc")).toBe(false);
    expect(referenceMatches("aws_subnet", "aws_subnet.a.b")).toBe(false);
    expect(referenceMatches("aws_subnet", "aws_subnet.9lives")).toBe(false);
  });

  it("escapes the type so regex characters cannot change the rule", () => {
    expect(referenceMatches("aws.subnet", "awsXsubnet.app")).toBe(false);
  });

  it("gives an example for the hint", () => {
    expect(referenceExample("aws_subnet")).toBe("aws_subnet.web");
  });
});

describe("modifyItemId (D.7, D7-1)", () => {
  const id = "7f3c2a10-9b1e-4c2d-8a55-1234567890ab";

  it("returns a valid inventory item id, trimmed", () => {
    expect(modifyItemId(id)).toBe(id);
    expect(modifyItemId(`  ${id}  `)).toBe(id);
  });

  it("refuses a missing item, so a typed reference alone is never sent as a modify", () => {
    expect(modifyItemId(undefined)).toBeNull();
    expect(modifyItemId("")).toBeNull();
    expect(modifyItemId("   ")).toBeNull();
  });

  it("refuses anything that is not an id", () => {
    expect(modifyItemId("aws_subnet.app_a")).toBeNull();
    expect(modifyItemId("../../etc")).toBeNull();
    expect(modifyItemId(`${id}x`)).toBeNull();
  });
});
