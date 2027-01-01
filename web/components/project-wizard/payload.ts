// Pure helpers for the wizard form. No I/O, so they are unit-tested directly. The API validates; these only shape input.
import type { CreatedProject, CustomTag, DraftPayload } from "@/lib/api/project-drafts";

// The message for a 409 from creating a project. The API's slug text is matched here and never shown as it is.
export const DRAFT_CREATED_MESSAGE = "This draft already created its project.";
export const SLUG_TAKEN_MESSAGE = "Another project already uses this short name. Choose a different one.";

export function createConflictMessage(detail: string | undefined): string {
  return detail === "A project with this slug already exists." ? SLUG_TAKEN_MESSAGE : DRAFT_CREATED_MESSAGE;
}

// Parses a comma or newline separated answer into trimmed, non-empty items (environments, admins, branches).
export function parseList(text: string): string[] {
  return text
    .split(/[,\n]/)
    .map((part) => part.trim())
    .filter((part) => part !== "");
}

// Returns a copy of the payload with one tag set. An empty value stays empty so the API reports it as missing.
export function withTag(payload: DraftPayload, tag: string, value: string): DraftPayload {
  const project = payload.project ?? {};
  return { ...payload, project: { ...project, tags: { ...(project.tags ?? {}), [tag]: value } } };
}

export function withCustomTags(payload: DraftPayload, customTags: CustomTag[]): DraftPayload {
  return { ...payload, project: { ...(payload.project ?? {}), custom_tags: customTags } };
}

// Sets one value under a section, keeping the rest of that section. Used for the simple step fields.
export function withSection<K extends keyof DraftPayload>(
  payload: DraftPayload,
  section: K,
  values: NonNullable<DraftPayload[K]>,
): DraftPayload {
  return { ...payload, [section]: { ...(payload[section] ?? {}), ...values } };
}

// Keeps only the fields the form owns, so a stale key from an older form never reaches the API.
export function normalisePayload(payload: DraftPayload): DraftPayload {
  const project = payload.project ?? {};
  return {
    project: {
      slug: project.slug ?? "",
      name: project.name ?? "",
      description: project.description ?? "",
      tags: project.tags ?? {},
      custom_tags: project.custom_tags ?? [],
    },
    git: {
      provider: payload.git?.provider ?? "",
      repository_url: payload.git?.repository_url ?? "",
      default_branch: payload.git?.default_branch ?? "",
      branches: payload.git?.branches ?? [],
      source_name: payload.git?.source_name ?? "",
    },
    cloud: { account_label: payload.cloud?.account_label ?? "", region: payload.cloud?.region ?? "" },
    environments: payload.environments ?? [],
    terraform: { directory: payload.terraform?.directory ?? ".", modules_directory: payload.terraform?.modules_directory ?? "" },
    cursor: { enable_mcp: payload.cursor?.enable_mcp ?? false },
    team: { admins: payload.team?.admins ?? [] },
    automation: { approval_required: payload.automation?.approval_required ?? true },
  };
}

// What the created-project panel says about the repository and the suggested targets. Pure, so it is unit-tested.
// Suggested targets are named here as proposals: the user adds each one on the project page.
export function createdNotice(created: CreatedProject): { warning: string | null; targetLines: string[]; unmappedNote: string | null } {
  const targetLines = created.suggested_targets.map(
    (target) => `${target.key} (${target.environment}, ${target.region_label})`,
  );
  const unmappedNote =
    created.unmapped_environments.length > 0
      ? `No target suggestion for: ${created.unmapped_environments.join(", ")}. Targets accept uat, staging and production.`
      : null;
  return { warning: created.warning, targetLines, unmappedNote };
}
