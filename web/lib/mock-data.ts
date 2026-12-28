// MOCK DATA ONLY. Nothing here is read from AWS, Git, GitHub or Cursor.
// Each list is replaced by an API call when its backend step exists (see the architecture document, section 13).
// Account labels and IDs are placeholders. Real account IDs, ARNs and secret values never go in this file.

export const MOCK_BANNER =
  "MOCK DATA: this portal is not connected to AWS, Git, GitHub or Cursor. Nothing is deployed from here.";

export type Environment = "uat" | "staging" | "production";

export type MockProject = {
  id: string;
  name: string;
  description: string;
  sourceRepo: string; // placeholder text, not a URL
  automationRepo: string; // placeholder text
  status: "active" | "onboarding";
};

export const DEFAULT_PROJECT_ID = "sbe";

export const projects: MockProject[] = [
  {
    id: "sbe",
    name: "SBE (sample project)",
    description: "First project. Targets and environments follow the architecture document.",
    sourceRepo: "sbe-terraform-source (mock link)",
    automationRepo: "Not chosen yet (S2)",
    status: "active",
  },
  {
    id: "demo-app",
    name: "Demo app (mock)",
    description: "Second project. Used to check that data is separated by project.",
    sourceRepo: "Not connected",
    automationRepo: "Not chosen yet (S2)",
    status: "active",
  },
  {
    id: "onboarding-template",
    name: "New client template (empty)",
    description: "Empty project with no targets or requests. Shows the empty states.",
    sourceRepo: "Not connected",
    automationRepo: "Not connected",
    status: "onboarding",
  },
];

export type Target = {
  id: string;
  projectId: string;
  label: string;
  environment: Environment;
  accountLabel: string; // placeholder, never a real account ID
  region: string; // placeholder only; the real value comes from the project registry
  sourceBranch: string;
  roleStatus: "Not verified" | "Mock verified";
};

export const targets: Target[] = [
  {
    id: "unified-uat",
    projectId: "sbe",
    label: "Unified UAT (mock)",
    environment: "uat",
    accountLabel: "mock-account-uat",
    region: "mock-region",
    sourceBranch: "unified-aws",
    roleStatus: "Not verified",
  },
  {
    id: "client-staging",
    projectId: "sbe",
    label: "Client staging (mock)",
    environment: "staging",
    accountLabel: "mock-account-staging",
    region: "mock-region",
    sourceBranch: "main",
    roleStatus: "Not verified",
  },
  {
    id: "client-production",
    projectId: "sbe",
    label: "Client production (mock)",
    environment: "production",
    accountLabel: "mock-account-prod",
    region: "mock-region",
    sourceBranch: "main",
    roleStatus: "Not verified",
  },
  {
    id: "demo-uat",
    projectId: "demo-app",
    label: "Demo UAT (mock)",
    environment: "uat",
    accountLabel: "mock-account-demo",
    region: "mock-region",
    sourceBranch: "main",
    roleStatus: "Not verified",
  },
];

// Auto-apply and approval rules as the owner decided them (docs/decisions.md). Shown as policy text only.
export type EnvironmentPolicy = {
  environment: Environment;
  label: string;
  applyRule: string;
  approvalRule: string;
  stateKeyPattern: string; // placeholder pattern, not a real key
};

export const environmentPolicies: EnvironmentPolicy[] = [
  {
    environment: "uat",
    label: "UAT (unified testing)",
    applyRule: "Automatic apply after a clean plan (policy). Planned for phase M5.",
    approvalRule: "No human approval by policy.",
    stateKeyPattern: "<project>/<target>/terraform.tfstate (placeholder)",
  },
  {
    environment: "staging",
    label: "Client staging",
    applyRule: "Manual apply only after a bound approval.",
    approvalRule: "Human approval required.",
    stateKeyPattern: "<project>/<target>/terraform.tfstate (placeholder)",
  },
  {
    environment: "production",
    label: "Client production",
    applyRule: "Manual apply only after a bound approval.",
    approvalRule: "Human approval required. Approver cannot be the requester.",
    stateKeyPattern: "<project>/<target>/terraform.tfstate (placeholder)",
  },
];

export type MockVpc = {
  id: string;
  name: string;
  cidr: string;
  targetId: string;
  azs: string[];
  routeTables: string[];
  subnets: { name: string; cidr: string; az: string }[];
};

