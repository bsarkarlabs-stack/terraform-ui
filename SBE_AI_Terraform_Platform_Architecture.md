# SBE AI Terraform Management Platform

**Master plan · aligned edition 2.0 · 30 December 2026**  
Product baseline of 28 December, S4 and K decisions of 29 December, delegated project ownership of 30 December. This is the design and acceptance contract. [Current status](status.md) records evidence separately.

**First action** — inspect the existing platform checkout and prove the baseline. Preserve work. Resolve the C/D acceptance gaps before advancing dependent work. A fresh copy of this file never resets implementation progress.

## How to read this plan

- §17.13 controls stage order, §17.14 controls validation and §17.15 controls source identity. §§13 and 16 describe the original rollout context.
- §18 delegates project decisions to Claude. The team works without requesting the human owner's help or permission. Independent deployment controls stay in effect.
- Use [architecture](ARCHITECTURE.md) for implementation boundaries, [delivery plan](PLAN.md) for sequencing, [tasks](TASKS.md) for assignments, and [review](docs/GAP_REVIEW.md) for the handover comparison.
- The platform repository is separate from client Terraform source and protected automation. SBE is the first project. Future clients must supply their own verified configuration, evidence and credentials.

## 1. Objectives and scope

### Objectives

- Give authorized users a browser-based, form-driven way to create, modify, import and inspect AWS infrastructure.
- Dynamically populate AWS resource choices such as AMIs, instance types, VPCs, subnets, AZs, security groups, ports, IAM instance profiles, KMS keys, volumes and secret references.
- Allow users to select an existing resource, create a new resource, or request a modification of an existing resource where applicable.
- Use the existing Cursor IDE coding agent to analyze the actual repository and generate complete Terraform changes, including new stacks when necessary.
- Validate proposed code and generate a real Terraform plan before authorized deployment.
- Automatically trigger GitHub Actions after controlled Git changes in an authorized live context. Record results in the portal.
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
| UI | Next.js + TypeScript, reusable schema-driven forms and dedicated project views |
| API | Python FastAPI, request validation, inventory, state machine, authorization and orchestration |
| Database | PostgreSQL, project configuration, inventory metadata, requests, leases, audit records and execution references |
| AI phase 1 | Existing Cursor IDE + private FastMCP server, operator initiates the agent in Cursor |
| AI phase 2 | Cursor Headless CLI or SDK, after checking supported authentication, plan limits and cost, portal triggers background processing |
| CI/CD | GitHub Actions only, no Jenkins |
| AWS discovery | Boto3 using scoped temporary IAM credentials, read-only discovery role |
| AWS deploy | GitHub Actions OIDC with separate plan/apply roles and explicit account/environment routing |
| Git | Retain the verified source host and protect GitHub automation independently. No implicit migration. |
| Terraform | Existing independent root stacks and pinned tested provider versions, preserve existing state keys and verify native locking |
| Multi-client | Project registry and tenant isolation now, new-client onboarding and reusable versioned templates later |
| Secrets | Store references, never raw secret values in form payloads, AI prompts, Git or ordinary logs |
| Approval | Portal-independent policy enforcement. GitHub environment protection where supported by the repository plan |

**Cursor execution.** MCP exposes tools. The IDE operator initiates manual processing. Unattended processing of a submitted request requires the background CLI or SDK in phase 2. Verify current Cursor subscription and cost limits before enabling any background execution. No separate OpenAI API is needed for the initial IDE workflow.

## 3. System context and platform architecture

```mermaid
flowchart TD
  UI["Dashboard"] --> API["FastAPI and authorization"]
  IDE["Cursor IDE"] --> MCP["Private MCP tools"]
  MCP --> API
  API --> DB[("PostgreSQL queue and audit")]
  API --> DISC["Scoped inventory"]
  DB --> SSE["Filtered event replay"]
  SSE --> UI
  IDE --> W["Disposable source workspace"]
  W --> F["Offline validation"]
  F --> L["Local request commit"]
  L --> I{"Release gates passed?"}
  I -->|Yes| G["Protected source and workflow"]
  I -->|No| H["Hold external operation"]
  G --> P["Saved target plan"]
  P --> A{"Independent approval?"}
  A -->|Yes| V["Apply and verify"]
  A -->|No| H
```

Claude develops the platform. Cursor alone authors Terraform. The validation service inspects the exact submitted bytes. A trusted workflow controls deployment. Never provide model-visible state, credentials or deployment authority. The database drives lease and event state. Cursor pulls work when an operator starts a manual IDE session.

## 4. Dashboard-first development

