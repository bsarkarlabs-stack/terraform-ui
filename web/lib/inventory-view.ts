// Pure rules for the inventory page (phase 02d, D.10-1). No I/O here, so they are unit tested with Vitest.
// The three status fields stay separate (D4-3). The summary state is only a display label built from them.
import type { DiscoveryRun, InventoryItem, InventoryQuery } from "./api/inventory";
import { TARGET_KEY_PATTERN } from "./target-key";

// The resource types the API's inventory filter accepts (ResourceType in api/app/routers/inventory_api.py).
export const RESOURCE_TYPES = [
  "vpc",
  "subnet",
  "security_group",
  "route_table",
  "ami",
  "instance",
  "instance_profile",
  "key_pair",
] as const;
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
    target: params.target !== undefined && TARGET_KEY_PATTERN.test(params.target) ? params.target : "",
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

// The DEF-10 gate (Deployed and Managed need verified evidence) is applied once, by the API, which returns the effective
// statuses on every row (api/app/services/inventory.py). The page shows those statuses as they are (review item 12).

// A run's error is a short code. Anything longer, or with an account-ID-shaped number in it, is not shown.
const SHORT_CODE = /^(?!.*\d{12})[A-Za-z][A-Za-z0-9._]{0,63}$/;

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
  const code = latest.error_code && SHORT_CODE.test(latest.error_code) ? ` (${latest.error_code})` : "";
  return {
    succeeded: false,
    reason: `The last run ended as ${latest.status}${code}. No run has succeeded for this target yet.`,
  };
}

// --- D04: refresh state, freshness, next step and impact -------------------------------------------------------------

// What went wrong with a refresh, in plain words. The code of an unknown error is never shown.
const REFRESH_FAILURES: Readonly<Record<string, string>> = {
  NotConfigured: "read access to this AWS account is not configured",
  InvalidConfig: "the AWS connection settings are not valid",
  Timeout: "AWS did not answer in time",
  Interrupted: "the refresh was interrupted",
  AccessDenied: "AWS refused read access",
  AccessDeniedException: "AWS refused read access",
  UnauthorizedOperation: "AWS refused read access",
  Throttling: "AWS limited the number of calls",
  ThrottlingException: "AWS limited the number of calls",
  RequestLimitExceeded: "AWS limited the number of calls",
};

export function refreshFailure(code: string | null): string {
  return code !== null && Object.hasOwn(REFRESH_FAILURES, code) ? REFRESH_FAILURES[code] : "AWS could not be read completely";
}

export type TargetRefresh = {
  lastGood: string | null; // when the last succeeded refresh finished
  outcome: "good" | "failed" | "incomplete" | "none"; // of the newest finished refresh
  running: boolean;
  problem: string | null;
};

// The refresh state of one target. A running refresh never hides the outcome of the one before it.
export function targetRefresh(targetKey: string, runs: readonly DiscoveryRun[]): TargetRefresh {
  const mine = runs.filter((run) => run.target === targetKey);
  const finished = mine
    .filter((run) => run.finished_at !== null)
    .sort((a, b) => Date.parse(b.finished_at ?? "") - Date.parse(a.finished_at ?? ""));
  const latest = finished[0];
  const outcome =
    latest === undefined ? "none" : latest.status === "succeeded" ? "good" : latest.status === "partial" ? "incomplete" : "failed";
  return {
    lastGood: finished.find((run) => run.status === "succeeded")?.finished_at ?? null,
    outcome,
    running: mine.some((run) => run.status === "running"),
    problem: outcome === "failed" || outcome === "incomplete" ? refreshFailure(latest.error_code) : null,
  };
}

export function shortTime(value: string): string {
  return value.slice(0, 16).replace("T", " ");
}

// ISO-8601 with an explicit offset (Z or +HH:MM). Only this shape is read, and the epoch is computed from its parts, so
// no engine-dependent Date.parse is used (Date.parse varies by engine for other shapes and for long fractions).
const ISO_WITH_OFFSET =
  /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.\d{1,9})?)?(Z|([+-])(\d{2}):(\d{2}))$/;

// A stored time as UTC, with the zone named. An offset time is converted, so a reader cannot take it for local time.
// A value that is not an ISO-8601 time with an offset is shown as unknown, never as a guess.
export function utcTime(value: string): string {
  const m = ISO_WITH_OFFSET.exec(value);
  if (m === null) return "Unknown time";
  const [year, month, day, hour, minute] = [m[1], m[2], m[3], m[4], m[5]].map(Number);
  const second = m[6] === undefined ? 0 : Number(m[6]);
  if (month < 1 || month > 12 || hour > 23 || minute > 59 || second > 59) return "Unknown time";
  const wall = Date.UTC(year, month - 1, day, hour, minute, second);
  // A day that does not exist in that month (for example the 30th of February) rolls over, so it is refused.
  if (new Date(wall).getUTCDate() !== day) return "Unknown time";
  const offsetMinutes = m[8] === undefined ? 0 : (m[8] === "-" ? -1 : 1) * (Number(m[9]) * 60 + Number(m[10]));
  const ms = wall - offsetMinutes * 60000;
  return `${new Date(ms).toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

export type Freshness = { label: string; tone: "good" | "attention" | "neutral"; note: string | null };

const STALE_NOTES: Readonly<Record<string, string>> = {
  refresh_failed: "The latest refresh failed. This is older data.",
  refresh_incomplete: "The latest refresh was incomplete and did not confirm this item.",
  not_seen: "The latest refresh did not see this item.",
};

// The label of a row's age. Without an answer from the API the freshness is unknown, never "Current".
export function freshnessOf(item: Pick<InventoryItem, "freshness" | "freshness_reason">): Freshness {
  if (item.freshness === "current") return { label: "Current", tone: "good", note: null };
  if (item.freshness === "incomplete") {
    return { label: "Incomplete", tone: "attention", note: "Seen in a refresh that did not finish completely." };
  }
  if (item.freshness === "stale") {
    const note = STALE_NOTES[item.freshness_reason ?? ""] ?? "No finished refresh confirms this item.";
    return { label: "Stale", tone: "attention", note };
  }
  return { label: "Freshness unknown", tone: "neutral", note: null };
}

// Where the row comes from. A row with a stack was read from the Terraform source. Every other row was seen in AWS.
export function evidenceOf(item: Pick<InventoryItem, "stack">): string {
  return item.stack === null ? "AWS scan" : "Terraform source";
}

// Master 7.1: an AWS observation without verified source ownership is import-only, whatever its name or tags say.
export function isImportOnly(item: Pick<InventoryItem, "stack" | "ownership_status">): boolean {
  return item.stack === null && item.ownership_status !== "managed" && item.ownership_status !== "pending";
}

// More than one resource in the group's own stack names it. The impact page has the full preview.
export function isSharedGroup(item: Pick<InventoryItem, "resource_type" | "attributes">): boolean {
  return item.resource_type === "security_group" && Number(item.attributes.used_by_count ?? "0") > 1;
}

// A name or reference that looks like an ARN or holds a 12-digit account ID is not shown.
export function safeText(value: string): string {
  return /arn:|(?<!\d)\d{12}(?!\d)/i.test(value) ? "Hidden" : value;
}

const ITEM_ID = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

export function isItemId(value: string): boolean {
  return ITEM_ID.test(value);
}

export function itemHref(slug: string, itemId: string): string {
  return `/inventory/${encodeURIComponent(itemId)}?project=${encodeURIComponent(slug)}`;
}
