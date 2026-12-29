// Server-side client for the platform API catalog. Used only from server components, server actions and the proxy.
// Local phase: no login yet (D2), and the API is bound to 127.0.0.1 (or the compose network).
// The transport (API_BASE, no cache, the 8 s timeout) is the shared one in api/client.ts (review item 11). The result
// keeps the HTTP status, because the catalog pages and the proxy answer 403 and 404 as not found.

import { apiGetStatus, segment, type StatusResult } from "./api/client";

export type CatalogState = "discovered" | "enabled" | "blocked";

export type CatalogItem = {
  resource_type: string;
  state: CatalogState;
  description: string;
  required: string[];
  argument_count: number;
  nested_block_count: number;
};

export type CatalogList = { provider_version: string; items: CatalogItem[] };

export type FormField = {
  name: string;
  kind: "text" | "number" | "bool";
  required: boolean;
  description: string;
};

export type ResourceForm = {
  resource_type: string;
  provider_version: string;
  fields: FormField[];
  unsupported_required: string[];
};

export type ApiResult<T> = StatusResult<T>;

export function fetchCatalog(): Promise<ApiResult<CatalogList>> {
  return apiGetStatus<CatalogList>("/api/v1/catalog/resources");
}

export function fetchResourceForm(resourceType: string): Promise<ApiResult<ResourceForm>> {
  return apiGetStatus<ResourceForm>(`/api/v1/catalog/resources/${segment(resourceType)}/form`);
}
