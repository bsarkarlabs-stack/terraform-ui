import { describe, expect, it } from "vitest";
import { DISCOVERED_PAGE_SIZE, catalogHref, matchesQuery } from "./catalog-view";

describe("catalogHref", () => {
  it("links only enabled types", () => {
    expect(catalogHref("aws_instance", "enabled")).toBe("/catalog/aws_instance");
    expect(catalogHref("aws_s3_bucket", "discovered")).toBeNull();
    expect(catalogHref("aws_iam_role", "blocked")).toBeNull();
  });

  it("keeps the reviewed subnet page for aws_subnet", () => {
    expect(catalogHref("aws_subnet", "enabled")).toBe("/catalog/subnet");
  });
});

describe("matchesQuery", () => {
  it("matches a case-insensitive substring and treats blank as everything", () => {
    expect(matchesQuery("aws_s3_bucket", "BUCKET")).toBe(true);
    expect(matchesQuery("aws_s3_bucket", "  ")).toBe(true);
    expect(matchesQuery("aws_s3_bucket", "instance")).toBe(false);
  });
});

describe("discovered page size", () => {
  it("is a positive limit, so the list stays readable", () => {
    expect(DISCOVERED_PAGE_SIZE).toBeGreaterThan(0);
    expect(DISCOVERED_PAGE_SIZE).toBeLessThanOrEqual(200);
  });
});