Keep the portal usable while integrations are introduced. Use consistent mock records initially and mark them clearly as mock data. Replace them with API calls after the contracts are agreed. Do not create a button that pretends to deploy live infrastructure.

### 4.1 Navigation / page map

```mermaid
flowchart TB
  D["Dashboard"] --> P["Select SBE project"]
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
| Project dashboard | Project/account/environment selectors, connected integrations, stacks, open requests, deployment status | Create resource |
| Resource catalog | Existing stack types, new provider resource types, search/filter, compatibility and supported state | Choose resource type |
| Live inventory | AWS resource ID, name, region, account, environment, managed/unmanaged status, dependencies | Inspect or request change |
| Resource form | Required fields, advanced fields, conditional sections, existing/new choices, dependency selectors | Preview/submit request |
| Request details | Sanitized request summary, source target, lifecycle state, timestamps and history | Inspect changes |
| Code review | File paths, redacted changes, validation errors, policy findings | Authorize commit |
| Plan review | Add/change/destroy/replace counts, target account, commit SHA, affected resources | Approve or reject apply |
| Deployment runs | GitHub run link, step state, sanitized log, verification and error recovery | Inspect or retry eligible step |
| Project settings | Git URL, workflow repo/ID, account roles, environment mappings, credential references, MCP connection | Test/save configuration |
| Audit | Actor, project, account, commit, approval, plan ID, workflow run ID, outcome | Filter and export |

### 4.3 EC2 instance form

The UI should render applicable choices from a reviewed form definition. Display actual image provenance, compatibility and network consequences.

| Section | Inputs / behavior |
|---|---|
| Project target | Project, authorized AWS account, allowed region, environment |
| Identity | Name, instance count, tags |
| AMI | Search verified public/owned/shared images, actual AMI ID, owner, architecture, state, OS and creation date |
| Compute | Compatible instance types (architecture and AZ availability), tenancy and purchase options where supported |
| Network | Existing/new VPC, existing/new subnet, security groups, private/public IP, Elastic IP if applicable |
| Security group | Existing group or create group, inbound/outbound protocol, port range, CIDR/security-group sources, affected resources shown before editing shared rules |
| Access | Existing/new IAM instance profile, SSM access, permitted key-pair reference, IMDSv2 |
| Storage | EBS volume type, size, IOPS/throughput when applicable, encryption, KMS key, additional volumes, deletion behavior |
| Configuration | Startup script, monitoring, backup and termination-protection options |
| Secret references | Existing secret names/ARNs or separate secure secret-entry operation, actual values never sent to Cursor |
| Review | Cost-impact warning where available, missing dependencies, code-change scope and required approvals |

### 4.4 Dynamic form architecture

```mermaid
flowchart TD
  SCHEMA["Pinned Terraform provider schema and official docs"] --> RES["Reviewed form definition registry"]
  RULES["Project policies and module conventions"] --> RES
  RES --> ENGINE["Generic form renderer"]
  INV["Scoped inventory or marked fixture"] -->|Account/region filtered data| ENGINE
  ENGINE -->|Conditional inputs and dependencies| FORM["Resource configuration form"]
  FORM -->|Validated structured request| API["Backend validation"]
  API -->|Missing or incompatible| FORM
  API -->|Valid request| Q["Request queue"]
```

Provider schemas describe types, required fields and nested blocks. Use reviewed rules and authorized inventory for cross-field compatibility, permissions and quotas. Version the definitions and enable only reviewed resource types.

### 4.5 Subnet and security-group coverage

| Resource | Mandatory selection and review |
|---|---|
| Subnet | Verified VPC, target, available AZ, valid CIDR inside the VPC, non-overlap, selected route table and intended visibility. Preserve existing addresses. No automatic EKS or database attachment. |
| Security group | Selected VPC and group, direction, protocol, ports or applicable type/code, CIDR or referenced group, affected consumers and explicit impact review. Require a separate decision for a shared rule. |

## 5. Project configuration and multi-company design

### 5.1 Project registration model

One project record defines integrations and target routing. Never hardcode the SBE repository, AWS profile, GitHub owner, credentials or backend in application logic.

The following example uses placeholders. Do not store raw credentials.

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

These are illustrative targets. Actual source branches, backend keys and account IDs must be confirmed before execution.

### 5.2 Multi-client topology

```mermaid
flowchart TD
  REG["Authorized project registry"] --> SBE["SBE configuration"]
  REG --> NEW["Future client configuration"]
  SBE --> S["Own source and workflow"]
  SBE --> T["Own targets and audit"]
  NEW --> X["Separate source and workflow"]
  NEW --> Y["Separate targets and audit"]
  T --> ST["SBE roles and state"]
  Y --> XT["Client roles and state"]
