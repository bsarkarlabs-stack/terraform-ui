// Server-side client for the platform API catalog. Used only from server components.
// Local phase: no login yet (D2), and the API is bound to 127.0.0.1 (or the compose network).
// This file is the only place that knows the API address.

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

export type ApiResult<T> = { ok: true; data: T } | { ok: false; status: number | null };

export const API_BASE = process.env.API_BASE_URL ?? "http://127.0.0.1:8000";

async function getJson<T>(path: string): Promise<ApiResult<T>> {
  try {
    const response = await fetch(`${API_BASE}${path}`, { cache: "no-store" });
    if (!response.ok) return { ok: false, status: response.status };
    return { ok: true, data: (await response.json()) as T };
  } catch {
    return { ok: false, status: null };
  }
}

export function fetchCatalog(): Promise<ApiResult<CatalogList>> {
  return getJson<CatalogList>("/api/v1/catalog/resources");
}

export function fetchResourceForm(resourceType: string): Promise<ApiResult<ResourceForm>> {
  return getJson<ResourceForm>(`/api/v1/catalog/resources/${encodeURIComponent(resourceType)}/form`);
}
