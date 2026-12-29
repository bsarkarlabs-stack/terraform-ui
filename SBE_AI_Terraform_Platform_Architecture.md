# SBE AI Terraform Management Platform

**Architecture and phased implementation plan**  
**Version:** 1.0 | **Date:** 28 December 2026 | **Status:** Proposed design

> **Primary decision:** Build the dashboard first. Connect the existing Cursor IDE through a private MCP server in the first working POC. Use GitHub Actions, not Jenkins, for Terraform execution. Support SBE first; make integrations project-configurable so a future company can have its own repository, AWS account, workflow, state and credentials.

This document is a software architecture proposal, not an infrastructure deployment or a claim that the portal is already connected. The existing SBE Terraform code and state remain unchanged.

## 1. Objectives and scope

### Objectives

- Give authorized users a browser-based, form-driven way to create, modify, import and inspect AWS infrastructure.
- Dynamically populate AWS resource choices such as AMIs, instance types, VPCs, subnets, AZs, security groups, ports, IAM instance profiles, KMS keys, volumes and secret references.
- Allow users to select an existing resource, create a new resource, or request a modification of an existing resource where applicable.
- Use the existing Cursor IDE coding agent to analyze the actual repository and generate complete Terraform changes, including new stacks when necessary.
- Validate proposed code and generate a real Terraform plan before authorized deployment.
- Automatically trigger GitHub Actions after controlled Git changes; record results in the portal.
- Keep Unified AWS testing and SBE client deployments isolated.
- Reuse the same platform for future clients through configuration, without having to rewrite the portal or copy SBE credentials/state.

### Not required initially

- A new proprietary AI engine, direct OpenAI API integration, or Jenkins infrastructure.
- A visually identical AWS Console clone.
- Full automation for every AWS service on day one.
- Migration of existing Terraform state or renaming existing SBE resources.
- Automatic unapproved production deployment or destructive operations.

## 2. Architecture decisions

| Decision | Choice and rationale |
|---|---|
| UI | Next.js + TypeScript; reusable schema-driven forms and dedicated project views |
| API | Python FastAPI; request validation, inventory, state machine, authorization and orchestration |
| Database | PostgreSQL; project configuration, inventory metadata, requests, leases, audit records and execution references |
| AI phase 1 | Existing Cursor IDE + private FastMCP server; operator initiates the agent in Cursor |
| AI phase 2 | Cursor Headless CLI or SDK, after checking supported authentication, plan limits and cost; portal triggers background processing |
| CI/CD | GitHub Actions only; no Jenkins |
| AWS discovery | Boto3 using scoped temporary IAM credentials; read-only discovery role |
| AWS deploy | GitHub Actions OIDC with separate plan/apply roles and explicit account/environment routing |
| Git | Existing repository is initially retained if required; decide whether to migrate Terraform source to GitHub or use a separate GitHub automation repository |
| Terraform | Existing independent root stacks and pinned tested provider versions; existing S3 state and native locking retained |
| Multi-client | Project registry and tenant isolation now; new-client onboarding and reusable versioned templates later |
| Secrets | Store references, never raw secret values in form payloads, AI prompts, Git or ordinary logs |
| Approval | Portal-independent policy enforcement; GitHub environment protection where supported by the repository plan |

**Important:** MCP is a tool interface, not a model or an agent scheduler. The Cursor IDE operator must initiate processing in phase 1. A fully unattended form submission requires the background CLI/SDK in phase 2. Cursor subscription limits and token-based SDK charges may apply; no separate OpenAI API is needed for the initial IDE workflow.

## 3. System context and platform architecture

```mermaid
flowchart TB
  U["Authorized infrastructure user"] --> UI["Next.js dashboard and configuration forms"]
  A["DevOps approver"] --> UI
  UI -->|Authenticated HTTPS| API["FastAPI control plane"]
  API --> DB[("PostgreSQL: projects, requests, audit")]
  API --> CAT["Resource catalog and schema resolver"]
  API --> DISC["AWS discovery adapter"]
  DISC -->|Read-only temporary credentials| AWS1["Unified AWS account"]
  DISC -->|Read-only temporary credentials| AWS2["SBE AWS account"]
  API --> QUEUE["Request queue and lease manager"]
  QUEUE --> MCP["Private MCP server"]
  CUR["Cursor IDE agent: phase 1"] <-->|MCP tools| MCP
  BG["Cursor CLI / SDK worker: phase 2"] -.->|MCP tools| MCP
  CUR --> WORK["Isolated Terraform code workspace"]
  BG -.-> WORK
  WORK --> V["Independent code validation and policy engine"]
  V --> GIT["Authorized Terraform source repository"]
  V --> API
  API -->|Dispatch approved workflow| GH["GitHub Actions"]
  GIT -->|Checkout exact source revision| GH
  GH -->|OIDC plan/apply IAM roles| AWS1
  GH -->|OIDC plan/apply IAM roles| AWS2
  GH --> STATE[("Existing account-specific S3 states")]
  GH -->|Run status and sanitized plan results| API
  API --> SEC["Credential/secret reference store"]
```

**Trust boundary:** the code-writing agent edits only an isolated source workspace. It receives sanitized configuration and authorized metadata, not standing AWS apply credentials. Git push and deployment are owned by the trusted backend/CI pipeline, not arbitrary agent shell commands.

## 4. Dashboard-first development

Build the working UI shell before AI and deployment integrations. Use consistent mock records initially and mark them clearly as mock data. Replace them with API calls after the contracts are agreed. Do not create a button that pretends to deploy live infrastructure.

### 4.1 Navigation / page map

```mermaid
flowchart TB
  D["Dashboard"] --> P["Project selector: SBE first"]
  P --> I["Infrastructure inventory"]
  P --> C["Resource catalog"]
  P --> R["Change requests"]
  P --> S["Project settings"]
  P --> H["Deployment runs and audit"]
  C --> F["Create / modify configuration wizard"]
  I --> F
  I --> VIEW["Resource details and managed-state mapping"]
  F --> REVIEW["Review request and dependencies"]
  REVIEW --> R
  R --> DIFF["Code diff and validation"]
  DIFF --> PLAN["Actual Terraform plan and approval"]
  PLAN --> H
  S --> CONN["AWS / Git / GitHub Actions / MCP connections"]
  S --> ENV["Environment, branch and backend mapping"]
  S --> RBAC["Roles and authorization"]
```

### 4.2 Screen specifications

