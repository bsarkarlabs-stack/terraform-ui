// Optional features (D-035). Server-only. Off by default, and off when the API does not answer.
// This only shows or hides a feature: the API checks the same flag on every call.
import { apiGet } from "./api/client";

export type FeatureName =
  | "secret_input"
  | "token_rotation"
  | "connection_tests"
  | "project_activation"
  | "ec2_pilot"
  | "plan_and_approval"
  | "simulated_apply"
  | "background_runs"
  | "oidc_sign_in"
  | "client_lifecycle"
  | "subnet_pilot"
  | "validation_feedback"
  | "cursor_context_panel"
  | "agent_recovery"
  | "onboarding_edit"
  | "onboarding_connections"
  | "project_wizard"
  | "workspace_mode"
  | "aws_profile_status";

export async function featureEnabled(name: FeatureName): Promise<boolean> {
  const result = await apiGet<Partial<Record<FeatureName, boolean>>>("/api/v1/features");
  return result.ok && result.data[name] === true;
}
