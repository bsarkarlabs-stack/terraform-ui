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

// A business-rule refusal from the API: the field it names and the fixed reason the API wrote for it.
export type Refusal = { field: string; reason: string };

export type ApiFailure =
  | { kind: "not_found"; detail?: string } // 404: also used for projects the user cannot see (same answer as the API)
  | { kind: "forbidden" } // 403
  | { kind: "unauthorized" } // 401
  | { kind: "conflict"; detail?: string } // 409; detail: see failureFor
  | { kind: "invalid"; fields: Record<string, string> | null; detail?: string; refusal?: Refusal } // 400 or 422
  | { kind: "unavailable" }; // 5xx, network error or timeout

export type ApiResult<T> = { ok: true; data: T } | ({ ok: false } & ApiFailure);

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

type RequestOptions = {
  body?: unknown;
  headers?: Record<string, string>;
};

// FastAPI 422 bodies list the failing fields. Only the field names and a fixed message reach the UI.
export function fieldErrors(body: unknown): Record<string, string> | null {
  // Subnet validation answers with {"valid": false, "errors": {field: message}}. These messages are written for
  // display by the API's validation rules, so they are shown as they are.
  if (body && typeof body === "object" && "errors" in body) {
    const errors = (body as { errors: unknown }).errors;
    if (errors && typeof errors === "object" && !Array.isArray(errors)) {
      const found: Record<string, string> = {};
      for (const [field, message] of Object.entries(errors)) {
        if (typeof message === "string") found[field] = message;
      }
      return Object.keys(found).length > 0 ? found : null;
    }
  }
  if (!body || typeof body !== "object" || !("detail" in body)) return null;
  const detail = (body as { detail: unknown }).detail;
  // Business-rule refusals name one field: {"field": "...", "reason": "..."}. Only the field name is used.
  if (detail && typeof detail === "object" && !Array.isArray(detail) && "field" in detail) {
    const field = (detail as { field: unknown }).field;
    return typeof field === "string" ? { [field]: "Check this value." } : null;
  }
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

// The string detail of a body, or undefined. Only a string is kept: a list or an object is never a fixed text.
function stringDetail(body: unknown): string | undefined {
  if (!body || typeof body !== "object") return undefined;
  const detail = (body as { detail?: unknown }).detail;
  return typeof detail === "string" ? detail : undefined;
}

// A 404 or 409 with a string detail keeps that text (for example a refused inventory item, DEF-R1). It is kept only
// so the caller can match it to its own fixed copy, and only when it is a string. A page never renders it directly.
function keepDetail<T extends { kind: "not_found" | "conflict" }>(failure: T, body: unknown): T & { detail?: string } {
  const detail = stringDetail(body);
  return detail === undefined ? failure : { ...failure, detail };
}

// The single-field refusal ({"field", "reason"}) as the API wrote it. Only a string reason is kept, capped in length.
// It is shown as it is, so the form and the API give the same message (GAP-3). Other 400 texts stay hidden.
export function refusalFrom(body: unknown): Refusal | null {
  if (!body || typeof body !== "object" || !("detail" in body)) return null;
  const detail = (body as { detail: unknown }).detail;
  if (!detail || typeof detail !== "object" || Array.isArray(detail)) return null;
  const { field, reason } = detail as { field?: unknown; reason?: unknown };
  if (typeof field !== "string" || typeof reason !== "string" || reason === "") return null;
  return { field, reason: reason.slice(0, 200) };
}

export function failureFor(status: number, body: unknown): ApiFailure {
  if (status === 404) return keepDetail({ kind: "not_found" as const }, body);
  if (status === 403) return { kind: "forbidden" };
  if (status === 401) return { kind: "unauthorized" };
  if (status === 409) return keepDetail({ kind: "conflict" as const }, body);
  if (status === 400 || status === 422) {
    // A 400 with a string detail is a fixed refusal text from the API (for example a refused inventory item). It is
    // kept as `detail` only so the caller can match it to its own fixed copy. A page never renders it directly.
    const detail = status === 400 && body && typeof body === "object" ? (body as { detail?: unknown }).detail : undefined;
    if (typeof detail === "string") return { kind: "invalid", fields: null, detail };
    const refusal = refusalFrom(body);
    const fields = fieldErrors(body);
    return refusal ? { kind: "invalid", fields, refusal } : { kind: "invalid", fields };
  }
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

// A GET that returns a list and reads the total from the X-Total-Count header (paged lists). A list without that
// header is treated as unavailable, so a page never shows a wrong total.
export async function apiGetWithTotal<T>(path: string): Promise<ApiResult<{ items: T[]; total: number }>> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: "GET",
      cache: "no-store",
      headers: { accept: "application/json" },
      signal: AbortSignal.timeout(API_TIMEOUT_MS),
    });
  } catch {
    return { ok: false, kind: "unavailable" };
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    return { ok: false, ...failureFor(response.status, body) };
  }
  const header = response.headers.get("X-Total-Count");
  const total = header !== null && /^\d+$/.test(header) ? Number(header) : null;
  if (total === null) return { ok: false, kind: "unavailable" };
  try {
    const items = (await response.json()) as T[];
    return { ok: true, data: { items, total } };
  } catch {
    return { ok: false, kind: "unavailable" };
  }
}

// A GET that keeps the HTTP status of a failed answer, for the callers that decide by status (the catalog pages and the
// route check answer 403 and 404 as not found). Same transport as apiCall: API_BASE, no cache, the same 8 s timeout.
// The status is null when the API could not be reached or its answer was not JSON.
export type StatusResult<T> = { ok: true; data: T } | { ok: false; status: number | null };

export async function apiGetStatus<T>(path: string): Promise<StatusResult<T>> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: "GET",
      cache: "no-store",
      headers: { accept: "application/json" },
      signal: AbortSignal.timeout(API_TIMEOUT_MS),
    });
  } catch {
    return { ok: false, status: null };
  }
  if (!response.ok) return { ok: false, status: response.status };
  try {
    return { ok: true, data: (await response.json()) as T };
  } catch {
    return { ok: false, status: null };
  }
}

export function apiPost<T>(path: string, body: unknown, headers?: Record<string, string>): Promise<ApiResult<T>> {
  return apiCall<T>("POST", path, { body, headers });
}

export function apiPatch<T>(path: string, body: unknown): Promise<ApiResult<T>> {
  return apiCall<T>("PATCH", path, { body });
}

export function apiPut<T>(path: string, body: unknown): Promise<ApiResult<T>> {
  return apiCall<T>("PUT", path, { body });
}

// Path segments come from user input or from the URL. A value that could walk out of its prefix is refused:
// "/" and "\" (path separators), ".." and "%2e" (dot segments, which URL parsing also resolves when encoded),
// and an empty value or "." (which would address the parent list). Any other value is percent-encoded,
// so a valid slug or login is sent unchanged.
const TRAVERSAL = /[/\\]|\.\.|%2e/i;

export function segment(value: string): string {
  if (value === "" || value === "." || TRAVERSAL.test(value)) {
    throw new Error("Unsafe path segment");
  }
  return encodeURIComponent(value);
}