| Page | Key UI elements | Primary action |
|---|---|---|
| Project dashboard | Project/account/environment selectors; connected integrations; stacks; open requests; deployment status | Create resource |
| Resource catalog | Existing stack types, new provider resource types, search/filter, compatibility and supported state | Choose resource type |
| Live inventory | AWS resource ID, name, region, account, environment, managed/unmanaged status, dependencies | Inspect or request change |
| Resource form | Required fields, advanced fields, conditional sections, existing/new choices, dependency selectors | Preview/submit request |
| Request details | Submitted JSON, source target, lifecycle state, timestamps and history | Inspect changes |
| Code review | File paths, before/after diff, validation errors, policy findings | Authorize commit |
| Plan review | Add/change/destroy/replace counts, target account, commit SHA, affected resources | Approve or reject apply |
| Deployment runs | GitHub run link, step state, sanitized log, verification and error recovery | Inspect or retry eligible step |
| Project settings | Git URL, workflow repo/ID, account roles, environment mappings, credential references, MCP connection | Test/save configuration |
| Audit | Actor, project, account, commit, approval, plan ID, workflow run ID, outcome | Filter and export |

### 4.3 Form example: EC2 instance

The UI should render applicable choices from a reviewed form definition. It is not enough to show only Ubuntu and an instance size.

| Section | Inputs / behavior |
|---|---|
| Project target | Project, authorized AWS account, allowed region, environment |
| Identity | Name, instance count, tags |
| AMI | Search verified public/owned/shared images; actual AMI ID, owner, architecture, state, OS and creation date |
| Compute | Compatible instance types (architecture and AZ availability), tenancy and purchase options where supported |
| Network | Existing/new VPC, existing/new subnet, security groups, private/public IP, Elastic IP if applicable |
| Security group | Existing group or create group; inbound/outbound protocol, port range, CIDR/security-group sources; affected resources shown before editing shared rules |
| Access | Existing/new IAM instance profile, SSM access, permitted key-pair reference, IMDSv2 |
| Storage | EBS volume type, size, IOPS/throughput when applicable, encryption, KMS key, additional volumes, deletion behavior |
| Configuration | Startup script, monitoring, backup and termination-protection options |
| Secret references | Existing secret names/ARNs or separate secure secret-entry operation; actual values never sent to Cursor |
| Review | Cost-impact warning where available, missing dependencies, code-change scope and required approvals |

### 4.4 Dynamic form architecture

```mermaid
flowchart LR
  SCHEMA["Pinned Terraform provider schema and official docs"] --> RES["Reviewed form definition registry"]
  RULES["Project policies and module conventions"] --> RES
  RES --> ENGINE["Generic form renderer"]
  INV["Live AWS inventory adapter"] -->|Account/region filtered data| ENGINE
  ENGINE -->|Conditional inputs and dependencies| FORM["Resource configuration form"]
  FORM -->|Validated structured request| API["Backend validation"]
  API -->|Missing or incompatible| FORM
  API -->|Valid request| Q["Request queue"]
```

Provider schema helps detect attribute types, required/optional fields and nested blocks, but not every cross-field rule, IAM permission, service quota or cloud compatibility requirement. Use reviewed resource definitions, AWS discovery and Terraform validation in addition to schema. Save form definitions with a version. Add new resource types incrementally, rather than accepting unrestricted arbitrary provider inputs in production.

## 5. Project configuration and multi-company design

### 5.1 Project registration model

One project record defines integrations and target routing; never hardcode the SBE repository, AWS profile, GitHub owner, credentials or backend in application logic.

Illustrative configuration (placeholders only; do not store raw credentials):

```yaml
project_id: sbe
display_name: SBE
source:
  provider: bitbucket-or-github
  repository_url: "<approved-source-repository-url>"
  credential_ref: "sbe/source/git"
automation:
  provider: github_actions
  repository: "<github-owner>/<automation-repo>"
  workflow: terraform-plan.yml
  apply_workflow: terraform-apply.yml
  credential_ref: "sbe/automation/github-app"
targets:
  unified-uat:
    account_id: "<unified-account-id>"
    region: us-east-1
    environment: uat
    source_branch: unified-aws
    discovery_role_arn: "<readonly-role-arn>"
    plan_role_arn: "<plan-role-arn>"
    apply_role_arn: "<apply-role-arn>"
    state_registry_ref: "sbe/unified/uat"
  client-staging:
    account_id: "<sbe-account-id>"
    region: us-east-1
    environment: staging
    source_branch: main
    discovery_role_arn: "<readonly-role-arn>"
    plan_role_arn: "<plan-role-arn>"
    apply_role_arn: "<apply-role-arn>"
    state_registry_ref: "sbe/client/staging"
ai:
  mode: cursor_ide_mcp
  workspace_policy: isolated
  allow_workflow_edits: false
```

These target names are examples, not the complete or verified live environment mapping. Actual source branches, backend keys and account IDs must be confirmed before execution.

### 5.2 Multi-client topology

```mermaid
flowchart TB
  PORTAL["Shared portal application"] --> REG["Project connection registry and tenant authorization"]
  REG -->|SBE project| SBE["SBE integration configuration"]
  REG -.->|Future company| ABC["ABC integration configuration"]
  SBE --> G1["SBE source repository"]
  SBE --> W1["SBE GitHub Actions repository/workflows"]
  SBE --> A1["Unified/SBE AWS roles"]
  A1 --> ST1[("SBE state buckets and keys")]
  ABC --> G2["ABC source repository"]
  ABC --> W2["ABC GitHub Actions repository/workflows"]
  ABC --> A2["ABC AWS roles"]
  A2 --> ST2[("ABC state buckets and keys")]
  SBE --> K1["SBE credentials and audit namespace"]
  ABC --> K2["ABC credentials and audit namespace"]
```

Future client onboarding steps:

1. Register client/project identity and verify authorization.
2. Connect source repo and the client's GitHub Actions repo, credentials, workflow IDs and runner configuration.
3. Register AWS accounts/regions/environments and verify IAM identity using STS and read-only discovery.
4. Select approved versioned Terraform baseline or onboard existing infrastructure code.
5. Create new client-specific backend infrastructure, if needed; configure unique state keys, encryption, versioning, IAM and locking.
6. Select stacks, resolve dependencies, fill account/client values, validate generated code.
7. Test plan in permitted non-production account, approve deployment and verify results.

No SBE state, credentials, private domains, AMI IDs, existing AWS resource IDs or client-specific configuration may be copied into another client's project without authorization and independent validation.

## 6. Cursor IDE and MCP integration

### 6.1 Phase 1: use the current Cursor IDE

```mermaid
sequenceDiagram
  actor User
  participant UI as Portal
  participant API as Backend
  participant DB as Request queue
  participant MCP as Private MCP server
  participant Cursor as Cursor IDE
  participant Repo as Isolated Git workspace
  User->>UI: Fill and submit resource form
  UI->>API: Authenticated create request
  API->>DB: Store validated request as pending
  API-->>UI: Request ID and pending status
  Note over Cursor: Operator starts processing in the IDE
  Cursor->>MCP: Claim pending authorized request
  MCP->>DB: Lease request and return sanitized data
  Cursor->>MCP: Read project context and inventory
  Cursor->>Repo: Analyze HCL, make scoped changes
  Cursor->>MCP: Register patch/diff for validation
  MCP->>API: Submit code result
  API->>DB: Record validation status
  API-->>UI: Show actual diff and status
```