```

Use this onboarding sequence for a future client.

1. Register client/project identity and verify authorization.
2. Connect source repo and the client's GitHub Actions repo, credentials, workflow IDs and runner configuration.
3. Register AWS accounts/regions/environments and verify IAM identity using STS and read-only discovery.
4. Select approved versioned Terraform baseline or onboard existing infrastructure code.
5. Create new client-specific backend infrastructure, if needed. Configure unique state keys, encryption, versioning, IAM and locking.
6. Select stacks, resolve dependencies, fill account/client values, validate generated code.
7. Test plan in permitted non-production account, approve deployment and verify results.

No SBE state, credentials, private domains, AMI IDs, existing AWS resource IDs or client-specific configuration may be copied into another client's project without authorization and independent validation.

### 5.3 Runtime data and routing

Local records store opaque account references. Resolve a real account, role, repository, branch, backend, region and workflow from a verified target at the trusted boundary. The YAML in §5.1 illustrates that resolved mapping. Browser-supplied identifiers are selectors only. A client change needs a new client plan even if Unified testing used identical code.

## 6. Cursor IDE and MCP integration

### 6.1 Manual flow

1. An authenticated web requester or a scoped Cursor session submits a reviewed schema with an idempotency key. Both use the same request service.
2. A manual Cursor session registers, selects an authorized pending request, claims it atomically and refreshes its session and lease. A trusted client handles credential transport.
3. Cursor reads sanitized context and changes only the assigned disposable workspace. The service checks the base and records verified file names and a reference to the diff.
4. The UI receives progress and the validation outcome over authenticated SSE. Failures return a bounded, typed diagnostic. Only Cursor corrects HCL. Review and retry obey the same authorization and lease rules.

The private endpoint is configurable. A loopback URL alone is insufficient authentication. Keep `SBE_MCP_TOKEN` outside Git and out of agent prompts. Use existing permitted environment injection with a supported client. Never print its value or overwrite a user's IDE configuration to get a test to pass.

### 6.2 Tool families

| Intent | Contract |
|---|---|
| Queue | `create_request`, `list_pending_requests` and `claim_request` enforce project and target access. The service records origin. |
| Context | `get_request_configuration`, `get_project_context`, `get_aws_inventory` and `get_terraform_schema` return reviewed metadata in scope. |
| Work | Session registration, heartbeat, progress, `submit_code_diff` and release/failure use current session, request, lease and epoch. The server owns allowed transitions. |
| Outcome | `get_deployment_result` returns a sanitized result only when connected, otherwise an explicit unavailable state. |

These are design intents. Reconcile names, schemas and the actual tool list against the current code and tests. Do not add unrestricted shell, raw file, secret, state, AWS mutation, auto-apply or arbitrary status tools.

### 6.3 Background execution

Reserve `background_agent` for J. Verify authentication, data-sharing authority, usage limits, cancellation, workspace disposal and recovery before enabling it. Keep manual mode operational. Do not replace Cursor with a Claude Terraform writer.

## 7. Terraform changes and repositories

### 7.1 Route a resource

| Evidence and intent | Allowed next step |
|---|---|
| Verified active Git binding and address, deployment unknown | A configuration-only Cursor modify request under S4. Show uncertainty. |
| Confirmed managed resource | Resolve the exact stack, address and base for a scoped modify request. |
| AWS observation without verified source ownership | Offer controlled import only. Require explicit mapping. Never create a duplicate. |
| New resource | Reuse a suitable approved stack or propose an independent root with a unique backend. |
| Conflicting or stale evidence | Refresh or hold the affected operation. Never infer ownership from tags or names. |

**EC2.** Create an EC2 instance where there is no dedicated EC2 root stack. Cursor may propose a new stack (for example, 17-ec2) with provider/backend declarations, variables, VPC remote-state access, a defined instance profile/security group policy, EC2 resources and outputs. It must reuse existing resources when selected. It must not invent a VPC, AMI, port or secret ID, or silently create a replacement for an existing resource.

**Subnet.** Add a subnet with a custom CIDR. The historical VPC module generated two public and two private subnets based on AZ indexes. If the current source still lacks named subnets, propose a one-time backward-compatible extension through Cursor. Preserve existing resource addresses/routes. Verify VPC CIDR containment, no overlap, valid AZ and route table. Do not automatically attach the new subnet to EKS/databases unless separately requested and planned.

### 7.2 Three separate Git decisions

- Use the verified `terraform-ui` checkout for the platform. A local platform commit is distinct from a request commit and a remote push.
- Stage F creates `req/<code>` only in a local, controlled fixture or authorized validation repository. Stage G promotes reviewed source through the authorized branch and PR policy. Respect stricter organization rules. An old manual preference never bypasses a required PR.
- Retain the verified source host. A protected automation repository can fetch an exact Bitbucket revision with repository-scoped credentials, or an approved GitHub revision. No automatic repository migration. Keep workflow code and IAM policy out of ordinary patches.
- Verify each environment's routing from configuration. Never bulk-copy account values, backend configuration or secrets between Unified and SBE. Existing application delivery remains separate.

## 8. Protected GitHub Actions execution

```mermaid
flowchart TD
  R["Authorized revision"] --> C["Verify workflow and target"]
  C --> P["OIDC plan role and STS"]
  P --> S["Encrypted saved plan"]
  S --> D{"Independent policy decision"}
  D -->|Rejected| X["Record rejection"]
  D -->|Approved| T{"Binding still valid?"}
  T -->|No| P
  T -->|Yes| A["OIDC apply role and STS"]
  A --> V["Apply saved plan and verify"]
  V --> E["Sanitized evidence and audit"]
