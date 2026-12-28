# Phase M0: discovery, repos, OIDC test

Goal: know the real starting point before writing any platform code. No AWS writes.
Blocked by: I-1, I-2, I-3 (owner inputs). Tasks that do not need them can start.

## Tasks

- [x] T-0.1 Create private GitHub repo `bsarkarlabs-stack/terraform-ui` (done)
- [ ] T-0.2 Push planning files to `terraform-ui` main (in progress with this commit)
- [ ] T-0.3 Create automation repo (name to confirm with owner); owner-only write; no branch protection
- [ ] T-0.4 Locate Terraform source (I-1): path or ZIP; check if on Bitbucket; list the 16 root stacks
- [ ] T-0.5 Read-only UAT inventory (I-2): VPCs, subnets, route tables, AMIs (names only), security groups; save as a sanitised markdown note in `docs/inventory-uat.md` with real IDs masked
- [ ] T-0.6 Create read-only discovery role in UAT (owner does this; platform only records the role ARN in the registry)
- [ ] T-0.7 OIDC test workflow in automation repo: print `sub`, `aud`; record in `docs/oidc-claims.md`
- [ ] T-0.8 Confirm Cursor plan and data-sharing permission (I-3); record in `docs/decisions.md`
- [ ] T-0.9 Confirm migration decision for Terraform source (Bitbucket to GitHub) (I-1); record decision

## Tests

- [ ] T0-01 Read-only role can list VPCs, subnets, route tables, AMIs; cannot create or delete
- [ ] T0-02 `sts get-caller-identity` returns the expected UAT account ID
- [ ] T0-03 OIDC test workflow prints the real `sub` claim; value recorded
- [ ] T0-04 Trust policy with a wrong `sub` is refused

## Done when

- Inventory note exists with masked IDs
- OIDC claim format recorded
- I-1 to I-4 answered and written into `docs/decisions.md`

## Log

(record date, test ID, result, and output note here)
