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

export type RequestState =
  | "Pending"
  | "Claimed"
  | "CodeReady"
  | "Validated"
  | "Failed"
  | "Released"
  | (string & {}); // the API may add states; unknown states are shown as-is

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

export type AgentOut = {
  name: string;
  execution_mode: string;
  session_status: string;
  last_heartbeat_at: string;
  heartbeat_fresh: boolean;
};

// Paged agent list. PROVISIONAL: developer-02 defines the final envelope (page and page_size, default 25, active
// sessions first). Replace these names with the real contract when it lands; do not use them before then.
export type AgentPageOut = {
  items: AgentOut[];
  page: number;
  page_size: number;
  total: number;
};

export type AwsAccountOut = { label: string; environment: string; connection_status: string; status: string };

export type RepositoryOut = { label: string; repo_ref: string; default_branch: string; status: string };

export type ConnectionsOut = { aws_accounts: AwsAccountOut[]; repositories: RepositoryOut[] };

