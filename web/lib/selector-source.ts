// Where a selector's values come from on the New change page (A02, F1). The VPC choice comes from the target's VPC
// list (GET /targets/{key}/vpcs), so every change form offers the VPCs the subnet and security-group forms use. The
// inventory selector returned no VPC on a fresh stack. Every other kind comes from the inventory selector endpoint.
import type { SelectorKind } from "./selector-fields";

export type SelectorSource = "vpc_list" | "inventory";

export function selectorSource(kind: SelectorKind): SelectorSource {
  return kind === "vpc" ? "vpc_list" : "inventory";
}
