// Which form fields use an inventory selector instead of a typed ID (phase 02d, D.10-3). Pure, so it is unit tested.
// A field name that is not listed here keeps its typed input, because no selector exists for it.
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
