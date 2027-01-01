// Response types, written by hand from the API schemas (Stage C task C0-2). See docs/design/api-contract.md.
// The contract test (api-contract test, local only) compares these field names with the running API's OpenAPI.

export type ProjectRole = "viewer" | "requester" | "approver" | "auditor" | "admin";

export type ProjectOut = {
  slug: string;
  name: string;
  role: ProjectRole;
  description: string;
  policy_label: string;
};

export type MeOut = { login: string; platform_admin: boolean };

export type ProjectCreateIn = { slug: string; name: string; description?: string };

export type ProjectUpdateIn = { name?: string; description?: string; policy_label?: string };

export type TargetOut = {
  key: string;
  label: string;
  environment: string;
  region_label: string;
  status: string;
};

// The request states of the domain (RequestState in api/app/domain/request_state.py).
export type RequestState =
  | "Pending"
  | "Claimed"
  | "CodeReady"
  | "NeedsCorrection"
  | "Validated"
  | "CodeCommitted"
  | "Planning"
  | "AwaitingApproval"
  | "Applying"
  | "Verifying"
  | "Completed"
  | "Failed"
  | "Rejected"
  | (string & {}); // unknown states are shown as-is, so a state the API adds later does not break the page

export type RequestOut = {
  code: string;
  state: RequestState;
  origin: "dashboard" | "cursor" | (string & {});
  operation: "create" | "modify" | (string & {});
  resource_type: string;
  summary: string;
  target_key: string;
  created_at: string;
};

export type HistoryOut = {
  from_state: string | null;
  to_state: string;
  actor_type: string;
  actor_id: string;
  reason: string | null;
  at: string;
};

// lease_holder is the agent name that holds the active lease, or null. The lease token is never sent.
export type RequestDetailOut = RequestOut & {
  configuration: Record<string, unknown>;
  lease_holder: string | null;
  // The caller may withdraw this request now (the API's rule: permitted role, creator or admin, eligible state).
  can_withdraw: boolean;
  // The claimed workspace folder (named after the request code), or null when no claim holds it.
  workspace: string | null;
  // The last claim's branches and mode, from its stored binding. Names and commit SHAs only.
  base_branch: string | null;
  base_sha: string | null;
  feature_branch: string | null;
  workspace_mode: string | null;
  history: HistoryOut[];
};

export type RequestDiffOut = {
  code: string;
  revision: number | null;
  changed_files: string[];
  diff: string;
  truncated: boolean;
  redacted_lines: number;
  made_by: string;
};

export type CreateRequestIn = {
  target_key: string;
  operation: "create" | "modify";
  resource_type: string;
  summary: string;
  configuration?: Record<string, unknown>;
  // D.7: only for a modify request that starts from an inventory item. Absent otherwise.
  existing_item_id?: string;
};

export type AuditOut = {
  created_at: string;
  actor_id: string;
  action: string;
  outcome: string;
  target_type: string | null;
  target_id: string | null;
  detail: Record<string, unknown>;
};

// One agent session (GET /agents and GET /agents/history, developer-02, 7d96be3). session_id is the session's id, not
// a credential. session_status is the stored status (active, lost, closed). status_label is what the page shows.
export type AgentStatusLabel = "connected" | "busy" | "background_not_configured" | "disconnected" | "ended";

// Where a session came from, set by the API at registration (A9, C9-4). Only simulated_agent is labelled on the page.
export type AgentSource = "dashboard" | "cursor_manual" | "simulated_agent";

// GET /agents (developer-02, aefbef5). busy and active_request_code come from the agent's active lease; the lease
// token is never sent. last_attempt_failed is true when the agent's most recent job attempt ended with status failed.
export type AgentOut = {
  name: string;
  session_id: string;
  execution_mode: string;
  session_status: string;
  status_label: AgentStatusLabel;
  source: AgentSource;
  last_heartbeat_at: string;
  heartbeat_fresh: boolean;
  busy?: boolean;
  active_request_code?: string | null;
  last_attempt_failed?: boolean;
};

export type AwsAccountOut = { label: string; environment: string; connection_status: string; status: string };

// source_name is the linked local source name from the operator's registry, or null. Never a path.
export type RepositoryOut = {
  label: string;
  repo_ref: string;
  default_branch: string;
  status: string;
  source_name: string | null;
};

export type ConnectionsOut = { aws_accounts: AwsAccountOut[]; repositories: RepositoryOut[] };