```

- Trigger via workflow_dispatch and GitHub REST API. Record request ID, repository, workflow ID, source commit and GitHub run ID.
- Required workflow exists on the default branch of the workflow repository. The workflow ref and Terraform source commit are distinct controls.
- Protected workflow validates the input against the project registry. Never interpolate untrusted request values into shell commands or arbitrary filesystem paths.
- GitHub App installation credentials or appropriately scoped authentication for GitHub dispatch. If source remains in Bitbucket, use a separate repository-scoped source credential.
- Use OIDC with exact allowed organization/repository and branch/environment claims. OIDC trust claim format must be checked for the specific repository.
- Distinct plan/apply roles with least privilege. Preflight STS account verification before backend initialization and apply.
- Pin tested Terraform version and provider lockfiles. Keep equivalent supported runner platform/architecture and provider versions.
- Encrypt saved plan and restrict access. Plan and state may contain secrets. Do not put plan files in Git. Expose only sanitized summaries to the portal.
- Treat approval as bound to request, project, target account, backend, source commit, plan hash and expiry. Rerun plan/reapprove if stale or changed.
- Prevent parallel operations for the same account/backend/state key. Verify S3 native locking and keep an application-level queue. Do not cancel an in-flight apply because another request arrives.
- For private or CIDR-restricted EKS endpoints, choose a runner with approved network access and required Kubernetes permissions, e.g. a dedicated self-hosted runner if needed. Never open a private endpoint just to make a hosted runner work.
- Native GitHub deployment reviewer protection is plan-dependent for private repositories. Enforce portal approval independently and use native reviewers where available.
- Post-apply, inspect affected resource metadata and state safely. If a partial apply fails, investigate and generate a corrective plan rather than blindly retrying or rolling back.

The protected automation repository owns these proposed workflows.

```text
.github/workflows/
  terraform-validate.yml
  terraform-plan.yml
  terraform-apply.yml
  terraform-drift.yml             # later
  terraform-destroy.yml           # disabled by default. Separate policy
