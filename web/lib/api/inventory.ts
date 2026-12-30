// Inventory, discovery runs and selectors (phase 02d, D.10). Server-only: the browser never calls the API directly.
// The API checks membership, scope and the status rules. This file only calls it and types the answer.
import { apiGet, apiPost, segment, type ApiResult } from "./client";

export type InventoryItem = {
  id: string;
  target: string;
  account_ref: string;
  region: string;
  stack: string | null;
  terraform_address: string | null;
  resource_type: string;
  identifier: string;
  name: string | null;
  source_status: string;
  // The effective statuses (DEF-10 gate). A reason is set only when the stored status was not verified.
  deployment_status: string;
  deployment_reason?: string | null;
  ownership_status: string;
  ownership_reason?: string | null;
  attributes: Record<string, string>;
  observed_run_id: string;
  observed_at: string;
  source_revision?: string | null;
  // How the row relates to its target's latest finished refresh (D04): current, incomplete or stale.
  freshness?: string;
  freshness_reason?: string | null;
};

// What a change to one item would also touch, as far as the platform knows (D04). Never a claim that nothing else is
// affected: discovery does not read which AWS resources use an item.
export type ImpactRequest = { code: string; operation: string; resource_type: string; state: string; target: string };
export type ItemImpact = {
  item_id: string;
  sharing: string;
  attachments: string;
  declared_users: string[];
  // False when the users were not read. Then declared_users is empty, which does not mean nothing uses the item.
  declared_users_read: boolean;
  declared_user_count: number | null;
  other_targets: string[];
  open_requests: ImpactRequest[];
  open_request_count: number;
};

export type ImportEligibility = { item_id: string; status: string; reason: string | null; message: string | null };

export type DiscoveryRun = {
  id: string;
  kind: string;
  target: string;
  status: string;
  error_code: string | null;
  item_count: number;
  started_at: string;
  finished_at: string | null;
};

export type SelectorOption = {
  id: string;
  value: string;
  label: string;
  ownership_status: string;
};

export type SelectorPage = { kind: string; target: string; options: SelectorOption[] };

// The query the page sends. Empty strings mean "all". inventoryQuery() in lib/inventory-view.ts builds it.
export type InventoryQuery = Record<string, string>;

export function listInventory(slug: string, query: InventoryQuery): Promise<ApiResult<{ items: InventoryItem[] }>> {
  return apiGet<{ items: InventoryItem[] }>(`/api/v1/projects/${segment(slug)}/inventory${toQueryString(query)}`);
}

export function getInventoryItem(slug: string, itemId: string): Promise<ApiResult<InventoryItem>> {
  return apiGet<InventoryItem>(`/api/v1/projects/${segment(slug)}/inventory/${segment(itemId)}`);
}

export function getItemImpact(slug: string, itemId: string): Promise<ApiResult<ItemImpact>> {
  return apiGet<ItemImpact>(`/api/v1/projects/${segment(slug)}/inventory/${segment(itemId)}/impact`);
}

export function getImportEligibility(slug: string, itemId: string): Promise<ApiResult<ImportEligibility>> {
  return apiGet<ImportEligibility>(`/api/v1/projects/${segment(slug)}/inventory/${segment(itemId)}/import-eligibility`);
}

export function listDiscoveryRuns(slug: string): Promise<ApiResult<{ runs: DiscoveryRun[] }>> {
  return apiGet<{ runs: DiscoveryRun[] }>(`/api/v1/projects/${segment(slug)}/discovery/runs`);
}

// Starts a discovery run for one target (D.10-2). The API answers 202 for a new run and 200 for a replay of the same
// Idempotency-Key, so both are a success here. The caller creates one key per attempt.
export function startDiscoveryRun(
  slug: string,
  targetKey: string,
  idempotencyKey: string,
): Promise<ApiResult<DiscoveryRun>> {
  return apiPost<DiscoveryRun>(
    `/api/v1/projects/${segment(slug)}/discovery/runs`,
    { target: targetKey },
    { "Idempotency-Key": idempotencyKey },
  );
}

export function listSelector(slug: string, targetKey: string, kind: string): Promise<ApiResult<SelectorPage>> {
  return apiGet<SelectorPage>(
    `/api/v1/projects/${segment(slug)}/targets/${segment(targetKey)}/selectors/${segment(kind)}`,
  );
}

function toQueryString(query: InventoryQuery): string {
  const parts = Object.entries(query)
    .filter(([, value]) => value !== "")
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(value)}`);
  return parts.length > 0 ? `?${parts.join("&")}` : "";
}
