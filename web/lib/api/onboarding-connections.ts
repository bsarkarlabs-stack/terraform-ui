// K05 disconnect of one connection reference from onboarding. Server-only. Flag onboarding_edit. The API removes only the
// reference name, writes one audit row, and checks the manage_project role on every call.
import { apiCall, segment, type ApiResult } from "./client";

export function disconnectOnboardingConnection(slug: string, kind: string, label: string): Promise<ApiResult<void>> {
  let path: string;
  try {
    path = `/api/v1/projects/${segment(slug)}/onboarding-connections/${segment(kind)}/${segment(label)}`;
  } catch {
    // A value that cannot be a path segment names no reference: not found, with no call.
    return Promise.resolve({ ok: false, kind: "not_found" });
  }
  return apiCall<void>("DELETE", path);
}