export const vpcs: MockVpc[] = [
  {
    id: "vpc-mock-01",
    name: "mock-main-vpc",
    cidr: "10.10.0.0/16",
    targetId: "unified-uat",
    azs: ["mock-az-a", "mock-az-b"],
    routeTables: ["rtb-mock-private", "rtb-mock-public"],
    subnets: [
      { name: "mock-public-a", cidr: "10.10.1.0/24", az: "mock-az-a" },
      { name: "mock-private-b", cidr: "10.10.2.0/24", az: "mock-az-b" },
    ],
  },
  {
    id: "vpc-mock-02",
    name: "mock-staging-vpc",
    cidr: "10.20.0.0/16",
    targetId: "client-staging",
    azs: ["mock-az-a", "mock-az-b"],
    routeTables: ["rtb-mock-staging"],
    subnets: [{ name: "mock-staging-a", cidr: "10.20.1.0/24", az: "mock-az-a" }],
  },
  {
    id: "vpc-mock-03",
    name: "mock-prod-vpc",
    cidr: "10.30.0.0/16",
    targetId: "client-production",
    azs: ["mock-az-a", "mock-az-b"],
    routeTables: ["rtb-mock-prod"],
    subnets: [{ name: "mock-prod-a", cidr: "10.30.1.0/24", az: "mock-az-a" }],
  },
  {
    id: "vpc-mock-04",
    name: "mock-demo-vpc",
    cidr: "10.40.0.0/16",
    targetId: "demo-uat",
    azs: ["mock-az-a", "mock-az-b"],
    routeTables: ["rtb-mock-demo"],
    subnets: [{ name: "mock-demo-a", cidr: "10.40.1.0/24", az: "mock-az-a" }],
  },
];

export type InventoryItem = {
  id: string;
  targetId: string;
  type: "vpc" | "subnet" | "security_group" | "instance";
  name: string;
  cidr: string;
  managed: "Terraform managed" | "Not managed";
};

// Inventory is mock. Real discovery needs the read-only role (phase M0 / I-2).
export const inventory: InventoryItem[] = [
  { id: "vpc-mock-01", targetId: "unified-uat", type: "vpc", name: "mock-main-vpc", cidr: "10.10.0.0/16", managed: "Terraform managed" },
  { id: "subnet-mock-public-a", targetId: "unified-uat", type: "subnet", name: "mock-public-a", cidr: "10.10.1.0/24", managed: "Terraform managed" },
  { id: "subnet-mock-private-b", targetId: "unified-uat", type: "subnet", name: "mock-private-b", cidr: "10.10.2.0/24", managed: "Terraform managed" },
  { id: "sg-mock-web", targetId: "unified-uat", type: "security_group", name: "mock-web-sg", cidr: "port 443 from 10.10.0.0/16", managed: "Not managed" },
  { id: "i-mock-bastion", targetId: "unified-uat", type: "instance", name: "mock-bastion", cidr: "10.10.1.25", managed: "Not managed" },
  { id: "vpc-mock-02", targetId: "client-staging", type: "vpc", name: "mock-staging-vpc", cidr: "10.20.0.0/16", managed: "Terraform managed" },
  { id: "vpc-mock-03", targetId: "client-production", type: "vpc", name: "mock-prod-vpc", cidr: "10.30.0.0/16", managed: "Terraform managed" },
  { id: "vpc-mock-04", targetId: "demo-uat", type: "vpc", name: "mock-demo-vpc", cidr: "10.40.0.0/16", managed: "Not managed" },
];

export const REQUEST_STATES = [
  "Pending",
  "Claimed",
  "CodeReady",
  "NeedsCorrection",
  "Validated",
  "AwaitingApproval",
  "Applying",
  "Completed",
  "Failed",
  "Rejected",
] as const;

export type RequestState = (typeof REQUEST_STATES)[number];

export type MockSubnetInput = {
  vpcId: string;
  subnetName: string;
  cidr: string;
  az: string;
  routeTableId: string;
};

export type MockCheck = { name: string; result: "pass" | "fail"; detail: string };

export type MockPlan = {
  add: number;
  change: number;
  destroy: number;
  resources: string[];
  commit: string; // mock commit reference
};

