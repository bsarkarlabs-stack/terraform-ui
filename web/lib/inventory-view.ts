// Pure rules for the inventory page (phase 02d, D.10-1). No I/O here, so they are unit tested with Vitest.
// The three status fields stay separate (D4-3). The summary state is only a display label built from them.
import type { DiscoveryRun, InventoryItem, InventoryQuery } from "./api/inventory";

export const RESOURCE_TYPES = ["vpc", "subnet", "security_group", "route_table", "ami", "instance", "instance_profile"] as const;
export const SOURCE_STATUSES = ["ok", "partial", "failed", "not_run", "pending"] as const;
export const DEPLOYMENT_STATUSES = ["deployed", "not_deployed", "unknown", "not_verified", "pending"] as const;
export const OWNERSHIP_STATUSES = ["managed", "unmanaged", "unknown", "not_verified", "pending"] as const;

export const SOURCE_LABELS: Record<string, string> = {
  ok: "Source OK",
  partial: "Source partial",
  failed: "Source failed",
  not_run: "Source not run",
  pending: "Source pending",
};
export const DEPLOYMENT_LABELS: Record<string, string> = {
  deployed: "Deployed",
  not_deployed: "Not deployed",
  unknown: "Deployment unknown",
  not_verified: "Deployment not verified",
  pending: "Deployment pending",
};
export const OWNERSHIP_LABELS: Record<string, string> = {
  managed: "Managed by Terraform",
  unmanaged: "Not in Terraform",
  unknown: "Ownership unknown",
  not_verified: "Ownership not verified",
  pending: "Ownership pending",
};

// The label for an item whose status cannot be confirmed. Shown next to the state, never hidden.
export const UNVERIFIED_LABEL = "Unverified";

export const RESOURCE_TYPE_LABELS: Record<string, string> = {
  vpc: "VPC",
  subnet: "Subnet",
  security_group: "Security group",
  route_table: "Route table",
  ami: "AMI",
  instance: "Instance",
  instance_profile: "Instance profile",
  key_pair: "Key pair",
  instance_type: "Instance type",
};

const TARGET_KEY = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;

export type InventoryFilters = {
  target: string;
  resourceType: string;
  sourceStatus: string;
  deploymentStatus: string;
  ownershipStatus: string;
};

function allowed(value: string | undefined, values: readonly string[]): string {
  return value !== undefined && values.includes(value) ? value : "";
}

// Unknown or malformed values are dropped. The API would refuse them anyway (422), so the page shows all rows instead.
export function parseInventoryFilters(params: {
  target?: string;
  resource_type?: string;
  source_status?: string;
  deployment_status?: string;
  ownership_status?: string;
}): InventoryFilters {
  return {
    target: params.target !== undefined && TARGET_KEY.test(params.target) ? params.target : "",
    resourceType: allowed(params.resource_type, RESOURCE_TYPES),
    sourceStatus: allowed(params.source_status, SOURCE_STATUSES),
    deploymentStatus: allowed(params.deployment_status, DEPLOYMENT_STATUSES),
    ownershipStatus: allowed(params.ownership_status, OWNERSHIP_STATUSES),
  };
}

// The API query for these filters. Empty filters are left out, so "all" means no parameter.
export function inventoryQuery(filters: InventoryFilters): InventoryQuery {
  return {
    target: filters.target,
    resource_type: filters.resourceType,
    source_status: filters.sourceStatus,
    deployment_status: filters.deploymentStatus,
    ownership_status: filters.ownershipStatus,
  };
}

// Verified means the deployment and the ownership are both known. A not_verified or unknown status is unverified.
export function isUnverified(item: Pick<InventoryItem, "deployment_status" | "ownership_status">): boolean {
  return (
    item.deployment_status === "not_verified" ||
    item.deployment_status === "unknown" ||
    item.ownership_status === "not_verified" ||
    item.ownership_status === "unknown"
  );
}

export type DisplayState = "Pending" | "Unverified" | "Not deployed" | "Unmanaged" | "Deployed" | "Terraform-defined";

// One display label from the three fields. Order matters: pending and unverified come before the rest.
export function displayState(item: InventoryItem): DisplayState {
  if (item.source_status === "pending" || item.deployment_status === "pending" || item.ownership_status === "pending") {
    return "Pending";
  }
  if (isUnverified(item)) return "Unverified";
  if (item.deployment_status === "not_deployed") return "Not deployed";
  if (item.ownership_status === "unmanaged") return "Unmanaged";
  if (item.deployment_status === "deployed" && item.ownership_status === "managed") return "Deployed";
  return "Terraform-defined";
}

export function stateTone(state: DisplayState): "good" | "bad" | "attention" | "working" | "neutral" {
  switch (state) {
    case "Deployed":
      return "good";
    case "Not deployed":
      return "bad";
    case "Unverified":
      return "attention";
    case "Pending":
      return "working";
    default:
      return "neutral";
  }
}

export function labelOf(map: Record<string, string>, status: string): string {
  return map[status] ?? status;
}

// DEF-10 (owner rule S4 option D, docs/decisions.md item 8): Deployed and Managed are shown only with verified identity
// evidence. The backend applies the same gate and returns the effective status. This view model applies it again to
// the rows it shows, so no label can be ahead of the evidence. It only lowers a status, never raises one.
// - deployed or not_deployed is an AWS observation: it needs a succeeded discovery run for the item's target;
// - managed is the Terraform ownership: it needs a Git-defined identity (stack, Terraform address, complete source scan).
//   It does not wait for the AWS run (S4 keeps source identity separate from deployment).
// An AWS-only item is never managed. Names and tags are never used.
export function verifiedItem(item: InventoryItem, runs: readonly DiscoveryRun[]): InventoryItem {
  const succeeded = targetDiscovery(item.target, runs).succeeded;
  let deployment = item.deployment_status;
  let ownership = item.ownership_status;
  if ((deployment === "deployed" || deployment === "not_deployed") && !succeeded) deployment = "not_verified";
  if (ownership === "managed") {
    const identity = item.source_status === "ok" && item.stack !== null && item.terraform_address !== null;
    if (!identity) ownership = "not_verified";
  }
  return { ...item, deployment_status: deployment, ownership_status: ownership };
}

export type TargetDiscovery = { succeeded: boolean; reason: string };

// The pending panel stays for a target until a real run has succeeded for it. Otherwise the reason is the true one.
export function targetDiscovery(targetKey: string, runs: readonly DiscoveryRun[]): TargetDiscovery {
  const mine = runs.filter((run) => run.target === targetKey);
  if (mine.some((run) => run.status === "succeeded")) return { succeeded: true, reason: "" };
  if (mine.length === 0) {
    return { succeeded: false, reason: "No discovery run has been started for this target yet." };
  }
  const latest = [...mine].sort((a, b) => b.started_at.localeCompare(a.started_at))[0];
  if (latest.status === "running") {
    return { succeeded: false, reason: "A discovery run is still running. No run has succeeded for this target yet." };
  }
  const code = latest.error_code ? ` (${latest.error_code})` : "";
  return {
    succeeded: false,
    reason: `The last run ended as ${latest.status}${code}. No run has succeeded for this target yet.`,
  };
}