Example project MCP config (use an approved local endpoint; remote endpoints require authentication):

```json
{
  "mcpServers": {
    "sbe-infrastructure": {
      "url": "http://localhost:8000/mcp"
    }
  }
}
```

The MCP server must implement authentication, authorization, project/request isolation, tool-level validation and audit. Never store real API tokens in the committed MCP configuration file. Use supported secret injection/authentication.

### 6.2 MCP tools

| Tool | Input/output intent | Permission |
|---|---|---|
| list_pending_requests | Authorized project queue | Read |
| claim_request | Request ID, lease token and expiry | Scoped write |
| get_request_configuration | Normalized form data, request ID/version | Read |
| get_project_context | Repo mapping, coding conventions, stack metadata | Read |
| get_aws_inventory | Account/region and resource filters, sanitized metadata | Read |
| get_terraform_schema | Version-matched provider/schema or module documentation | Read |
| submit_code_diff | Validated patch reference, base commit, summary, touched files | Scoped write |
| update_request_status | Allowed transitions only; request and lease IDs | Scoped write |
| get_deployment_result | Request/run ID, sanitized status and summary | Read |

Do not expose unrestricted shell execution, arbitrary file paths, raw secret reads, direct AWS mutation, or an unguarded terraform apply tool. The coding workspace must not have client deployment credentials.

### 6.3 Phase 2: background processing

```mermaid
flowchart LR
  Q["Pending request queue"] --> W["Authorized background worker"]
  W --> C["Cursor Headless CLI or SDK"]
  C <-->|Scoped tools| MCP["Private MCP"]
  C --> ISO["Disposable source workspace"]
  ISO --> V["Independent diff and validation"]
  V --> API["Backend state machine"]
  API -->|Success| GIT["Controlled commit/push"]
  API -->|Failure| ERR["Retry or manual repair"]
```

Before enabling, verify Cursor plan/usage, organizational approval for sending source code to the model, headless authentication and cost limits. Use the same MCP contracts as phase 1, so the IDE can be replaced by a background worker without changing the UI or execution workflow.

## 7. Terraform code-generation and repository workflow

### 7.1 Existing versus new resource

```mermaid
flowchart TD
  REQ["Validated resource request"] --> M{"Resource managed by Terraform?"}
  M -->|Yes| FIND["Resolve existing stack and address"]
  M -->|No| TYPE{"Create new or import existing AWS resource?"}
  TYPE -->|Import| IMP["Prepare explicit import mapping; do not create duplicate"]
  TYPE -->|Create| EXIST{"Appropriate stack exists?"}
  EXIST -->|Yes| MOD["Extend approved existing stack"]
  EXIST -->|No| NEW["Propose new independent root stack"]
  FIND --> EDIT["Prepare minimal HCL and tfvars changes"]
  IMP --> EDIT
  MOD --> EDIT
  NEW --> EDIT
  EDIT --> CHECK["Format, validate, dependency and security checks"]
  CHECK -->|Pass| DIFF["Review versioned code diff"]
  CHECK -->|Fail| FIX["Return bounded validation errors for correction"]
  FIX --> CHECK
  DIFF --> PUSH["Authorized backend commit/push"]
```

Example: create an EC2 instance where there is no dedicated EC2 root stack. Cursor may propose a new stack (for example, 17-ec2) with provider/backend declarations, variables, VPC remote-state access, a defined instance profile/security group policy, EC2 resources and outputs. It must reuse existing resources when selected. It must not invent a VPC, AMI, port or secret ID, or silently create a replacement for an existing resource.

Example: additional subnet with a custom CIDR. The currently uploaded VPC module generates two public and two private subnets based on AZ indexes. A one-time extension for named additional subnets or equivalent safe code is required. Preserve existing resource addresses/routes; verify VPC CIDR containment, no overlap, valid AZ and route table. Do not automatically attach the new subnet to EKS/databases unless separately requested and planned.

### 7.2 Source and automation repository decision

The prior project discussion and uploaded application-pipeline configuration use Bitbucket examples, but the actual current Terraform repo remote was not verified. Two options:

| Option | Source repo | GitHub Actions workflow repo | Decision |
|---|---|---|---|
| A | GitHub | Same GitHub repo or protected separate automation repo | Simplest source+CI integration if approved migration |
| B | Existing Bitbucket | Separate GitHub automation repo | Keeps current source unchanged; checkout exact approved Bitbucket commit using scoped credentials |

For **either option**, the trusted deployment workflow must be protected independently from AI edits. A dedicated automation repository controlled by DevOps is a strong design when the source repository is writable by the coding agent. Workflow files and deployment IAM configuration must not be changed by ordinary resource requests.

Existing preference: test changes on unified-aws, keep the SBE client source on main, avoid PRs for ordinary operations only if organizational policy permits. Maintain separate account-specific configuration; never overwrite client-sensitive files by blindly merging/pushing all testing values. Promotion needs a fresh client/account-specific plan, even when code is identical.

## 8. GitHub Actions Terraform execution

```mermaid
sequenceDiagram
  actor Approver
  participant Portal
  participant Git as Approved Git source
  participant GH as Protected GitHub Actions workflow
  participant AWS as AWS IAM OIDC / Terraform
  participant Store as Encrypted plan storage
  Portal->>Git: Commit and push validated change
  Portal->>GH: Dispatch plan with request ID and exact source revision
  GH->>Git: Checkout exact authorized commit
  GH->>AWS: Assume scoped plan role and verify account
  GH->>AWS: Init backend, validate and generate saved plan
  GH->>Store: Save encrypted plan and signed/integrity metadata
  GH-->>Portal: Plan summary, resource actions, run ID
  Approver->>Portal: Review exact plan and authorize apply
  Portal->>GH: Dispatch approved apply request
  GH->>Store: Verify approved plan SHA, provenance, expiry
  GH->>AWS: Assume distinct apply role; verify account/backend
  GH->>AWS: Apply exact saved plan
  GH-->>Portal: Status and sanitized verification result
```

Implementation details:

