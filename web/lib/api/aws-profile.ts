// AWS profile mapping status for a project's AWS account references (flag aws_profile_status). Read only.
import { apiGet, segment, type ApiResult } from "./client";

export type AwsProfileState = "no_reference" | "not_mapped" | "file_unreadable" | "mapped";

export type AwsProfileItem = {
  label: string;
  environment: string;
  read_role_ref: string | null;
  profile_state: AwsProfileState;
};

export function getAwsProfileStatus(slug: string): Promise<ApiResult<{ accounts: AwsProfileItem[] }>> {
  return apiGet<{ accounts: AwsProfileItem[] }>(`/api/v1/projects/${segment(slug)}/aws-profile-status`);
}

export const PROFILE_STATE_TEXT: Record<AwsProfileState, string> = {
  no_reference: "No read role reference",
  not_mapped: "Not mapped on this machine",
  file_unreadable: "Profile mapping file cannot be read",
  mapped: "Mapped to a local profile (not checked against AWS)",
};
