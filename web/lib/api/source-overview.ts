// Wizard source overview (flag project_wizard). Read only: names, branches, commits, stacks and modules. No paths.
import { apiGet, type ApiResult } from "./client";

export type SourceOverview = {
  branch: string | null;
  branches: string[];
  commits: { sha: string; subject: string; committed_at: string }[];
  last_change: { path: string; added: number | null; deleted: number | null }[];
  stacks: string[];
  modules: string[];
  discovery_errors: number;
};

export function listWizardSourceNames(): Promise<ApiResult<{ names: string[] }>> {
  return apiGet<{ names: string[] }>("/api/v1/project-drafts/source-names");
}

export function getWizardSourceOverview(sourceName: string, branch: string | null): Promise<ApiResult<SourceOverview>> {
  const query = new URLSearchParams({ source_name: sourceName });
  if (branch) query.set("branch", branch);
  return apiGet<SourceOverview>(`/api/v1/project-drafts/source-overview?${query.toString()}`);
}