- Trigger via workflow_dispatch and GitHub REST API; record request ID, repository, workflow ID, source commit and GitHub run ID.
- Required workflow exists on the default branch of the workflow repository. The workflow ref and Terraform source commit are distinct controls.
- Protected workflow validates the input against the project registry. Never interpolate untrusted request values into shell commands or arbitrary filesystem paths.
- GitHub App installation credentials or appropriately scoped authentication for GitHub dispatch. If source remains in Bitbucket, use a separate repository-scoped source credential.
- Use OIDC with exact allowed organization/repository and branch/environment claims. OIDC trust claim format must be checked for the specific repository.
- Distinct plan/apply roles with least privilege. Preflight STS account verification before backend initialization and apply.
- Pin tested Terraform version and provider lockfiles; keep equivalent supported runner platform/architecture and provider versions.
- Encrypt saved plan and restrict access; plan and state may contain secrets. Do not put plan files in Git. Expose only sanitized summaries to the portal.
- Treat approval as bound to request, project, target account, backend, source commit, plan hash and expiry; rerun plan/reapprove if stale or changed.
- Prevent parallel operations for the same account/backend/state key; keep S3 native locking and an application-level queue. Do not cancel an in-flight apply because another request arrives.
- For private or CIDR-restricted EKS endpoints, choose a runner with approved network access and required Kubernetes permissions, e.g. a dedicated self-hosted runner if needed. Never open a private endpoint just to make a hosted runner work.
- Native GitHub deployment reviewer protection is plan-dependent for private repositories; enforce portal approval independently and use native reviewers where available.
- Post-apply, inspect affected resource metadata and state safely. If a partial apply fails, investigate and generate a corrective plan rather than blindly retrying or rolling back.

Proposed workflow set:

```text
.github/workflows/
  terraform-validate.yml
  terraform-plan.yml
  terraform-apply.yml
  terraform-drift.yml             # later
  terraform-destroy.yml           # disabled by default; separate policy
```

## 9. Existing SBE Terraform stack dependencies

The uploaded ZIP contained 16 roots, 125 .tf files and 51 backend/tfvars environment pairs. This is a snapshot, not proof of current local or live deployment status.

```mermaid
flowchart TD
  V["01 VPC"] --> E["02 EKS"]
  V --> D["05 DocumentDB"]
  V --> W["12 WordPress"]
  V --> M["06 Aurora MySQL"]
  W --> M
  V --> P["07 Aurora PostgreSQL"]
  V --> R["08 ElastiCache Redis"]
  V --> VPN["16 VPN"]
  E --> K["03 Karpenter"]
  E --> L["04 ALB Ingress"]
  E --> S["10 SQS"]
  E --> SM["11 Secrets Manager"]
  E --> MON["13 Monitoring"]
  E --> AR["14 Argo CD"]
  ECR["09 ECR"] -.-> PIPE["15 Application CodePipeline"]
  AR -.-> PIPE
  GIT["Application and Helm repos / authorized connection"] -.-> PIPE
```

Solid edges reflect Terraform remote-state relationships found in uploaded source. Dashed edges represent additional application-pipeline prerequisites inferred from configuration (ECR/Argo CD secret and repositories). Kubernetes-dependent stacks may also require the cluster and system nodes to be healthy. The deployment planner must verify runtime prerequisites, not only declared remote-state edges.

### 9.1 SBE-specific gaps and readiness

| Gap observed in uploaded snapshot | SBE-first action |
|---|---|
| State bucket pattern includes sbe and us-east-1 | Preserve existing state mapping; no state migration. Parameterize future approved template separately. |
| Backend/profile values are local-profile based | Adapt runner credentials safely; preserve bucket/key and check the expected account. |
| No explicit account guard found in Terraform source | Enforce STS checks in protected runner and verified provider/backend constraints where appropriate. |
| Staging backend+tfvars present only for VPC, EKS and VPN | Verify current local staging branch, enable only valid configured stack/environment pairs. |
| create-cluster.sh / destroy-cluster.sh auto-approve, omit stacks and contain directory case mismatches | Do not reuse these scripts as the privileged deployment engine without remediation. |
| Eight stacks declare alarm_email and scripts pass root alarm.tfvars | Map stack-specific var files; verify current staging changes before planning. |
| Secret-version resources/data sources present in Secrets Manager, monitoring and Argo CD | Do not expose raw state/plan to portal or Cursor; audit secret-handling design separately. |
| VPC subnet generation is AZ-index based | Add optional named additional subnets in a deliberate code change, preserving addresses. |
| Generic EC2 root missing; VPN stack contains an EC2 use case | New dedicated root only if justified; use existing VPC and correct state key. |
| Existing 15-pipeline is for application delivery | Retain it; GitHub Actions is for Terraform platform deployment. |
| No Terraform GitHub Actions workflow was found in ZIP | Develop trusted workflows independently of AI-generated infrastructure source. |
| Live Git remote, account IDs, network and actual existing AWS resources not verified | Connection testing and read-only inventory are release prerequisites. |

## 10. Request lifecycle, failures and database design

```mermaid
stateDiagram-v2
  [*] --> Pending: Request submitted
  Pending --> Claimed: Cursor claims lease
  Claimed --> CodeReady: Patch returned
  Claimed --> Pending: Lease expires
  CodeReady --> Validated: Checks pass
  CodeReady --> NeedsCorrection: Checks fail
  NeedsCorrection --> Claimed: Authorized retry
  Validated --> CodeCommitted: Controlled commit/push
  CodeCommitted --> Planning: Dispatch GitHub plan
  Planning --> AwaitingApproval: Plan ready
  Planning --> Failed: Plan error
  AwaitingApproval --> Rejected: Approval rejected
  AwaitingApproval --> Planning: Plan stale / changed
  AwaitingApproval --> Applying: Bound approval
  Applying --> Verifying: Apply succeeds
  Applying --> Failed: Apply fails
  Verifying --> Completed: Resources verified
  Verifying --> Failed: Verification fails
  Failed --> Pending: Authorized repair request
  Rejected --> [*]
  Completed --> [*]
```

### 10.1 Data model

```mermaid
erDiagram
  PROJECT ||--o{ TARGET : contains
  PROJECT ||--o{ CONNECTION : owns
  PROJECT ||--o{ MEMBERSHIP : authorizes
  USER ||--o{ MEMBERSHIP : assigned
  TARGET ||--o{ STACK : maps
  TARGET ||--o{ REQUEST : receives
  REQUEST ||--o{ CODE_REVISION : produces
  REQUEST ||--o{ WORKFLOW_RUN : triggers
  REQUEST ||--o{ APPROVAL : requires
  REQUEST ||--o{ AUDIT_EVENT : records
  WORKFLOW_RUN ||--o{ PLAN_RECORD : generates
```

Core entities:

- Project: tenant ID, display name, status, template version, policy version.
- Connection: project-scoped AWS/Git/GitHub/MCP integration reference, verified status, credential reference.
- Target: account ID, region, environment, branch, role refs, authorized workflow and state mapping.
- Stack: source directory, backend key, required tfvars, dependencies, resource addresses and enabled status.
- Request: actor, project/target, operation, resource selection, normalized form payload, schema version, immutable input hash, state, lease and timestamps.
- Code revision: base SHA, final SHA, touched files, sanitized diff ref, validation status.
- Plan record: run ID, target account/backend, commit hash, plan artifact ref/hash, sanitized action summary, expiration.
- Approval: approver identity, exact request/plan hash, decision, time.
- Audit event: actor, action, request/project ID and outcome.

Unique request identity and write-once event history are important. A canceled or retried request must not accidentally create duplicate infrastructure.

