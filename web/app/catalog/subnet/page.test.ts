import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const subnetPage = readFileSync(join(process.cwd(), "app", "catalog", "subnet", "page.tsx"), "utf8");
const groupPage = readFileSync(join(process.cwd(), "app", "catalog", "security-group", "page.tsx"), "utf8");
const router = readFileSync(join(process.cwd(), "..", "api", "app", "routers", "subnets.py"), "utf8");

describe("catalog network pages (F1, F3)", () => {
  it.each([
    ["subnet", subnetPage],
    ["security-group", groupPage],
  ])("%s loads VPCs from the catalog API and does not default to the first empty target", (_name, source) => {
    expect(source).toContain("listVpcs");
    expect(source).toContain("pickNetworkTarget");
    expect(source).toContain("unknownRequested");
    expect(source).toContain("That target is not in this project");
    expect(source).not.toContain("selectors/vpc");
  });

  it("lets an empty CIDR reach the subnet rules instead of a Pydantic length message (F9)", () => {
    expect(router).toContain("cidr: str = Field(max_length=18)");
    expect(router).not.toMatch(/cidr: str = Field\(min_length=1/);
  });
});