```

Dispatch plan only after the G entry checks in §17.13. Bind the workflow ref, source commit, target, region, state identity, request, saved artifact digest and expiry. Recheck permission, freshness, lock state and identity immediately before use. Reject replay. Keep the plan and any JSON rendering private. No self-approval by Claude, Cursor, a requester or a second AI persona. A valid decision must come from the independent policy and authorized principal.

## 9. Existing SBE Terraform stack dependencies

The December design records a historical ZIP with 16 roots, 125 .tf files and 51 backend/tfvars environment pairs. Rebuild the graph from the authorized revision before using it.

| Stack or prerequisite | Dependent stacks in the reported snapshot |
|---|---|
| 01 VPC | 02 EKS, 05 DocumentDB, 06 Aurora MySQL, 07 Aurora PostgreSQL, 08 ElastiCache Redis, 12 WordPress, 16 VPN |
| 12 WordPress | 06 Aurora MySQL |
| 02 EKS | 03 Karpenter, 04 ALB Ingress, 10 SQS, 11 Secrets Manager, 13 Monitoring, 14 Argo CD |
| 09 ECR, 14 Argo CD, application and Helm repositories | 15 application CodePipeline. These prerequisites were inferred from the old configuration. |

The first three rows reflect previously reported remote-state relationships. Verify runtime readiness separately, including healthy system nodes, network reachability and authorization. Never infer a live stack number or directory from the historical inventory.

### 9.1 SBE-specific gaps and readiness

| Gap observed in uploaded snapshot | SBE-first action |
|---|---|
| State bucket pattern includes sbe and us-east-1 | Preserve existing state mapping, no state migration. Parameterize future approved template separately. |
| Backend/profile values are local-profile based | Adapt runner credentials safely, preserve bucket/key and check the expected account. |
| No explicit account guard found in Terraform source | Enforce STS checks in protected runner and verified provider/backend constraints where appropriate. |
| Staging backend+tfvars present only for VPC, EKS and VPN | Verify current local staging branch, enable only valid configured stack/environment pairs. |
| create-cluster.sh / destroy-cluster.sh auto-approve, omit stacks and contain directory case mismatches | Do not reuse these scripts as the privileged deployment engine without remediation. |
| Eight stacks declare alarm_email and scripts pass root alarm.tfvars | Map stack-specific var files, verify current staging changes before planning. |
| Secret-version resources/data sources present in Secrets Manager, monitoring and Argo CD | Do not expose raw state/plan to portal or Cursor, audit secret-handling design separately. |
| VPC subnet generation is AZ-index based | Add optional named additional subnets in a deliberate code change, preserving addresses. |
| Generic EC2 root missing. VPN stack contains an EC2 use case | New dedicated root only if justified, use existing VPC and correct state key. |
| Existing 15-pipeline is for application delivery | Retain it. GitHub Actions is for Terraform platform deployment. |
| No Terraform GitHub Actions workflow was found in ZIP | Develop trusted workflows independently of AI-generated infrastructure source. |
| Live Git remote, account IDs, network and actual existing AWS resources not verified | Connection testing and read-only inventory are release prerequisites. |

## 10. Request lifecycle, failures and data

```mermaid
stateDiagram-v2
  [*] --> Pending
  Pending --> Claimed : Atomic lease
  Claimed --> Pending : Expire or release
  Claimed --> Failed : Record failure
  Claimed --> CodeReady : Register revision
  CodeReady --> NeedsCorrection : Validation failed
  NeedsCorrection --> Claimed : Authorized new attempt
  CodeReady --> Validated : Checks passed
  Validated --> CodeCommitted : Local commit
  CodeCommitted --> Planning : G gate and dispatch
  Planning --> AwaitingApproval : Saved plan
  Planning --> Failed : Plan failed
  AwaitingApproval --> Rejected : Denied
  AwaitingApproval --> Planning : Stale
  AwaitingApproval --> Applying : Independent approval
  Applying --> Verifying : Success
  Applying --> Failed : Investigate partial state
  Verifying --> Completed : Confirmed
  Verifying --> Failed : Mismatch
  Failed --> Pending : Authorized repair after reconciliation
  Completed --> [*]
  Rejected --> [*]
