import { describe, expect, it } from "vitest";
import type { InventoryItem } from "./api/inventory";
import {
  SELECTOR_KINDS,
  catalogTypeFor,
  inventoryTypeFor,
  isModifyChoice,
  modifyChoices,
  selectorKindFor,
} from "./selector-fields";

function item(overrides: Partial<InventoryItem>): InventoryItem {
  return {
    id: "00000000-0000-4000-8000-000000000001",
    target: "unified-uat",
    account_ref: "uat",
    region: "eu-west-1",
    stack: "network",
    terraform_address: "aws_subnet.web",
    resource_type: "subnet",
    identifier: "subnet-0abc",
    name: "web",
    source_status: "ok",
    deployment_status: "deployed",
    ownership_status: "managed",
    attributes: {},
    observed_run_id: "run-1",
    observed_at: "2026-12-29T03:00:00Z",
    ...overrides,
  };
}

const DEPLOYED = item({ id: "11111111-1111-4111-8111-111111111111" });
const NOT_DEPLOYED = item({
  id: "22222222-2222-4222-8222-222222222222",
  deployment_status: "not_deployed",
  identifier: "subnet-0def",
  name: "api",
});
const UNMANAGED = item({ id: "33333333-3333-4333-8333-333333333333", ownership_status: "unmanaged", name: "legacy" });
const UNVERIFIED = item({ id: "44444444-4444-4444-8444-444444444444", deployment_status: "not_verified", name: "maybe" });
const UNKNOWN_DEPLOYMENT = item({ id: "45454545-4545-4545-8545-454545454545", deployment_status: "unknown", name: "tbd-deploy" });
const UNKNOWN_OWNER = item({ id: "55555555-5555-4555-8555-555555555555", ownership_status: "unknown", name: "tbd" });
const PENDING = item({ id: "66666666-6666-4666-8666-666666666666", deployment_status: "pending", name: "queued" });

describe("modify eligibility, the four cases (D.10-3, owner rules)", () => {
  it("deployed and Terraform-managed: listed for a direct change", () => {
    const [choice] = modifyChoices([DEPLOYED]);
    expect(choice).toEqual({ id: DEPLOYED.id, label: "web (subnet-0abc)", deployed: true, reference: "aws_subnet.web" });
  });

  it("verified Git source, not deployed: listed for a configuration-only change, with no run id", () => {
    const [choice] = modifyChoices([NOT_DEPLOYED]);
    expect(choice).toEqual({ id: NOT_DEPLOYED.id, label: "api (subnet-0def)", deployed: false, reference: "aws_subnet.web" });
    expect(Object.keys(choice)).toEqual(["id", "label", "deployed", "reference"]);
  });

  it("verified Git source with deployment unknown or not verified: listed for a configuration-only change (S4, item 8)", () => {
    expect(modifyChoices([UNVERIFIED]).map((c) => [c.id, c.deployed])).toEqual([[UNVERIFIED.id, false]]);
    expect(modifyChoices([UNKNOWN_DEPLOYMENT]).map((c) => [c.id, c.deployed])).toEqual([[UNKNOWN_DEPLOYMENT.id, false]]);
  });

  it("managed item without a verified source identity (no stack or address): never listed", () => {
    const noStack = item({ id: "99999999-9999-4999-8999-999999999992", deployment_status: "not_verified", stack: null });
    const noAddress = item({ id: "99999999-9999-4999-8999-999999999993", deployment_status: "unknown", terraform_address: null });
    expect(modifyChoices([noStack, noAddress])).toEqual([]);
  });

  it("unmanaged AWS resource: never listed (Import workflow only)", () => {
    expect(modifyChoices([UNMANAGED])).toEqual([]);
  });

  it("ownership unknown or pending deployment: never listed", () => {
    expect(modifyChoices([UNKNOWN_OWNER])).toEqual([]);
    expect(modifyChoices([PENDING])).toEqual([]);
  });

  it("managed item whose source was not read fully: never listed", () => {
    const partial = item({ id: "99999999-9999-4999-8999-999999999991", source_status: "partial" });
    expect(modifyChoices([partial])).toEqual([]);
  });
});

describe("modify choices (D.10-3)", () => {
  it("lists managed items with a verified source; excludes unmanaged, unknown ownership and pending", () => {
    const choices = modifyChoices([DEPLOYED, NOT_DEPLOYED, UNMANAGED, UNVERIFIED, UNKNOWN_OWNER, PENDING]);
    expect(choices.map((c) => c.id)).toEqual([DEPLOYED.id, NOT_DEPLOYED.id, UNVERIFIED.id]);
  });

  it("marks deployed items for a direct change and the rest for a configuration-only change", () => {
    const choices = modifyChoices([DEPLOYED, NOT_DEPLOYED, UNVERIFIED]);
    expect(choices.map((c) => c.deployed)).toEqual([true, false, false]);
  });

  it("labels an item by its name and identifier, never by an ARN or an account id", () => {
    const withArn = item({
      id: "77777777-7777-4777-8777-777777777777",
      name: "arn:aws:ec2:eu-west-1:123456789012:subnet/subnet-0abc",
      identifier: "subnet-0ghi",
    });
    const withAccount = item({ id: "88888888-8888-4888-8888-888888888888", name: null, identifier: "123456789012" });
    const labels = modifyChoices([DEPLOYED, withArn, withAccount]).map((c) => c.label);
    expect(labels).toEqual(["web (subnet-0abc)", "subnet-0ghi", "Unnamed item"]);
    for (const label of labels) {
      expect(label).not.toMatch(/arn:|\d{12}/i);
    }
  });

  it("accepts an item id only when it is one of the choices", () => {
    const items = [DEPLOYED, UNMANAGED];
    expect(isModifyChoice(items, DEPLOYED.id)).toBe(true);
    expect(isModifyChoice(items, UNMANAGED.id)).toBe(false);
    expect(isModifyChoice(items, "99999999-9999-4999-8999-999999999999")).toBe(false);
  });
});

describe("catalog and inventory resource types", () => {
  it("maps a catalog type to its inventory type and back", () => {
    expect(inventoryTypeFor("aws_subnet")).toBe("subnet");
    expect(catalogTypeFor("subnet")).toBe("aws_subnet");
    expect(catalogTypeFor("instance_profile")).toBe("aws_iam_instance_profile");
  });

  it("returns null for a type the inventory does not have", () => {
    expect(inventoryTypeFor("aws_s3_bucket")).toBeNull();
    expect(catalogTypeFor("ami")).toBeNull();
  });
});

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
