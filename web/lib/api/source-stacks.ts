// Detected Terraform stacks in the configured source, for the Environments mapping form (read-only, D-031).
// Server-only. The API never returns the source path; it returns the relative stack folders, what each is mapped to,
// and guidance on the supported layouts when none is found or the source cannot be read.
import { apiGet, segment, type ApiResult } from "./client";

export type DetectedStack = {
  source_dir: string;
  label: string;
  mapped_to: string[];
};

export type GuidanceLayout = { name: string; example: string };

export type SourceGuidance = {
  reason: string;
  layouts: GuidanceLayout[];
  steps: string[];
};

export type SourceStacks = {
  configured: boolean;
  stacks: DetectedStack[];
  guidance: SourceGuidance | null;
};

export function getSourceStacks(slug: string): Promise<ApiResult<SourceStacks>> {
  return apiGet<SourceStacks>(`/api/v1/projects/${segment(slug)}/source-stacks`);
}