```

### 10.1 Records

Project memberships authorize project and target operations. Targets own stack mappings. Each request tracks its input, job attempts, leases, revisions and state history. Later stages bind runs, plan records, approvals and verification to that same identity. See §17.4 for local storage. An uncertain apply requires investigation and a fresh plan before a corrective operation. An application retry must never redispatch an uncertain apply.

### 10.2 API contract

Use the running FastAPI OpenAPI document and matching contract tests to settle precise routes, types and responses. Preserve the existing versioned project routes if found. Verify project and target listing, catalog and form schema, subnet validation, inventory, requests, agents, connections, audit and stream under `/api/v1`. For example, verify `/api/v1/projects/{slug}/requests` and `/api/v1/projects/{slug}/events/stream`. Route parameters never authorize a caller. Treat approve, reject, workflow runs and connection tests as gated capabilities until proven. Validate both origins against the same domain service.

## 11. Security and isolation

- Enforce tenant, repository, branch, AWS account, region, state path and role routing in the backend. Never accept arbitrary values from AI.
- Do not share a Cursor agent workspace, Git token, deployment role or plan artifact between clients.
- Do not grant the code agent raw secrets, apply-role credentials or access to unrestricted Terraform state.
- Existing secrets are represented by name/ARN references. If a new value is needed, accept it via a separate secured input path and use supported write-only/ephemeral mechanisms where applicable. Do not assume `sensitive=true` prevents storage.
- Harden generated code review against dangerous providers, modules, external data, provisioners, arbitrary scripts or workflow edits. Independently approve exceptions.
- Keep protected workflow source out of agent modification scope. Approval must not be a flag the user or agent can set arbitrarily.
- Enforce MFA or organization SSO/RBAC as available, audit, protected credentials, network restrictions, retention and backups.
- Allow a new client to disconnect integrations and revoke credentials. Isolate project data and retention policies.
- Disable destructive operations in the MVP unless separately authorized and reviewed.
- AI output and retrieved repository/tool content are untrusted inputs. Validate all proposed actions and patches.

## 12. Repository map

Use the current tree to verify `web/` (Next.js, React and TypeScript), `api/` (Python 3.12, FastAPI and Alembic), `api/app/mcp_server.py`, `db/init/`, `tests/fixtures/`, `scripts/`, `.cursor/` and `docker-compose.yml`. Keep the platform separate from client source. Do not create parallel `frontend/` and `backend/` trees to match an old illustration. This package reintroduces project instructions and task records. It contains no credential, state, live workflow or client Terraform code.

## 13. Original roadmap and pilot criteria

Use the three pilot scenarios with synthetic adapters in this assignment. The original eight-phase estimates are historical. The current order is §17.13. Forecast only from measured delivery and verified prerequisites.

### 13.1 First pilot scenarios

1. Create a private subnet with a chosen CIDR, AZ and route table in an existing UAT VPC. Verify no collateral resource replacement.
2. Create a dedicated EC2 stack with verified AMI, existing/private network, security rules, EBS and IAM options. Verify account, dependency outputs and new unique backend.
3. Modify one security-group port. Show all shared-group impact. Require explicit approval before changing a shared rule.

For genuine pilot acceptance, trace input, request, Cursor patch, validation, authorized revision, real plan, independent approval, exact saved apply and read-only verification. Begin with authorized Unified testing. Never apply to SBE from the testing-account plan.

### 13.2 Negative tests / definition of done

| Scenario | Expected outcome |
|---|---|
| Wrong caller account, source, branch or backend | Block before init or apply. |
| Overlapping CIDR or incompatible AMI, subnet or security group | Return a field-specific error before writing. |
| Required environment files or dependency outputs missing | No deployment. |
| Lost Cursor session or expired lease | Reclaim without duplicate execution. |
| Validation or policy failure | No push or apply of rejected changes. |
| Stale plan or changed commit | Generate a new plan and require an independent decision. |
| Shared security group | Show impact, deny broad ingress by default and require approval. |
| Secret entered into an ordinary field | Reject and redact from prompts, history, Git and output. |
| Concurrent changes to one state | Queue the second change without cancelling an active apply. |
| Private EKS endpoint unreachable | Stop the affected workflow. Use an approved network path. |
| Successful verification | Retain target, revision, approved plan identity, run reference and audit. |

## 14. External evidence before live use

Resolve the source host and revision, trusted workflow and runner, correct account and state mapping, role scope, branch policy, identities and eligible independent approvers. Verify the Cursor data permissions and network route. Record only opaque evidence references. Claude resolves project choices and continues other work if external facts are absent. No identity, approval or target may be fabricated.

## 15. Reference documentation

The 28 December source snapshot `unified-dev-cls-a-sbe-terraform-4f47dc59f44b.zip` is historical. The following reference list comes from that design. See the [current verification notes](docs/VALIDATION_SOURCES.md). Check relevant current primary documentation when implementing an integration.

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

## 16. Initial implementation instruction

The original dashboard-only instruction applied to A. On takeover, inspect current work first. Keep working functionality. Use the task register to close verified gaps.


## 17. Current requirements and backend design

This section consolidates the owner-supplied §§17.1–17.15. A requirement does not prove implementation. The local completion track in §18 lets the whole product be exercised with doubles while preserving real acceptance gates.

### 17.1 Mandatory requirements

Use a single create/modify service for dashboard and MCP with recorded origin. Record execution mode, sessions, requests, leases, jobs, attempts, changes, state history, events and audit. Cursor alone authors Terraform. Support manual IDE first, authenticated scoped SSE replay and automatic container restart. Startup and periodic reconciliation recover lost work. Stage B permits no live cloud, workflow or Terraform execution. Its UI remains mocked until C.

### 17.2 Backend topology

```mermaid
flowchart TD
  W["Next.js"] --> A["FastAPI and RBAC"]
  C["Manual Cursor"] --> M["Private MCP"]
  M --> A
  A --> Q["Request service"]
  R["Startup and recovery loop"] --> Q
  Q --> PG[("PostgreSQL 16")]
  O["One-shot migration job"] --> PG
  PG --> E["Project and target filtered SSE"]
  E --> W
