// Which form fields use an inventory selector instead of a typed ID (phase 02d, D.10-3). Pure, so it is unit tested.
// A field name that is not listed here keeps its typed input, because no selector exists for it.
import type { InventoryItem } from "./api/inventory";

export const SELECTOR_KINDS = ["ami", "vpc", "subnet", "security_group", "route_table", "instance_profile"] as const;
export type SelectorKind = (typeof SELECTOR_KINDS)[number];

const FIELD_SELECTOR: Readonly<Record<string, SelectorKind>> = {
  ami: "ami",
  image_id: "ami",
  vpc_id: "vpc",
  subnet_id: "subnet",
  security_group_id: "security_group",
  vpc_security_group_ids: "security_group",
  route_table_id: "route_table",
  iam_instance_profile: "instance_profile",
};

export function selectorKindFor(fieldName: string): SelectorKind | null {
  return FIELD_SELECTOR[fieldName] ?? null;
}

// The inventory resource type (phase 02d) for each catalog resource type. Null means the inventory has no such type,
// so a modify request for it cannot start from an inventory row.
const CATALOG_TYPE: Readonly<Record<string, string>> = {
  vpc: "aws_vpc",
  subnet: "aws_subnet",
  security_group: "aws_security_group",
  route_table: "aws_route_table",
  instance: "aws_instance",
  instance_profile: "aws_iam_instance_profile",
};

export function catalogTypeFor(inventoryType: string): string | null {
  return CATALOG_TYPE[inventoryType] ?? null;
}

export function inventoryTypeFor(catalogType: string): string | null {
  for (const [inventoryType, mapped] of Object.entries(CATALOG_TYPE)) {
    if (mapped === catalogType) return inventoryType;
  }
  return null;
}

// One item a modify request may start from. The label is built here, so no ARN or account id reaches the browser.
// No AWS run id is carried: a configuration-only change to a not-deployed item is verified from its Git source.
// `reference` is the item's Terraform address (for example aws_subnet.web). The API needs it with existing_item_id.
export type ModifyChoice = { id: string; label: string; deployed: boolean; reference: string };

// A name or identifier that looks like an ARN or a 12-digit account id is not shown.
const UNSAFE_TEXT = /arn:|\b\d{12}\b/i;

function choiceLabel(item: InventoryItem): string {
  const identifier = item.identifier && !UNSAFE_TEXT.test(item.identifier) ? item.identifier : null;
  const name = item.name && !UNSAFE_TEXT.test(item.name) ? item.name : null;
  if (name && identifier) return `${name} (${identifier})`;
  return name ?? identifier ?? "Unnamed item";
}

// Deployment states that still allow a configuration-only change when the Git source identity is verified
// (decisions.md item 8, owner 29 Dec 2026). Deployment is never guessed: `unknown` and `not_verified` are kept as shown.
const CONFIG_ONLY_DEPLOYMENT: ReadonlySet<string> = new Set(["not_deployed", "unknown", "not_verified"]);

// The items a modify request may start from (D.10-3, owner rules). Only Terraform-managed items from a fully read
// source are listed:
// - deployed and managed: a direct change (needs an AWS run id on the server);
// - managed Git-defined items with a verified source identity (stack and Terraform address) whatever their deployment
//   status is (not_deployed, unknown or not_verified): a configuration-only change, with no AWS run id or cloud id;
// - unmanaged, pending, or any item whose source identity is incomplete: never listed. Unmanaged AWS resources go
//   through the controlled Import workflow instead.
// The API enforces the same rules and checks the repository and the source revision as well.
export function modifyChoices(items: readonly InventoryItem[]): ModifyChoice[] {
  return items.flatMap((item): ModifyChoice[] => {
    if (item.ownership_status !== "managed" || item.source_status !== "ok") return [];
    const label = choiceLabel(item);
    const reference = item.terraform_address ?? "";
    if (item.deployment_status === "deployed") return [{ id: item.id, label, deployed: true, reference }];
    const sourceVerified = item.stack !== null && item.terraform_address !== null;
    if (sourceVerified && CONFIG_ONLY_DEPLOYMENT.has(item.deployment_status)) {
      return [{ id: item.id, label, deployed: false, reference }];
    }
    return [];
  });
}

export function isModifyChoice(items: readonly InventoryItem[], itemId: string): boolean {
  return modifyChoices(items).some((choice) => choice.id === itemId);
}