export type MockRequest = {
  id: string;
  projectId: string;
  kind: "subnet";
  targetId: string;
  state: RequestState;
  requestedBy: string;
  createdAt: string;
  summary: string;
  note?: string;
  input: MockSubnetInput;
  checks?: MockCheck[];
  plan?: MockPlan;
};

export const requests: MockRequest[] = [
  {
    id: "req-0001",
    projectId: "sbe",
    kind: "subnet",
    targetId: "unified-uat",
    state: "Pending",
    requestedBy: "owner (mock)",
    createdAt: "2026-12-28 09:10",
    summary: "Private subnet 10.10.3.0/24 in mock-main-vpc",
    input: { vpcId: "vpc-mock-01", subnetName: "pt-test-private-a", cidr: "10.10.3.0/24", az: "mock-az-a", routeTableId: "rtb-mock-private" },
  },
  {
    id: "req-0002",
    projectId: "sbe",
    kind: "subnet",
    targetId: "unified-uat",
    state: "NeedsCorrection",
    requestedBy: "owner (mock)",
    createdAt: "2026-12-28 08:40",
    summary: "Private subnet 10.10.2.128/25 in mock-main-vpc",
    note: "Mock validation: CIDR overlaps existing subnet mock-private-b (10.10.2.0/24).",
    input: { vpcId: "vpc-mock-01", subnetName: "pt-test-private-b", cidr: "10.10.2.128/25", az: "mock-az-b", routeTableId: "rtb-mock-private" },
    checks: [
      { name: "CIDR inside VPC", result: "pass", detail: "10.10.2.128/25 is inside 10.10.0.0/16" },
      { name: "No overlap", result: "fail", detail: "Overlaps mock-private-b (10.10.2.0/24)" },
    ],
  },
  {
    id: "req-0003",
    projectId: "sbe",
    kind: "subnet",
    targetId: "unified-uat",
    state: "Completed",
    requestedBy: "owner (mock)",
    createdAt: "2026-12-27 16:05",
    summary: "Private subnet 10.10.4.0/24 in mock-main-vpc",
    note: "Mock history entry. No real change was made.",
    input: { vpcId: "vpc-mock-01", subnetName: "pt-test-private-c", cidr: "10.10.4.0/24", az: "mock-az-a", routeTableId: "rtb-mock-private" },
    checks: [
      { name: "CIDR inside VPC", result: "pass", detail: "10.10.4.0/24 is inside 10.10.0.0/16" },
      { name: "No overlap", result: "pass", detail: "No overlap with existing subnets" },
      { name: "Format and validate", result: "pass", detail: "Mock result" },
    ],
    plan: {
      add: 1,
      change: 0,
      destroy: 0,
      resources: ["aws_subnet.sample (create)"],
      commit: "mock-commit-0003",
    },
  },
  {
    id: "req-0004",
    projectId: "sbe",
    kind: "subnet",
    targetId: "client-staging",
    state: "AwaitingApproval",
    requestedBy: "requester (mock)",
    createdAt: "2026-12-28 10:25",
    summary: "Private subnet 10.20.2.0/24 in mock-staging-vpc",
    note: "Mock plan is ready. Waiting for a human approver (staging policy).",
    input: { vpcId: "vpc-mock-02", subnetName: "pt-stg-private-a", cidr: "10.20.2.0/24", az: "mock-az-a", routeTableId: "rtb-mock-staging" },
    checks: [
      { name: "CIDR inside VPC", result: "pass", detail: "10.20.2.0/24 is inside 10.20.0.0/16" },
      { name: "No overlap", result: "pass", detail: "No overlap with existing subnets" },
      { name: "Format and validate", result: "pass", detail: "Mock result" },
    ],
    plan: {
      add: 1,
      change: 0,
      destroy: 0,
      resources: ["aws_subnet.sample (create)"],
      commit: "mock-commit-0004",
    },
  },
  {
    id: "req-0005",
    projectId: "sbe",
    kind: "subnet",
    targetId: "client-production",
    state: "Rejected",
    requestedBy: "requester (mock)",
    createdAt: "2026-12-26 11:00",
    summary: "Private subnet 10.30.2.0/24 in mock-prod-vpc",
    note: "Mock: rejected by an approver. No apply was run.",
    input: { vpcId: "vpc-mock-03", subnetName: "pt-prod-private-a", cidr: "10.30.2.0/24", az: "mock-az-a", routeTableId: "rtb-mock-prod" },
    plan: {
      add: 1,
      change: 0,
      destroy: 0,
      resources: ["aws_subnet.sample (create)"],
      commit: "mock-commit-0005",
    },
  },
  {
    id: "req-0006",
    projectId: "sbe",
    kind: "subnet",
    targetId: "unified-uat",
    state: "Failed",
    requestedBy: "owner (mock)",
    createdAt: "2026-12-25 15:40",
    summary: "Private subnet 10.10.5.0/24 in mock-main-vpc",
    note: "Mock apply error: availability zone not available in the mock account. Nothing was changed.",
    input: { vpcId: "vpc-mock-01", subnetName: "pt-test-private-d", cidr: "10.10.5.0/24", az: "mock-az-b", routeTableId: "rtb-mock-private" },
    checks: [
      { name: "CIDR inside VPC", result: "pass", detail: "10.10.5.0/24 is inside 10.10.0.0/16" },
      { name: "No overlap", result: "pass", detail: "No overlap" },
      { name: "Format and validate", result: "pass", detail: "Mock result" },
    ],
    plan: {
      add: 1,
      change: 0,
      destroy: 0,
      resources: ["aws_subnet.sample (create)"],
      commit: "mock-commit-0006",
    },
  },
  {
    id: "req-0007",
    projectId: "demo-app",
    kind: "subnet",
    targetId: "demo-uat",
    state: "Validated",
    requestedBy: "owner (mock)",
    createdAt: "2026-12-28 07:55",
    summary: "Private subnet 10.40.2.0/24 in mock-demo-vpc",
    input: { vpcId: "vpc-mock-04", subnetName: "demo-private-a", cidr: "10.40.2.0/24", az: "mock-az-a", routeTableId: "rtb-mock-demo" },
    checks: [
      { name: "CIDR inside VPC", result: "pass", detail: "10.40.2.0/24 is inside 10.40.0.0/16" },
      { name: "No overlap", result: "pass", detail: "No overlap" },
    ],
  },
];

