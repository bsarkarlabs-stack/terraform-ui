# Dynamic resource catalog (proposed, waiting for owner review)

> **Status (28 Dec 2026):** built with provisional defaults (see docs/decisions.md, section "Dynamic catalog: provisional choices"). Snapshot 5.100.0, catalog API, generic form preview, MCP get_terraform_schema. Owner review still wanted for O-4 and O-5.


Status: PROPOSED. No code yet. Owner decides the open points in section 6 before implementation.

Owner request (28 Dec 2026): the portal must not hardcode resources. If the owner wants EC2, EKS, or a new AWS resource that AWS just launched, that resource should appear on the page and get a form, without a code change to the portal.

## 1. Problem today

- `web/app/catalog/page.tsx` has a fixed list of four rows. Only the subnet row has a form.
- The subnet form is written by hand (`web/app/catalog/subnet/page.tsx`, `web/components/SubnetForm.tsx`, `web/lib/subnet-hcl.ts`). Its checks run on the API (`web/app/catalog/subnet/actions.ts` calls it; the rules are in `api/app/domain/subnet_validation.py`). There is no `web/lib/subnet-validation.ts` in the repo.
- Adding EC2 or EKS today means writing a new page, new validation and new HCL by hand. That is the work the platform is meant to remove.

## 2. Proposed approach (simple version)

**Source of truth: the Terraform AWS provider schema, at a pinned provider version.**

- Run `terraform providers schema -json` against a pinned `hashicorp/aws` version. This gives every resource type, its arguments, types, required or optional flags and descriptions. It needs no AWS credentials. (To be verified in the first step of this work; not yet run.)
- The schema is stored as a generated snapshot in the repo (`api/app/registry/provider_schema/aws-<version>.json`), so the API does not download anything at runtime.
- When AWS adds a resource in a new provider version, the owner upgrades the pinned version in a reviewed commit. The new resource then shows up in the catalog. No portal code change.

**Curated layer on top (what the owner sees).**

- Each resource type has a state: `discovered` (in the schema, not yet enabled), `enabled` (has a form and validation rules), or `blocked` (on the deny-list, e.g. IAM and KMS, per `terraform-validation`).
- Only `enabled` resources get a form. New resources arrive as `discovered` and appear in a "New from AWS provider X.Y.Z" section. The owner turns one on. This keeps "new resource shows up" and "owner reviews before anyone can request it" both true.
- Form fields are generated from the schema: required arguments first. Optional arguments are shown only if they are on that resource's allow-list. This avoids a 200-field form for EKS.
- Each enabled resource has a small spec: family (EC2, EKS, networking, ...), form fields, a validation list, and the HCL template. Generic checks (name pattern, no secrets, deny-list) apply to all.

**API shape (new endpoints, read-only):**

- `GET /api/v1/catalog/resources?state=enabled|discovered|blocked` returns the list with family, state and provider version.
- `GET /api/v1/catalog/resources/{type}/form` returns the form fields (name, type, required, description, allowed values if any).
- The web page renders the list and the form from these two responses. The web does not hardcode fields.

**Where the same data is used later:**

- Cursor reads the same schema through the `get_terraform_schema` MCP tool (phase M2). One source, two users.
- Validation (`terraform validate`, tflint, policy scan) uses the same provider version.

## 3. What this does NOT do (on purpose, to keep it simple)

- It does not generate forms for every optional argument of every resource. Allow-lists per resource do that.
- It does not let a user pick any resource type. Only `enabled` ones can become a request.
- It does not run AWS API calls to build the catalog. The catalog comes from the schema. Checking what already exists in AWS is a separate, read-only step (section 4).
- It does not replace the Terraform HCL review. Every generated change still goes through plan, approval and apply (M3 to M5).

## 4. "What is already built?" (the second half of the owner's request)