### 10.2 Initial API contract (proposed)

| Endpoint | Purpose |
|---|---|
| GET /projects | List authorized projects |
| GET /projects/{id}/targets | List configured targets |
| GET /targets/{id}/inventory | Read target-filtered AWS inventory |
| GET /catalog | List reviewed resource types |
| GET /catalog/{type}/schema | Versioned resource form definition |
| POST /requests | Validate and create change request |
| GET /requests/{id} | Status, sanitized input/diff/plan references |
| POST /requests/{id}/approve | Bind approval to exact plan or diff |
| POST /requests/{id}/reject | Reject pending review |
| GET /requests/{id}/runs | Link GitHub workflow run status |
| POST /connections/{id}/test | Authorized connection test |

Backend checks project membership and target authorization on every endpoint. Do not trust project IDs, credentials, repo paths or branch names supplied by a browser without server-side resolution.

## 11. Security and isolation architecture

```mermaid
flowchart TB
  USER["Authorized browser user"] --> AUTH["SSO / RBAC and project authorization"]
  AUTH --> CONTROL["Portal control plane"]
  CONTROL --> REF["Credential references"]
  CONTROL --> READ["Read-only AWS discovery role"]
  CONTROL --> MCP["Scoped MCP request tools"]
  MCP --> CODE["Isolated unprivileged Cursor workspace"]
  CODE --> VALID["Independent validation and policy controls"]
  VALID --> DISPATCH["Protected workflow dispatcher"]
  DISPATCH --> PLAN["OIDC plan role: permitted target"]
  DISPATCH --> APPLY["OIDC apply role: bound approved plan"]
  PLAN --> STATE["Restricted account-specific state"]
  APPLY --> STATE
  APPLY --> AWS["Authorized AWS resources"]
  CONTROL --> AUDIT[("Project-scoped audit events")]
  DISPATCH --> AUDIT
```

Required safeguards:

- Enforce tenant, repository, branch, AWS account, region, state path and role routing in the backend; never accept arbitrary values from AI.
- Do not share a Cursor agent workspace, Git token, deployment role or plan artifact between clients.
- Do not grant the code agent raw secrets, apply-role credentials or access to unrestricted Terraform state.
- Existing secrets are represented by name/ARN references. If a new value is needed, accept it via a separate secured input path and use supported write-only/ephemeral mechanisms where applicable; do not assume sensitive=true prevents storage.
- Harden generated code review against dangerous providers, modules, external data, provisioners, arbitrary scripts or workflow edits; independently approve exceptions.
- Keep protected workflow source out of agent modification scope. Approval must not be a flag the user or agent can set arbitrarily.
- Enforce MFA or organization SSO/RBAC as available, audit, protected credentials, network restrictions, retention and backups.
- Allow a new client to disconnect integrations and revoke credentials; isolate project data and retention policies.
- Disable destructive operations in the MVP unless separately authorized and reviewed.
- AI output and retrieved repository/tool content are untrusted inputs; validate all proposed actions and patches.

## 12. Repository structure

Separate platform repository; do not edit the existing Terraform ZIP as part of dashboard creation.

```text
infra-management-platform/
  frontend/
    app/                       # dashboard, catalog, forms, requests, settings
    components/
    schema-forms/
    tests/
  backend/
    api/
    domains/
      projects/
      inventory/
      catalog/
      requests/
      approvals/
      deployments/
    adapters/
      aws/
      git/
      github_actions/
    policy/
    tests/
  mcp-server/
    tools/
    auth/
    tests/
  database/
    migrations/
  resource-catalog/
    schemas/
    examples/
  cursor/
    rules/
    worker/                    # later
  automation/
    workflow-templates/        # controlled release, never ordinary AI edits
  docs/
  docker-compose.yml
  .env.example                  # placeholders only
  AGENTS.md

Existing source repository (separate):
  01-vpc_terraform-manifests/
  02_EKS_terraform-manifests/
  ...
  16-open-vpn/
  [new roots only after validated requests]
```

## 13. Phased roadmap and acceptance criteria

> **Superseded by section 17.13.** The eight phases below are the plan of 28 Dec 2026. The current roadmap is section 17.13 (stages A to K, in the order A → B → C → D → E → F → G → H → J, with K added on 29 Dec 2026 and I as a gate before any real AWS or GitHub use). The current state is in [status.md](status.md). This section is kept for history and is not updated.

The implementation order intentionally starts with a usable dashboard. Do not wait until all integrations are complete to build the visible portal, but do not present mocked operations as live deployment.

```mermaid
flowchart LR
  P1["1. Dashboard + mock data"] --> P2["2. Backend + project registry"]
  P2 --> P3["3. AWS discovery + schema forms"]
  P3 --> P4["4. Cursor IDE + MCP"]
  P4 --> P5["5. Git validation + GitHub Actions"]
  P5 --> P6["6. SBE pilot + security"]
  P6 -.-> P7["7. Cursor background worker"]
  P7 -.-> P8["8. New-client onboarding"]
```

| Phase | Deliverables and acceptance criteria | Estimated effort |
|---|---|---:|
| 1. Dashboard-first | Next.js navigation, project selector, inventory/catalog, request detail, code/plan views, settings; clearly labeled mock data; no live writes | 2–3 days |
| 2. Backend foundation | Database migrations, normalized requests, auth/RBAC, SBE target registry, secret-reference configuration, request status and leases | 2–3 days |
| 3. Discovery and forms | Read-only AWS connectivity, validated VPC/subnet/AMI/SG/IAM selectors; versioned schema renderer; unsupported operations blocked | 4–6 days |
| 4. Cursor IDE MCP | Local/private MCP server, scoped tools, project rules, request claimed from existing Cursor IDE, isolated source patch and status reflected in dashboard | 2–3 days |
| 5. Git and CI | Scoped source credential, code diff/checks, controlled commit/push, GitHub Actions workflow dispatch, OIDC roles, plan summary and bound approval | 4–5 days |
| 6. SBE pilot and hardening | Subnet create, EC2 new-stack, security-group edit; verify failure, stale plan, wrong account/branch, dependency and secret handling; non-prod first | 4–6 days |
| 7. Automatic Cursor worker | Background CLI/SDK after subscription/security/usage verification; queue/idempotency, retries, timeout and cancellation | 3–5 days, later |
| 8. Future client onboarding | Versioned reusable template, new project connection setup and separate source/workflow/state/IAM; isolation tests across two clients | 5–8 days, later |

**Initial SBE controlled MVP estimate:** 18–26 working days for one developer (phases 1–6). Dashboard prototype is the first 2–3 days. Background execution and future-client onboarding are additional estimates. Actual effort depends on access, approvals, runner connectivity, and complexity of reviewed resource definitions.

### 13.1 First pilot scenarios

