// K04 project activation and routing preview. Server-only. Flag project_activation (off means 404 on the API).
// The API checks the flag, the project admin role and every named target. These helpers only shape what the page shows.
import { apiGet, apiPost, segment, type ApiResult } from "./api/client";

export type RouteStatus = "routable" | "blocked";

export type ActivationRoute = {
  target_key: string;
  target_label: string;
  environment: string;
  stack_source_dir: string | null;
  state_key_ref: string | null;
  repository_label: string | null;
  status: RouteStatus;
  reason: string | null;
};

export type ActivationChange = {
  code: string;
  state: string;
  target_key: string;
  stack_source_dir: string | null;
  status: RouteStatus;
  reason: string | null;
};

export type ActivationPreview = {
  project_slug: string;
  digest: string;
  routes: ActivationRoute[];
  changes: ActivationChange[];
  changes_total: number;
  eligible_target_keys: string[];
  active_target_keys: string[];
  stale_activation: boolean;
};

export type ActivationResult = {
  project_slug: string;
  digest: string;
  activated_target_keys: string[];
};

export function getActivationPreview(slug: string): Promise<ApiResult<ActivationPreview>> {
  return apiGet<ActivationPreview>(`/api/v1/projects/${segment(slug)}/activation/preview`);
}

export function activateTargets(
  slug: string,
  body: { preview_digest: string; target_keys: string[] },
): Promise<ApiResult<ActivationResult>> {
  return apiPost<ActivationResult>(`/api/v1/projects/${segment(slug)}/activation`, body);
}

// A selection may activate only when it is not empty and every chosen target is routable under the reviewed preview.
export function canActivateKeys(eligible: readonly string[], selected: readonly string[]): boolean {
  if (selected.length === 0) return false;
  const routable = new Set(eligible);
  return selected.every((key) => routable.has(key));
}

export function routeSummary(route: ActivationRoute): string {
  if (route.stack_source_dir === null) return "No stack mapped";
  const repo = route.repository_label ? `, repository ${route.repository_label}` : "";
  return `${route.stack_source_dir}${repo}`;
}

export function changeSummary(change: ActivationChange): string {
  return change.stack_source_dir === null ? "No stack selected" : change.stack_source_dir;
}

export function activationStatusText(preview: ActivationPreview): string {
  if (preview.active_target_keys.length > 0 && !preview.stale_activation) {
    return `Activated under this routing: ${preview.active_target_keys.join(", ")}.`;
  }
  if (preview.stale_activation) {
    return "The routing changed since the last activation. Review the preview and activate again.";
  }
  return "Not activated. Select routable targets below after you have reviewed the routing.";
}

// Fixed copy for the refusals the API can answer. The API's own reason text is shown per target where it names one.
export function refusalText(code: string | null | undefined): string {
  if (code === "stale_preview") return "The routing changed since you reviewed it. Review the preview again.";
  if (code === "not_eligible") return "A selected target is not routable. Review the reasons in the routing preview.";
  if (code === "unknown_target") return "A selected target is not in this project.";
  return "The activation could not be saved. Try again in a moment.";
}
