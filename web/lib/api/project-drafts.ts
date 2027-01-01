// Create Project wizard: saved drafts (feature project_wizard). Server-only. The API decides every rule; the form
// only reads the rules it sends (mandatory tags, fixed values) so the UI cannot drift from the server.
import { apiGet, apiPost, apiPut, segment, type ApiResult } from "./client";

export type WizardStep = { step: number; title: string; validated: boolean };

export type WizardMeta = {
  steps: WizardStep[];
  mandatory_tags: string[];
  fixed_values: Record<string, string[]>;
  providers: string[];
};

export type DraftSummary = { id: string; name: string; step: number; status: string; project_slug: string | null; updated_at: string };

export type CustomTag = { key: string; value: string };

// The payload is free-form JSON on the server; this is the shape the form writes.
export type DraftPayload = {
  project?: {
    slug?: string;
    name?: string;
    description?: string;
    tags?: Record<string, string>;
    custom_tags?: CustomTag[];
  };
  git?: {
    provider?: string;
    repository_url?: string;
    default_branch?: string;
    branches?: string[];
    source_name?: string;
  };
  cloud?: { account_label?: string; region?: string };
  environments?: string[];
  terraform?: { directory?: string; modules_directory?: string };
  cursor?: { enable_mcp?: boolean };
  team?: { admins?: string[] };
  automation?: { approval_required?: boolean };
};

export type Draft = {
  id: string;
  name: string;
  step: number;
  status: string;
  project_slug: string | null;
  payload: DraftPayload;
  updated_at: string;
};

export type StepValidation = { step: number; title: string; status: "valid" | "invalid" | "not_validated"; issues: { field: string; message: string }[] };

export type DraftValidation = { ready: boolean; steps: StepValidation[] };

export function getWizardMeta(): Promise<ApiResult<WizardMeta>> {
  return apiGet<WizardMeta>("/api/v1/project-drafts/meta");
}

export function listDrafts(): Promise<ApiResult<DraftSummary[]>> {
  return apiGet<DraftSummary[]>("/api/v1/project-drafts");
}

export function getDraft(id: string): Promise<ApiResult<Draft>> {
  return apiGet<Draft>(`/api/v1/project-drafts/${segment(id)}`);
}

export function createDraft(input: { name: string; step: number; payload: DraftPayload }): Promise<ApiResult<Draft>> {
  return apiPost<Draft>("/api/v1/project-drafts", input);
}

export function saveDraft(id: string, input: { name: string; step: number; payload: DraftPayload }): Promise<ApiResult<Draft>> {
  return apiPut<Draft>(`/api/v1/project-drafts/${segment(id)}`, input);
}

export function validateDraft(id: string): Promise<ApiResult<DraftValidation>> {
  return apiPost<DraftValidation>(`/api/v1/project-drafts/${segment(id)}/validate`, {});
}

// What the create route answers. The repository is recorded only for GitHub; any other provider is reported here with
// a reason and a warning the wizard shows. Suggested targets are proposals only: nothing is created for them.
export type SuggestedTarget = { key: string; label: string; environment: string; environment_name: string; region_label: string };

export type CreatedProject = {
  slug: string;
  draft_id: string;
  repository: { status: "recorded" } | { status: "not_recorded"; reason: string };
  warning: string | null;
  suggested_targets: SuggestedTarget[];
  unmapped_environments: string[];
};

export function createProjectFromDraft(id: string): Promise<ApiResult<CreatedProject>> {
  return apiPost<CreatedProject>(`/api/v1/project-drafts/${segment(id)}/create`, {});
}