```

### 17.3 Processes

| Process | Required behavior |
|---|---|
| db | Local PostgreSQL 16, restricted runtime role, separate migration owner, health check and restart unless stopped. |
| migrate | Upgrade to the single reviewed Alembic head. Seed only the disposable local demo. Exit successfully before API starts. |
| api | REST, SSE, MCP, health check, reconciliation on startup and every 15 seconds. Restart unless stopped. |
| web | Health check and automatic restart. Replace mock data progressively in C, D and E. |
| tests | Inspect the optional test profile. Never assume a removed Compose override is available. |

### 17.4 Database

Local base schema `0002_stage_b_schema` is historical. Validate the actual full revision graph before editing. Global `users` and project identities anchor project and target memberships. Scope business rows to a project. Use composite foreign keys for project-owned children. Inventory uses opaque account refs, targets, stacks and connection refs. Agents and sessions record mode and heartbeat. Requests carry origin, operation, stack, validated configuration, schema, input hash, version, fencing epoch and idempotency key. Persist job, attempt, lease, revision and deduplication records.

Keep `request_events` for transitions, `platform_events` for client replay and `audit_events` for accountability. In this design “event history” describes a purpose. Verify physical names before any migration. The runtime role owns no tables, has no DDL and no blanket DELETE. Review any existing narrow delete grant against the original no-delete baseline. Immutable tables reject UPDATE and DELETE through triggers and grants. Record the RLS decision before I closes. See [database rules](docs/design/database.md).

### 17.5 Request transactions

- Same scoped key and input return the same request. Same key and different normalized input return 409. Different actors or projects cannot retrieve another caller's result.
- Claim by compare-and-set on state version in one transaction with one active lease, one open job, one active attempt, state history, audit and replay event. Concurrent losers receive 409.
- Renew agent session and lease together. Every mutation checks caller, project, target, session, lease, epoch, version as applicable and expiry. Keep only a digest of the secret lease token.
- Progress is allowlisted and limited to 200 characters. A submitted change records a verified base, file names and diff reference. No patch bytes in the database. Finalize the coding attempt and lease atomically.
- Release returns Pending and closes work. Failure records Failed and closes work. Expiry closes lease and attempt, keeps one recoverable job open, returns Pending and records `lease.expired` once. Reclaim reuses that job with a new attempt and epoch. A failed request retry needs requester/admin authorization and no competing open job. Never repeat a cloud operation blindly.

### 17.6 Authorization

Resolve viewer, requester, approver, auditor and admin roles from server identity and project membership. A target grant applies only on that target. Return 404 for unknown or unauthorized project lookups and audit denials safely. Authenticate legacy target and subnet endpoints. Restrict MCP by configured projects and current database membership on every call. Filter list, detail, stream, export, audit, patch and replay operations consistently.

### 17.7 Authentication

Allow `SBE_AUTH_MODE=local_test` only with `APP_ENV=local`. Fail startup otherwise. Never trust an identity header supplied by the browser. Missing identity returns 401. Reserved OIDC mode returns 503 until an approved provider is implemented. A local fake IdP is isolated in the test profile and cannot enable production authentication.

### 17.8 Live synchronization

Use the versioned project SSE route. Map the replay cursor to the committed platform event ID. Check membership on connect, refresh authorization during the stream and filter by target on replay. Replay after `Last-Event-ID`, deduplicate client-side, avoid gaps at the replay/live boundary, and send a keep-alive comment every 15 seconds. Start with one-second polling. Preserve protocol if switching to database notifications. Cover created, agent connected/lost, claimed, progress, diff submitted, completed, failed, retry queued and lease expired events.

### 17.9 Deferred adapters

Manual IDE execution is active by design. Background mode, real role resolution, plan review, deployment results and workflow dispatch fail closed until configured. During local tests the inventory reader can use sanitized PostgreSQL snapshots. Use explicit test adapters and visible simulation labels. Keep real provider paths disabled in this run.

### 17.10 Security and audit

Protect denied access records, including unknown project, out-of-scope agent and stale lease. Keep raw secrets, state, binary plans and patches out of logs, prompts, ordinary API responses, replay and audit. Preserve pilot history. Restrict audit access to authorized administrators and auditors. See [credential policy](docs/design/secrets-and-credentials.md).

### 17.11 Persistence tests

Run on real, disposable PostgreSQL 16. Verify concurrent claims, both origins, lease expiry, fencing, restart recovery, SSE reconnect, project and target isolation, retry deduplication and append-only enforcement. Use a test-only loopback port such as 5433 when needed and free. No SQLite substitution. Do not reuse an existing developer volume.

### 17.12 Stage B boundary

Keep B local. Dashboard integration starts at C. No real AWS, Terraform planning/apply, GitHub execution, production identity, client source commit or Cursor background worker in B.

### 17.13 Stage roadmap and acceptance

| Stage | Target | Evidence and dependencies |
|---|---|---|
| A | Dashboard, resource catalog, settings, requests and EC2/subnet/SG forms | Verify existing UI before changing it. Label all demonstration data. |
| B | Database, API, auth, queue, replay and audit | A plus PostgreSQL 16 persistence tests. |
| C | Connect persistent requests, both origins and UI updates | B. Verify loading, empty, error, identity, event and reconnect states. |
| D | Boto3 reader boundary, Git discovery, inventory, selectors, modify and sync | B/C. Controlled snapshots and sample source. S4 applies. |
| E | Manual Cursor, sessions, scoped context, workspace, heartbeat, diff and recovery | D. Test simulated flows first. Genuine IDE evidence is separate. |
| F | Offline checks and idempotent local request branch | E simulation permits independent F.1–F.4. Full F5-3 needs genuine E. |
| I | Ongoing hardening and formal gate before live use | Close CSP, headers, pins, digests, secrets, RLS decision and security review before real AWS or deployment GitHub activity. |
| G | Protected source PR, workflow, plan, independent approval and exact apply | Real entry requires D, genuine E/F, I, S2, Q-D, routing, independent controls and account authority. |
| H | Three non-production pilots | G and verified first-change authority, never a transferred Unified plan. |
| J | Background Cursor, client onboarding, SSO and managed PostgreSQL | Real entry follows H and independently verified integration authority. |
| K | Self-service project configuration, targets, stacks and connections | Local UI after B/C contracts. Integrate D mappings as available. Live connections inherit I and their connector gates. |

The dependency sequence is A → B → C → D → E → F → G → H → J. I runs throughout. K is a parallel configuration track. When external tests are unavailable, implement and test independent components against local adapters through K. Keep dependent live wiring inactive. A simulated result can complete a local task only. Record “built, awaiting real test” for any stage whose required genuine evidence is absent.

### 17.14 Validation flow

1. Before any init, enforce authorized base, root and touched paths, file type and size, symlink/escape denial, trusted providers and modules, denylisted constructs and environment configuration. Run untrusted content only inside the sandbox.
2. Use a clean workspace, denied network, no credentials, limited CPU, RAM, process count, duration and bytes. Use pinned offline TFLint and Trivy configuration checks against base and proposed source. Keep the approved rule set outside the patch.
3. Use check-only `terraform fmt -check`. A trusted provider mirror, matching lockfile and pre-approved local modules must already be present before `terraform init -backend=false -input=false -lockfile=readonly`. No network fallback. Run `terraform validate`. These flags alone do not isolate a process.
4. Return bounded typed errors to Cursor for correction. Enforce retry and advisory-lock limits. Recheck base and patch digest before a single local `req/<code>` commit. Reconcile after interruption. Publish progress via SSE. No plan or apply in F. GitHub source push is G.
5. If the real offline validator cannot run, separately verify simulated orchestration and explicitly retain the missing binary or mirror check. Never silently convert a missing tool to success.

### 17.15 Deployment identity and configuration-only modify · S4

Verified source identity is the project, active repository connection, 40-hex revision, stack and Terraform address. Stage D reads no state and adds no mandatory tags. Permit a configuration-only request for this source with deployment status `unknown` or `not_verified`, without a cloud ID, observed run or proof of `not_deployed`. The request still needs F and G controls. Names and tags are hints. Report deployed, managed or not deployed only with sufficient evidence. Unmanaged AWS observations are import-only. Stage G may consume authorized sanitized state metadata. Never expose or store raw state.

## 18. Delegated project ownership and delivery

Aarav Mehta is the Claude Acting Owner, Senior Developer Lead and PM. Naina Kapoor is the independent Second Owner representing the user's intent every 20 minutes. They decide and correct project work without requesting user help, permission or intermediate decisions. [Mandate](OWNER_AUTHORITY.md) defines conditions. Neither represents an external deployment approver.

**Current assignment.** Complete application features through K using local doubles for all unavailable integrations. Run genuine local tests against the actual application, PostgreSQL, browser and eligible offline tools. Use explicit fake cloud, identity, GitHub Actions and Cursor endpoints with no live fallthrough. Real AWS accounts and other service credentials will not be provided. Never request them. This run authorizes no live client operation.

**Platform delivery.** After the complete local suite passes, publish reviewed project changes to the verified default branch of `bsarkarlabs-stack/terraform-ui` using existing authorized access and branch policy. This narrow platform-source delivery is separate from the product's live GitHub integration. Verify the remote revision and test a clean checkout after publication. If access is absent, rehearse against a local bare repository and keep remote delivery pending. No force push or branch creation by guesswork.

**Future live capability.** The owner delegates triggering real workflows only after all applicable gates, verified external access, independent approvals and an active real execution scope. Test doubles cannot satisfy any of them. Local success does not authorize transition to live mode.
