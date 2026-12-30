// Server-only calls for the onboarding draft (K01). Uses the shared API client; identity stays on the API.
import { apiCall, apiGet, apiPatch, segment, type ApiResult } from "../../lib/api/client";

export type OnboardingDraftOut = {
  name: string;
  description: string;
  version: number;
  updated_by: string | null;
};

export function getOnboardingDraft(slug: string): Promise<ApiResult<OnboardingDraftOut>> {
  return apiGet<OnboardingDraftOut>(`/api/v1/projects/${segment(slug)}/onboarding-draft`);
}

export function saveOnboardingDraft(
  slug: string,
  body: { name: string; description: string; version: number },
): Promise<ApiResult<OnboardingDraftOut>> {
  return apiPatch<OnboardingDraftOut>(`/api/v1/projects/${segment(slug)}/onboarding-draft`, body);
}

export function cancelOnboardingDraft(slug: string): Promise<ApiResult<void>> {
  return apiCall<void>("DELETE", `/api/v1/projects/${segment(slug)}/onboarding-draft`);
}
