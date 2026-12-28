// MOCK DATA ONLY. Nothing here is read from AWS, Git, GitHub or Cursor.
// Replace with API calls when the backend exists (phase M1 live discovery).

export const MOCK_BANNER =
  "MOCK DATA: this dashboard is not connected to AWS, Git, GitHub or Cursor. Nothing is deployed from here.";

export type Environment = "uat" | "staging" | "production";

export type Target = {
  id: string;
  label: string;
  environment: Environment;
  region: string; // placeholder only; real value comes from the project registry
};

export const project = {
  id: "sbe",
  name: "SBE (sample project)",
};

export const targets: Target[] = [
  { id: "unified-uat", label: "Unified UAT (mock)", environment: "uat", region: "mock-region" },
  { id: "client-staging", label: "Client staging (mock)", environment: "staging", region: "mock-region" },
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

export type MockRequest = {
  id: string;
  kind: "subnet";
  targetId: string;
  state: RequestState;
  createdAt: string;
  summary: string;
  note?: string;
  input: MockSubnetInput;
};

export const requests: MockRequest[] = [
  {
    id: "req-0001",
    kind: "subnet",
    targetId: "unified-uat",
    state: "Pending",
    createdAt: "2026-12-28 09:10",
    summary: "Private subnet 10.10.3.0/24 in mock-main-vpc",
    input: { vpcId: "vpc-mock-01", subnetName: "pt-test-private-a", cidr: "10.10.3.0/24", az: "mock-az-a", routeTableId: "rtb-mock-private" },
  },
  {
    id: "req-0002",
    kind: "subnet",
    targetId: "unified-uat",
    state: "NeedsCorrection",
    createdAt: "2026-12-28 08:40",
    summary: "Private subnet 10.10.2.128/25 in mock-main-vpc",
    note: "Mock validation: CIDR overlaps existing subnet mock-private-b (10.10.2.0/24).",
    input: { vpcId: "vpc-mock-01", subnetName: "pt-test-private-b", cidr: "10.10.2.128/25", az: "mock-az-b", routeTableId: "rtb-mock-private" },
  },
  {
    id: "req-0003",
    kind: "subnet",
    targetId: "unified-uat",
    state: "Completed",
    createdAt: "2026-12-27 16:05",
    summary: "Private subnet 10.10.4.0/24 in mock-main-vpc",
    note: "Mock history entry. No real change was made.",
    input: { vpcId: "vpc-mock-01", subnetName: "pt-test-private-c", cidr: "10.10.4.0/24", az: "mock-az-a", routeTableId: "rtb-mock-private" },
  },
];

export const integrations = [
  { name: "Source repository (GitHub)", status: "Not connected", note: "Repo created; no code pushed by the platform yet." },
  { name: "GitHub Actions (plan and apply)", status: "Not connected", note: "Workflows not created yet (phase M4)." },
  { name: "AWS read-only discovery", status: "Mock only", note: "Owner must create the read-only role first (phase M0)." },
  { name: "Cursor MCP server", status: "Not configured", note: "Phase M2. Token will come from an environment variable." },
  { name: "Portal sign-in", status: "Not configured", note: "Login method is an open decision." },
] as const;