export type MockRun = {
  id: string;
  requestId: string;
  step: "plan" | "apply";
  state: "Succeeded" | "Failed" | "Waiting for approval" | "Not started";
  startedAt: string;
  note: string;
};

// GitHub Actions is not connected, so every run below is mock history.
export const runs: MockRun[] = [
  { id: "run-0001", requestId: "req-0003", step: "plan", state: "Succeeded", startedAt: "2026-12-27 16:10", note: "Mock: 1 to add." },
  { id: "run-0002", requestId: "req-0003", step: "apply", state: "Succeeded", startedAt: "2026-12-27 16:20", note: "Mock: verification passed." },
  { id: "run-0003", requestId: "req-0004", step: "plan", state: "Succeeded", startedAt: "2026-12-28 10:40", note: "Mock: 1 to add. Waiting for approval." },
  { id: "run-0004", requestId: "req-0005", step: "plan", state: "Succeeded", startedAt: "2026-12-26 11:20", note: "Mock: plan rejected by approver." },
  { id: "run-0005", requestId: "req-0006", step: "apply", state: "Failed", startedAt: "2026-12-25 15:55", note: "Mock: AZ not available. No change." },
];

export type MockSecretRef = {
  name: string;
  projectId: string;
  store: "AWS Secrets Manager (planned)" | "Local environment (this laptop)";
  usedBy: string;
  status: "Reference only" | "Rotation due";
};

// References only. Values are never stored or shown in the portal.
export const secretRefs: MockSecretRef[] = [
  { name: "sbe/source/git (example)", projectId: "sbe", store: "AWS Secrets Manager (planned)", usedBy: "Backend commit identity (Q-D)", status: "Reference only" },
  { name: "sbe/automation/github-app (example)", projectId: "sbe", store: "AWS Secrets Manager (planned)", usedBy: "GitHub Actions dispatch (M4)", status: "Reference only" },
  { name: "sbe/uat/db-password (example)", projectId: "sbe", store: "AWS Secrets Manager (planned)", usedBy: "Future database stack", status: "Rotation due" },
  { name: "SBE_MCP_TOKEN", projectId: "sbe", store: "Local environment (this laptop)", usedBy: "Cursor MCP connection", status: "Reference only" },
];

