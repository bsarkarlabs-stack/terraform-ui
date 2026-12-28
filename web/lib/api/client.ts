// Server-only HTTP client for the platform API (Stage C.1, tasks C1-1 and C1-3).
// Used only from server components and route handlers. The browser never gets the API address.
//
// Rules:
// - Every call returns a typed result. Status codes become a small set of states (see ApiFailure).
// - Raw API text (the `detail` field) is never returned to the UI, so no internal message reaches the page.
// - No cache: every server render asks the API again.
// - A timeout keeps a slow API from holding a page open.

export const API_BASE = process.env.API_BASE_URL ?? "http://127.0.0.1:8000";
export const API_TIMEOUT_MS = 8000;

export type ApiFailure =
  | { kind: "not_found" } // 404: also used for projects the user cannot see (same answer as the API)
  | { kind: "forbidden" } // 403
  | { kind: "unauthorized" } // 401
  | { kind: "conflict" } // 409
  | { kind: "invalid"; fields: Record<string, string> | null } // 400 or 422
  | { kind: "unavailable" }; // 5xx, network error or timeout

export type ApiResult<T> = { ok: true; data: T } | ({ ok: false } & ApiFailure);

type Method = "GET" | "POST" | "PATCH";

type RequestOptions = {
  body?: unknown;
  headers?: Record<string, string>;
};

// FastAPI 422 bodies list the failing fields. Only the field names and a fixed message reach the UI.
export function fieldErrors(body: unknown): Record<string, string> | null {
  if (!body || typeof body !== "object" || !("detail" in body)) return null;
  const detail = (body as { detail: unknown }).detail;
  if (!Array.isArray(detail)) return null;
  const fields: Record<string, string> = {};
  for (const item of detail) {
    if (item && typeof item === "object" && "loc" in item && Array.isArray((item as { loc: unknown }).loc)) {
      const loc = (item as { loc: unknown[] }).loc;
      const name = String(loc[loc.length - 1] ?? "form");
      fields[name] = "Check this value.";
    }
  }
  return Object.keys(fields).length > 0 ? fields : null;
}

export function failureFor(status: number, body: unknown): ApiFailure {
  if (status === 404) return { kind: "not_found" };
  if (status === 403) return { kind: "forbidden" };
  if (status === 401) return { kind: "unauthorized" };
  if (status === 409) return { kind: "conflict" };
  if (status === 400 || status === 422) return { kind: "invalid", fields: fieldErrors(body) };
  return { kind: "unavailable" };
}

export async function apiCall<T>(method: Method, path: string, options: RequestOptions = {}): Promise<ApiResult<T>> {
  const headers: Record<string, string> = { accept: "application/json", ...options.headers };
  const init: RequestInit = {
    method,
    cache: "no-store",
    headers,
    signal: AbortSignal.timeout(API_TIMEOUT_MS),
  };
  if (options.body !== undefined) {
    headers["content-type"] = "application/json";
    init.body = JSON.stringify(options.body);
  }
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, init);
  } catch {
    return { ok: false, kind: "unavailable" };
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    return { ok: false, ...failureFor(response.status, body) };
  }
  if (response.status === 204) return { ok: true, data: undefined as T };
  try {
    return { ok: true, data: (await response.json()) as T };
  } catch {
    return { ok: false, kind: "unavailable" };
  }
}

export function apiGet<T>(path: string): Promise<ApiResult<T>> {
  return apiCall<T>("GET", path);
}

export function apiPost<T>(path: string, body: unknown, headers?: Record<string, string>): Promise<ApiResult<T>> {
  return apiCall<T>("POST", path, { body, headers });
}

export function apiPatch<T>(path: string, body: unknown): Promise<ApiResult<T>> {
  return apiCall<T>("PATCH", path, { body });
}

// Path segments come from user input or from the URL. Encode each one so none can change the route.
export function segment(value: string): string {
  return encodeURIComponent(value);
}
