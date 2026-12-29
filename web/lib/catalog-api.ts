// Server-side client for the platform API catalog. Used only from server components, server actions and the proxy.
// Local phase: no login yet (D2), and the API is bound to 127.0.0.1 (or the compose network).
// The transport is the same as api/client.ts (API_BASE, no cache) with its own timeout: an AbortController that stops
// the request after CATALOG_TIMEOUT_MS (10 s, web security review, low item 2). The result keeps the HTTP status,
// because the catalog pages and the proxy answer 403 and 404 as not found.
// A 5xx answer's body is written to the server log only (web security review, low item 3); the page gets a status.

import { API_BASE, segment, type StatusResult } from "./api/client";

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

// The catalog timeout. A slow API must not hold a page or the proxy open past this time.
export const CATALOG_TIMEOUT_MS = 10_000;

// A GET with an AbortController timeout. Returns the status for a failed answer, and null when the API cannot be
// reached in time or its answer is not JSON. The raw body of a 5xx answer goes to the server log, not to the caller.
export async function getCatalog<T>(path: string, timeoutMs: number = CATALOG_TIMEOUT_MS): Promise<ApiResult<T>> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      method: "GET",
      cache: "no-store",
      headers: { accept: "application/json" },
      signal: controller.signal,
    });
    if (!response.ok) {
      if (response.status >= 500) {
        const raw = await response.text().catch(() => "");
        console.error(`[catalog-api] GET ${path} answered ${response.status}: ${raw.slice(0, 500)}`);
      }
      return { ok: false, status: response.status };
    }
    return { ok: true, data: (await response.json()) as T };
  } catch {
    if (controller.signal.aborted) console.error(`[catalog-api] GET ${path} timed out after ${timeoutMs} ms`);
    return { ok: false, status: null };
  } finally {
    clearTimeout(timer);
  }
}

export function fetchCatalog(): Promise<ApiResult<CatalogList>> {
  return getCatalog<CatalogList>("/api/v1/catalog/resources");
}

export function fetchResourceForm(resourceType: string): Promise<ApiResult<ResourceForm>> {
  return getCatalog<ResourceForm>(`/api/v1/catalog/resources/${segment(resourceType)}/form`);
}