export type MockRole = "viewer" | "requester" | "approver" | "admin";

export const ROLES: MockRole[] = ["viewer", "requester", "approver", "admin"];

export type MockUser = {
  id: string;
  displayName: string;
  identity: string;
  roles: Partial<Record<string, MockRole[]>>; // keyed by project id
};

export const users: MockUser[] = [
  {
    id: "u-owner",
    displayName: "Owner (test phase)",
    identity: "Owner GitHub account (local test identity, D2)",
    roles: { sbe: ["admin"], "demo-app": ["admin"] },
  },
  {
    id: "u-requester",
    displayName: "Example requester (mock)",
    identity: "Not created yet. Per-person accounts come later.",
    roles: { sbe: ["requester"] },
  },
  {
    id: "u-approver",
    displayName: "Example approver (mock)",
    identity: "Not created yet. Per-person accounts come later.",
    roles: { sbe: ["approver"] },
  },
];

// Planned permissions. Nothing enforces them yet (D2 is not built).
export const PERMISSIONS: { name: string; allowed: MockRole[] }[] = [
  { name: "View catalog and inventory", allowed: ["viewer", "requester", "approver", "admin"] },
  { name: "Create a change request", allowed: ["requester", "admin"] },
  { name: "Review a diff and plan", allowed: ["approver", "admin"] },
  { name: "Approve or reject a plan", allowed: ["approver", "admin"] },
  { name: "Manage projects and targets", allowed: ["admin"] },
  { name: "Manage users and roles", allowed: ["admin"] },
  { name: "Read audit events", allowed: ["approver", "admin"] },
];

export type MockAuditEvent = {
  at: string;
  actor: string;
  action: string;
  projectId: string;
  subject: string;
  outcome: "ok" | "refused";
};

export const auditEvents: MockAuditEvent[] = [
  { at: "2026-12-28 10:40", actor: "system (mock)", action: "plan.completed", projectId: "sbe", subject: "req-0004", outcome: "ok" },
  { at: "2026-12-28 10:25", actor: "requester (mock)", action: "request.created", projectId: "sbe", subject: "req-0004", outcome: "ok" },
  { at: "2026-12-28 09:10", actor: "owner (mock)", action: "request.created", projectId: "sbe", subject: "req-0001", outcome: "ok" },
  { at: "2026-12-28 08:40", actor: "cursor-owner (mock)", action: "check.failed", projectId: "sbe", subject: "req-0002", outcome: "ok" },
  { at: "2026-12-27 16:20", actor: "system (mock)", action: "apply.completed", projectId: "sbe", subject: "req-0003", outcome: "ok" },
  { at: "2026-12-26 11:00", actor: "approver (mock)", action: "plan.rejected", projectId: "sbe", subject: "req-0005", outcome: "ok" },
  { at: "2026-12-25 15:55", actor: "system (mock)", action: "apply.failed", projectId: "sbe", subject: "req-0006", outcome: "ok" },
  { at: "2026-12-28 07:55", actor: "owner (mock)", action: "request.validated", projectId: "demo-app", subject: "req-0007", outcome: "ok" },
  { at: "2026-12-28 07:30", actor: "unknown agent (mock)", action: "claim.refused", projectId: "sbe", subject: "req-0202", outcome: "refused" },
];

// Connection status for each integration. "Live check" means the page checks the API itself.
export const integrationCatalog = [
  { id: "mcp", name: "Cursor MCP server (sbe-infrastructure)", status: "Live check", note: "Reachable from the API. Requires the bearer token." },
  { id: "git", name: "Source repository (Git)", status: "Not connected", note: "Local clone only. The platform does not push to GitHub from here yet." },
  { id: "gha", name: "GitHub Actions (plan and apply)", status: "Not connected", note: "Planned for phase M4. No workflow files exist yet." },
  { id: "aws", name: "AWS read-only discovery", status: "Not connected", note: "Needs the read-only role first (phase M0, I-2)." },
  { id: "auth", name: "Portal sign-in", status: "Not configured", note: "Test phase uses a local identity (D2). No login yet." },
] as const;

export const integrations = integrationCatalog;
