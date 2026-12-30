// Project onboarding wizard (Stage K): pure step logic. No API calls and no React here, so it can be unit tested.
// The wizard walks through create project, add members, then link to the existing target and stack pages.
// Target and stack endpoints exist (D-031); the wizard still lists work that is not finished in this screen.
import { isProjectSlug } from "./project-slug";

export const ONBOARDING_STEPS = [
  { id: "project", title: "Create project" },
  { id: "members", title: "Add members" },
  { id: "connect", title: "Connect target and stack" },
] as const;

export type OnboardingStepId = (typeof ONBOARDING_STEPS)[number]["id"];

const DEFAULT_STEP: OnboardingStepId = "project";

// An unknown or missing step falls back to the first step, so a typed URL never breaks the wizard.
export function parseStep(value: string | null | undefined): OnboardingStepId {
  const found = ONBOARDING_STEPS.find((step) => step.id === value);
  return found ? found.id : DEFAULT_STEP;
}

export function stepIndex(step: OnboardingStepId): number {
  return ONBOARDING_STEPS.findIndex((item) => item.id === step);
}

export function nextStep(step: OnboardingStepId): OnboardingStepId | null {
  return ONBOARDING_STEPS[stepIndex(step) + 1]?.id ?? null;
}

export function previousStep(step: OnboardingStepId): OnboardingStepId | null {
  const index = stepIndex(step);
  return index <= 0 ? null : ONBOARDING_STEPS[index - 1].id;
}

// Project slugs use the one portal rule (lib/project-slug.ts), the same rule the API enforces.
export { isProjectSlug };

// Adds ?project=<slug> (or &project=) to a path that may already have a query.
export function withProject(path: string, slug: string): string {
  const separator = path.includes("?") ? "&" : "?";
  return `${path}${separator}project=${encodeURIComponent(slug)}`;
}

// The wizard URL for a step. The project slug is kept in the query so a refresh keeps the place.
export function onboardingHref(step: OnboardingStepId, slug?: string | null): string {
  const base = `/onboarding?step=${step}`;
  return isProjectSlug(slug) ? withProject(base, slug) : base;
}

// Steps after the first need a project. Without one, the wizard sends the person back to the first step.
export function accessForStep(step: OnboardingStepId, slug: string | null | undefined): { ok: true } | { ok: false; redirectTo: OnboardingStepId } {
  if (step === "project") return { ok: true };
  return isProjectSlug(slug) ? { ok: true } : { ok: false, redirectTo: "project" };
}

// Which status each step shows in the indicator. A step is done when the step after it is reachable.
export type StepStatus = "done" | "current" | "todo";

export function stepStatuses(current: OnboardingStepId): { id: OnboardingStepId; title: string; status: StepStatus }[] {
  const currentIndex = stepIndex(current);
  return ONBOARDING_STEPS.map((step, index) => ({
    id: step.id,
    title: step.title,
    status: index < currentIndex ? "done" : index === currentIndex ? "current" : "todo",
  }));
}

// Only project admins may add or change members (the API checks it again on every change).
export function canManageMembers(role: string | null | undefined): boolean {
  return role === "admin";
}

// Draft save and cancel use the same project-admin rule as other onboarding writes.
export function canEditOnboardingDraft(role: string | null | undefined): boolean {
  return role === "admin";
}

export const DRAFT_NAME_REQUIRED = "Enter a name of up to 120 characters.";
export const DRAFT_DESCRIPTION_LIMIT = "Keep the description under 500 characters.";
export const DRAFT_CONFLICT = "This draft was changed by someone else. Reload and try again.";
export const DRAFT_FORBIDDEN = "Only a project admin can change the onboarding draft.";

export type OnboardingDraftFields = { name: string; description: string };

// Required inputs for a local onboarding draft. Empty or oversized values stay on the form.
export function validateOnboardingDraft(fields: OnboardingDraftFields): Record<string, string> {
  const errors: Record<string, string> = {};
  const name = fields.name.trim();
  const description = fields.description.trim();
  if (name === "" || name.length > 120) errors.name = DRAFT_NAME_REQUIRED;
  if (description.length > 500) errors.description = DRAFT_DESCRIPTION_LIMIT;
  return errors;
}

// Member list states: "error" when the API call failed, "empty" when it worked and returned no rows.
export type ListState = { kind: "ready"; count: number } | { kind: "empty" } | { kind: "error" };

export function memberListState(count: number, ok: boolean): ListState {
  if (!ok) return { kind: "error" };
  return count === 0 ? { kind: "empty" } : { kind: "ready", count };
}

// Target summary for the connect step. The API lists only targets the caller may see, so the count is exact.
export function targetSummary(count: number): { kind: "empty" } | { kind: "ready"; count: number; message: string } {
  if (count === 0) return { kind: "empty" };
  const noun = count === 1 ? "environment" : "environments";
  return { kind: "ready", count, message: `${count} ${noun} visible to you in this project.` };
}

// Work that the wizard does not finish on this screen. Shown as pending, never as completed work.
// Target and stack creation already have project endpoints (D-031); those forms live on the Environments page.
export const PENDING_INTEGRATIONS: readonly { id: string; title: string; reason: string }[] = [
  {
    id: "target-registration",
    title: "Register a target from the wizard",
    reason: "Create the target on the Environments page. This wizard does not include that form yet.",
  },
  {
    id: "stack-definition",
    title: "Define a Terraform stack in the wizard",
    reason: "Add the stack on the Environments page. This wizard does not include that form yet.",
  },
  {
    id: "connection-verification",
    title: "Verify every connection before activation",
    reason: "Connection tests and project activation are later steps. They are not done on this screen.",
  },
];