1. Create a private subnet with a chosen CIDR, AZ and route table in an existing UAT VPC. Verify no collateral resource replacement.
2. Create a dedicated EC2 stack with verified AMI, existing/private network, security rules, EBS and IAM options. Verify account, dependency outputs and new unique backend.
3. Modify one security-group port. Show all shared-group impact; require explicit approval before changing a shared rule.

For each test: preview input -> request -> Cursor patch -> validation -> controlled Git commit -> real plan -> approval -> saved apply -> read-only verification. Begin with Unified AWS testing and never apply to SBE based on the testing-account plan.

### 13.2 Negative tests / definition of done

- Wrong caller account, unapproved repo/branch or state backend: request blocked before init/apply.
- Overlapping/invalid subnet CIDR, incompatible AMI/instance type, invalid SG/subnet combination: actionable error before write.
- Missing staging files or dependency outputs: no deployment.
- Cursor unavailable or lease timeout: request remains recoverable; no duplicate deployment.
- Validation or policy failure: no push/apply of rejected patch.
- Stale plan or commit mismatch: new plan and approval required.
- Shared security group: accurate impact and approval; no accidental broad ingress.
- Secret paste/redaction checks: no raw secret in request logs, AI prompt, Git or ordinary plan output.
- Second simultaneous request against same state: queued/reconciled, existing apply not canceled.
- GitHub Actions runner cannot reach private EKS endpoint: fail safely, request proper runner network.
- Successful run: resources verified, exact source commit, approved plan, account, run link and audit entry available.

## 14. Open decisions before live integration

| Decision | Required confirmation |
|---|---|
| Git source hosting | Current SBE remote URL and whether to retain Bitbucket or migrate to GitHub |
| GitHub workflow repo | Per-client protected automation repository or protected workflow in approved source repository |
| Account target map | Real Unified/SBE account IDs, region, branch, environment and exact state backend mapping |
| Current source | Latest local commit, staging files and alarm.tfvars changes (uploaded ZIP can be older) |
| Cursor | Current subscription/authentication, organization data-sharing permission, IDE MCP connectivity |
| IAM and runner | OIDC setup authority, plan/apply/discovery roles, private EKS reachability |
| Approval | Who approves test/client/production and whether GitHub native reviewer rules are supported |
| Baseline template | Authorization to reuse sanitized SBE code for future companies; client-specific configuration removal |

Until these are confirmed, build dashboard, API contracts, mock fixtures and the MCP interface without live AWS write access.

## 15. Reference documentation

Source findings are based on the uploaded `unified-dev-cls-a-sbe-terraform-4f47dc59f44b.zip` inspected in this conversation. Relevant paths include VPC module files, per-stack c3_remote-state.tf, per-environment backend/tfvars files, root create-cluster.sh and destroy-cluster.sh, and 15-pipeline Terraform/README files.

Official references used for design decisions:

- [Cursor coding agents and MCP configuration](https://cursor.com/guides/coding-agent-mcp)
- [Cursor SDK announcement and usage billing](https://cursor.com/changelog/sdk-release)
- [Terraform MCP server](https://developer.hashicorp.com/terraform/mcp-server)
- [Terraform provider schema command](https://developer.hashicorp.com/terraform/cli/commands/providers/schema)
- [Terraform S3 backend and state locking](https://developer.hashicorp.com/terraform/language/backend/s3)
- [Terraform remote-state access considerations](https://developer.hashicorp.com/terraform/language/state/remote-state-data)
- [Terraform sensitive data handling](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Terraform plan command and saved plans](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Terraform apply command](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [AWS AMI discovery](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/finding-an-ami.html)
- [AWS subnet CIDR sizing and constraints](https://docs.aws.amazon.com/vpc/latest/userguide/subnet-sizing.html)
- [AWS IAM third-party access and external IDs](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_common-scenarios_third-party.html)
- [GitHub Actions workflows](https://docs.github.com/en/actions/concepts/workflows-and-actions/workflows)
- [GitHub workflow dispatch REST API](https://docs.github.com/en/rest/actions/workflows)
- [GitHub Actions OIDC in AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
- [GitHub deployment approval availability](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments)
- [GitHub Actions concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)
- [Bitbucket repository access tokens](https://support.atlassian.com/bitbucket-cloud/docs/repository-access-tokens/)

## 16. Immediate implementation instruction

**Start with phase 1 only:** create the separate portal application and implement its dashboard, resource catalog, EC2/subnet/security-group configuration forms, project settings, code diff and deployment request views using clearly labeled mock data and typed API contracts. Do not alter SBE Terraform code, create credentials or connect live deployment yet. The next phase connects the backend and Cursor IDE through the documented private MCP interface.

## 17. Stage B: mandatory requirements and backend design (owner, 28 Dec 2026)

Status: accepted by the owner as the Stage B baseline. Section 16 stays true for Stage A only. Implementation progress for each sub-stage (B.0 to B.9) is tracked in [status.md](status.md) and [.claude/tasks/02b-stage-b-backend.md](.claude/tasks/02b-stage-b-backend.md).

### 17.1 Mandatory requirements

1. Requests come from the web portal and from Cursor IDE (MCP `create_request`). Both paths use the same service, the same validation, and store the request origin.
2. All Terraform generation and modification (subnet, EC2, security-group port changes) is done by the Cursor Agent. The platform never writes Terraform files. No deterministic Terraform writer and no separate OpenAI API integration.
3. Manual Cursor IDE execution is supported now. Every job records its execution mode: `manual_ide` now, `background_agent` reserved. MCP does not start the Cursor IDE Agent, and no code assumes it can.
4. Persistent tracking of request origin, state, agent sessions, leases, jobs (attempts), code changes (changed files, diff reference), state history and event history.
5. Real-time sync: an authenticated, project-scoped SSE stream with replay after reconnect. The dashboard must not need a manual refresh or an application restart.
6. Reliability: containers restart automatically (Compose restart policies), a recovery worker expires leases and marks lost agent sessions, API startup runs the same reconciliation, and retries cannot start duplicate work.
7. The existing Terraform source repository is not changed. No live AWS calls, no `terraform apply`, no GitHub Actions deployment during Stage B.

### 17.2 Architecture (owner's diagram, as Mermaid)

```mermaid
flowchart TB
  Web["Web dashboard"] -->|REST| API
  SSE -->|event stream| Web
  Cursor["Cursor IDE agent"] <-->|MCP, bearer token| MCP
  MCP["MCP server (sbe-infrastructure)"] --> API
  API["FastAPI"] --> AUTH["Authentication and RBAC"]
  API --> QUEUE["Persistent request queue"]
  API --> AUDIT["Audit service"]
  API --> SSE["SSE event stream"]
  RECOVERY["Heartbeat and recovery loop (inside FastAPI)"] <--> QUEUE
  AUTH --> DB[("PostgreSQL 16")]
  QUEUE --> DB
  AUDIT --> DB
  SSE --> DB
  RECOVERY --> DB
  MIGRATE["Migration job (owner role, runs once)"] --> DB
```

### 17.3 Components and processes

| Process (Compose service) | Role | Restart |
|---|---|---|
| `db` (PostgreSQL 16) | Local Docker only (pilot decision). Two roles: owner (migrations) and `sbe_app` (runtime) | `unless-stopped`, health check |
| `migrate` | `alembic upgrade head` with the owner role, then the demo seed (local only), then exits | one-shot; `api` waits for success |
| `api` | REST, SSE, MCP mount, recovery loop (background task inside the API process, every 15 seconds), startup reconciliation | `unless-stopped`, health check |
| `web` | Dashboard (still mock data until D4) | `unless-stopped`, health check |

### 17.4 Database

Stage B schema (one revision, `0002_stage_b_schema`; detail, constraints and indexes in [docs/design/database.md](docs/design/database.md)):

- Identity and scope: `users` (global), `projects`, `project_memberships` (project role), `target_memberships` (role on one target).
- Infrastructure: `aws_accounts` (opaque account reference only, no account IDs), `targets`, `repository_connections` (credential reference names only), `stacks`.
- Agents and work: `agents`, `agent_sessions` (execution mode, last heartbeat), `requests` (origin `dashboard` or `cursor`, execution mode, operation, stack reference, configuration JSONB, state and state version, fencing epoch, idempotency key, input hash), `request_events` (append-only state history), `jobs` (one open job per request), `job_attempts` (one active attempt per job), `leases` (token digest only; one active lease per request), `code_revisions` (changed file names and diff path, never the patch in the row).
- Append-only: `platform_events` (SSE feed and replay source; the event id is the SSE id), `audit_events`.
- Support: `idempotency_records` (retry-safe commands).

Rules: every business table has `project_id`; child rows use composite foreign keys so they cannot point into another project; append-only tables reject UPDATE and DELETE (trigger plus grants); the runtime role `sbe_app` owns no tables, has no DDL and no DELETE. Row-Level Security is evaluated and deferred (database.md section 5).

### 17.5 Request lifecycle with persistence

- **Create (web or Cursor):** requires an idempotency key. Same key and same input returns the existing request. Same key and different input returns 409.
- **Claim:** one transaction. Compare-and-set on the request's state version, insert the lease (partial unique index: one active lease per request), insert the job (partial unique index: one active job per request), write state history, audit event and event row. A losing claim gets 409. Concurrent claims must have exactly one winner (tested on PostgreSQL).
- **Heartbeat:** renews the lease and the agent session.
- **Progress:** appends an event. Message at most 200 characters, allowlisted fields only, no secrets or diffs.
- **Submit diff:** stores changed file names and the diff reference (the patch stays in the work folder). State becomes CodeReady.
- **Release or fail:** lease and job close; state becomes Pending or Failed.
- **Expiry:** the API recovery loop (and API startup) closes the expired lease and attempt, keeps the job open, returns the request to Pending, and records `lease.expired`. A retry creates a new job attempt.
- **Retry:** Failed back to Pending needs an authorized requester or admin, and creates a new attempt only if no active job exists.

### 17.6 Authorization model

- Project roles: `viewer`, `requester`, `approver`, `auditor`, `admin`. A target grant can add a role on one target.
- Every project endpoint checks membership from the server-side identity. Unknown or unauthorized projects return 404 (no existence leak), and the denial is audited.
- The MCP principal is limited by `SBE_MCP_PROJECTS` and checked against the `projects` table on every call.
- The legacy mock-registry endpoints (`/api/v1/targets`, `/api/v1/subnets/validate`) require authentication. They move to the database registry later.

### 17.7 Authentication

- **Test phase (owner decision):** `SBE_AUTH_MODE=local_test` works only when `APP_ENV=local`. The identity is a configured local user, never taken from request headers. Startup fails if this mode is set in any other environment.
- **Anything else fails closed:** no identity means 401.
- **Production:** `SBE_AUTH_MODE=oidc` is reserved for the future identity provider. It is not implemented, and it returns 503 if set.

### 17.8 Live synchronization

- `GET /api/v1/projects/{id}/events/stream` (text/event-stream). Authenticated, and the project membership is checked on connect.
- Event `id` is the `event_history.id`. A reconnect with `Last-Event-ID` replays the missed events. Keep-alive comment every 15 seconds.
- Implementation starts with polling `event_history` once per second. The event contract does not change if LISTEN/NOTIFY replaces polling later.
- Event types: `request.created`, `agent.connected`, `agent.lost`, `request.claimed`, `request.progress`, `request.diff_submitted`, `request.completed`, `request.failed`, `request.retry_queued`, `lease.expired`.

### 17.9 Interfaces prepared for later (no execution in Stage B)

- `AgentExecutor` protocol: `ManualIdeExecutor` (active; a person runs the Cursor agent) and `BackgroundExecutor` (reserved; raises `NotConfigured`).
- `AwsInventoryReader` and `DeploymentResultReader` protocols with `NotConfigured` adapters. The MCP tools `get_aws_inventory` and `get_deployment_result` are exposed (`api/app/mcp_server.py`, the tool definitions at lines 381 to 406). `get_aws_inventory` reads the stored, sanitized inventory from PostgreSQL. `get_deployment_result` returns a not-configured error until Stage G. No live AWS read is connected (the role resolver is `NotConfiguredRoleResolver`, `api/app/integrations/aws_discovery.py`).
- `PlanReviewer`, `ApprovalGate` and `WorkflowDispatcher` protocols only.

### 17.10 Security and audit rules

- No raw secret, token, Terraform state, plan file or patch in `audit_events`, `event_history`, logs or API responses. Payloads use allowlisted keys.
- Lease tokens are stored as digests only.
- Denied access (unknown project, not a member, wrong agent scope, wrong lease) is audited.
- Pilot: no automatic deletion of audit or history. Access: project admins and auditors.

### 17.11 Testing requirement

All Stage B persistence tests run on a real PostgreSQL 16 database (not SQLite). A test-only Compose override publishes the database on `127.0.0.1:5433`. Required scenarios: concurrent claims, expired lease recovery, restart recovery, SSE reconnect with replay, unauthorized and cross-project access, both request origins, idempotent retry, and append-only enforcement.

### 17.12 Out of scope for Stage B

Live AWS calls, `terraform plan` or `apply`, GitHub Actions, commits or pushes to the source repository, Cursor background execution, a production identity provider, and wiring the web dashboard to the database (D4 comes after Stage B). The web dashboard stays on mock data during Stage B.

### 17.13 Revised roadmap after Stage A (owner, 28 Dec 2026)

Security hardening (CSP, headers, dependency pins, image digests before deployment) continues through every stage, not only at the end.

| Stage | Scope | Credentials needed | Phase file |
|---|---|---|---|
| A | Portal pages with mock data (done, pushed `cd00e4a`) | none | [02-portal-form.md](.claude/tasks/02-portal-form.md) |
| B | Backend foundation: PostgreSQL schema (`0002`), local test identity, RBAC, persistent requests, MCP storage, recovery loop, SSE, audit | none (local PostgreSQL) | [02b](.claude/tasks/02b-stage-b-backend.md) |
| C | Connect the Stage A pages to the API, persistent create and modify requests, simulated MCP client for dashboard and Cursor origins | none | [02c](.claude/tasks/02c-stage-c-frontend-integration.md) |
| D | AWS discovery (read-only Boto3, controlled fixtures), Terraform source discovery (local sample), unified inventory, dynamic selectors, modify from existing resources, background sync, MCP `get_aws_inventory` and `get_project_context` | none for tests; real AWS role and GitHub source later, owner-approved | [02d](.claude/tasks/02d-stage-d-aws-discovery-inventory.md) |
| E | Cursor IDE integration: agent registration and session credential, dashboard-to-Cursor and Cursor-to-dashboard workflows, stack context, disposable workspace, progress, heartbeat and lease recovery, diff submission, manual and background execution interface. Simulated tests first; real Cursor tests when the owner confirms the setup | Cursor set up by owner; `SBE_MCP_TOKEN` in the Windows user environment | [02e](.claude/tasks/02e-stage-e-cursor-integration.md) |
| F | Static security and path checks before any `terraform init`; context detection (project, target, root stack, dependencies); trusted providers and modules with a locked version and an offline provider mirror; `tflint` and one IaC scanner compared with the base commit; environment config checks without secret values; structured MCP errors for Cursor to correct; retry limits and advisory-lock concurrency; base verification; idempotent local branch `req/<code>` with commit tracking; SSE progress; restart recovery; isolated validator (no network, time and resource limits). Complete end-to-end acceptance requires E. Plan, approval and apply are not in F | none for F.1 to F.13 (local bare repo); real Cursor run needs E; GitHub push needs owner-approved connection | [02f](.claude/tasks/02f-stage-f-validation-and-local-branch.md) |
| G (later, owner) | GitHub source connection and push of request branches, PR, plan workflow in the automation repo, OIDC plan and apply roles, approval record bound to plan hash, UAT auto-apply per policy | GitHub and AWS write roles; owner sign-off on S2 and Q-D | [04](.claude/tasks/04-validation.md) to [06](.claude/tasks/06-approval-apply.md) |
| H (later, owner) | Pilots: private subnet in UAT VPC, EC2 in an existing VPC with its own state key, security-group port change with impact view | As G | [07](.claude/tasks/07-pilots.md) |
| I (gate before G and H) | Release hardening: CSP, image digests, Python lock file, `/security-review` of the whole platform, token rotation and secret reference store (proposed design: [docs/design/secrets-and-credentials.md](docs/design/secrets-and-credentials.md)), RLS decision. Small security items are done inside every stage; this stage closes the rest | none | new phase file to be written before G starts |
| J (later) | Cursor background agent execution, new client onboarding, production identity provider (SSO), managed PostgreSQL with TLS and encryption at rest | Owner decisions | [08](.claude/tasks/08-later.md) |

Full sequence: **A → B → C → D → E → F → G → H → J**, plus **K** (self-service onboarding and configuration, approved 29 Dec 2026, decisions.md item 14), with **I** as a gate before any real AWS or GitHub use (G and H).

Dependencies:
- B needs A. C needs B. D needs B and C (inventory UI and API).
- E needs D: the agent's stack context comes from D's Terraform source discovery.
- F's independent parts (F.1 to F.4) start after E's simulated tests pass, and are tested with the simulated agent. F's complete end-to-end acceptance (F5-3) requires E's real Cursor tests.
- G needs D, E (real tests passed), F, and the owner inputs. H needs G. J needs H.
- I runs alongside B to H. Its gate blocks G and H.

Acceptance rule for every stage: a stage counts as accepted only when its real (not simulated) tests pass. Where a real test needs owner setup, the stage is reported as **built, awaiting real test**, and the next stage may do independent work only. The mock data in Stage A is replaced stage by stage: requests in C, inventory in D, agent status in E.

### 17.14 Stage F validation flow (owner diagram, 28 Dec 2026)

Reference image: [docs/design/stage-f-flow.png](docs/design/stage-f-flow.png). Detail and tasks: [02f](.claude/tasks/02f-stage-f-validation-and-local-branch.md).

```mermaid
flowchart TD
    A["Cursor code diff via submit_code_diff"] --> B["Static checks before init: path, type, size, symlink, deny-list, tflint, trivy config"]
    B --> C["Isolated workspace: no network, no credentials, time and size limits"]
    C --> D["terraform fmt"]
    D --> E["terraform init with offline provider mirror and locked versions"]
    E --> F["terraform validate"]
    F --> G{"All checks passed?"}
    G -- No --> H["Return structured errors to Cursor via MCP"]
    H --> A
    G -- Yes --> I["Git conflict check and base verification"]
    I --> J["Request branch req/CODE and commit"]
    J --> K["Authorized GitHub push (inactive until owner approves)"]
    K --> L["Stage G: plan, approval, apply"]
```

The platform never rewrites Terraform. A failed check returns to Cursor, which corrects the code and resubmits. Retry limits and the concurrency lock are in 02f F.10.

Prepared now, connected later (owner-approved configuration only): the AWS read role (`read_role_ref`), the AWS write role (for G), the GitHub source connection and commit identity (Q-D), and the state backend read (for matching state metadata in D).

---

The Mermaid architecture diagrams in this Markdown file are designed for a Markdown viewer that supports Mermaid, such as GitHub's Markdown renderer. An editor without Mermaid rendering will display the diagram source. All architecture and estimates above are proposals; no live integration has been created or tested.

### 17.15 Deployment identity and configuration-only modify (owner decision S4, 29 Dec 2026)

- Source identity is separate from AWS deployment and Terraform ownership verification. Source identity is the project, the repository (active connection), the source revision (40-hex), the stack and the Terraform resource address. It comes from the Terraform source discovery (D.3) and is stored in the existing inventory tables.
- Stage D adds no mandatory Terraform tags and reads no Terraform state.
- A configuration-only modify is allowed for a verified Git-defined resource whatever its deployment status (unknown or 
ot_verified). It needs no cloud resource ID, no observed AWS run ID and no confirmed 
ot_deployed. It creates a Cursor coding request. It does not bypass Stage F validation or the Stage G plan, approval and apply controls.
- Deployment classification stays conservative. Names and tags are matching hints only. deployed, managed and 
ot_deployed are reported only with sufficient verified evidence.
- Unmanaged AWS resources remain eligible only for the controlled Import workflow.
- Stage G may use authorized, sanitized Terraform state metadata for stronger reconciliation. Raw state is never exposed to the Cursor Agent and never stored in the application database.
- Decision record: docs/decisions.md, owner decisions of 29 Dec 2026, item 8.