- The question "what is built in AWS and what is not" needs a read-only inventory of the target account: EC2 instances, EKS clusters, subnets, and so on.
- This is `get_aws_inventory` in the MCP tool list, served by a read-only AWS client (phase 02, T-1.5). It needs the UAT account details (M0 input I-2) and a read-only role.
- Until those inputs exist, the catalog can say "exists in AWS: unknown", not "no".
- Real AWS calls are not made in the mock phase. Owner decision D-mock still applies.

## 5. Work order (after owner review)

1. Confirm the provider version pin and the schema snapshot process (T-1.12).
2. Schema loader and snapshot for one provider version, with a unit test that the snapshot is valid JSON and has `aws_instance` and `aws_eks_cluster` (T-1.13).
3. Catalog API: list and form endpoints, states from a small YAML file of enabled resources (T-1.14).
4. Web catalog page reads the API. Shows families, states, and a "New from AWS provider" section (T-1.15).
5. Generic form renderer from the schema, reusing the subnet form's validation pattern (T-1.16).
6. Enable two resources as a proof: EC2 instance (`aws_instance`) and EKS cluster (`aws_eks_cluster`) (T-1.17).
7. Tests (see phase 02): a disabled resource cannot be requested (400), a `blocked` resource is refused, a new provider version adds `discovered` items without changing enabled ones.

## 6. Open decisions for the owner (not locked)

| # | Question | Recommendation |
|---|---|---|
| O-1 | Show every AWS resource as `discovered`, or only the ones you name? | Show all as `discovered`; you enable them. |
| O-2 | Which AWS provider version is the pin? The fixture uses `~> 5.0`. | Pick the latest 5.x or 6.x that your team uses. Upgrades are reviewed commits. |
| O-3 | EKS: one cluster resource only, or a full stack (cluster, node group, IAM roles)? | Start with the cluster only. IAM is on the deny-list, so a full stack needs a separate review. |
| O-4 | Which resources are on the deny-list in addition to IAM and KMS? | Owner to list. |
| O-5 | Do you want the form to show "exists in AWS" from a read-only inventory now, or later? | Later (needs UAT account details, I-2). |

## 7. Tests to add (IDs are proposals, to be added to `.claude/tasks/TEST_PLAN.md`)

Design labels only. The executable test IDs are T1-09 to T1-13 in `.claude/tasks/02-portal-form.md` (lines 47 to 51); this list uses DYN-01 to DYN-05 so the two sets do not clash. See Known drift below.

- DYN-01 Catalog lists a resource type from the snapshot as `discovered` by default (test ID T1-09).
- DYN-02 A `discovered` resource has no form and cannot be requested. The form route answers 403 (test ID T1-10).
- DYN-03 A `blocked` resource (IAM role) cannot be enabled or requested (test ID T1-11).
- DYN-04 Form fields for an enabled resource match the schema's required arguments (test ID T1-12).
- DYN-05 Changing the provider snapshot version adds new `discovered` items and changes no `enabled` item (test ID T1-13).

## Known drift

- **Refusal status for a `discovered` type.** This doc said 400. The code answers 403 on the form route: `api/app/registry/catalog.py` line 91 (`CatalogError(403, ...)` when the state is not `enabled`), and `api/tests/contract/test_api_catalog.py` line 63 asserts 403. An unknown type is 404 (`catalog.py` lines 86 and 89). `.claude/tasks/02-portal-form.md` T1-10 says "403, not 400". The status code for the create-request route was not checked for this doc, so the "cannot be requested" status there is not stated.
- The DYN IDs are not in `TEST_PLAN.md` and are not test IDs. Work-order item IDs in section 5 (T-1.12 to T-1.17) were left unchanged; they are not checked against the phase files.

## 8. Risks

- Schema size: the AWS provider schema is large. The snapshot must be stored compressed or trimmed to the fields used. (To check in step 2.)
- Descriptions in the schema can be long and can contain Markdown. Render as plain text.
- A provider upgrade can rename or remove arguments. The `enabled` spec must be checked against the new snapshot in CI (later, M3).
