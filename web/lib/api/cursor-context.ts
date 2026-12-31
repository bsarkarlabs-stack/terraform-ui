// Read-only Cursor-side context of one request (E02). Server-only. Flag cursor_context_panel. The API checks the flag
// and the project role on every call; the page only asks when the flag is on.
import type { CursorContextView } from "../../components/cursor-context-panel";
import { apiGet, segment, type ApiResult } from "./client";

export function getCursorContext(slug: string, code: string): Promise<ApiResult<CursorContextView>> {
  let path: string;
  try {
    path = `/api/v1/projects/${segment(slug)}/requests/${segment(code)}/cursor-context`;
  } catch {
    // A value that cannot be a path segment names no request: not found, with no call.
    return Promise.resolve({ ok: false, kind: "not_found" });
  }
  return apiGet<CursorContextView>(path);
}
