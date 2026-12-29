# Official HashiCorp Terraform MCP server (Stage E.21)

Status: configuration and documentation only, on branch `agent/dev-01/stage-e21-hashicorp-mcp`. Not merged. The image
is **not pinned yet**, and nothing here has been pulled, run or verified against a live server.

## 1. Purpose and the two servers

Cursor Agent uses two MCP servers with separate jobs:

| Server name | Provider | Job |
|---|---|---|
| `sbe-infrastructure` | this platform (`api/`, `/mcp/`) | project context, AWS inventory, requests, leases, progress, diff submission |
| `terraform` | official HashiCorp Terraform MCP server | provider documentation, resource argument reference, module discovery, version references |

The HashiCorp server answers documentation questions only. It never plans, applies, or touches a workspace, and the
platform never calls it.

## 2. Image (placeholder, must be pinned)

- Source: the official HashiCorp Terraform MCP server image (`hashicorp/terraform-mcp-server`). The owner approves the
  source at Stage E setup.
- **Placeholder:** `hashicorp/terraform-mcp-server@sha256:PLACEHOLDER-PIN-DIGEST-IN-STAGE-E-SETUP` in
  `docker-compose.hashicorp-mcp.yml`. Stage E setup replaces it with the verified digest of the chosen release, and
  the tag is recorded next to it. Until then the image cannot be pulled, which is the intended fail-closed state.
- Never use `latest` or an untagged reference.
- The exact tool names and flags come from the official reference for the pinned release
  (developer.hashicorp.com/terraform/mcp-server/reference). They are checked at setup and not assumed from a
  third-party listing.

## 3. Scope rules (config)

| Rule | How it is enforced in the config |
|---|---|
| Public registry tools only | `command: ["--toolsets", "registry"]` |
| `registry-private` and `terraform` toolsets off | not in the command; the health check fails if they appear |
| HCP Terraform operations disabled | no `TFE_TOKEN` in the service; `ENABLE_TF_OPERATIONS` never set; no `environment` block |
| No platform token to this server | the service has no `environment` block, so `SBE_MCP_TOKEN` is not passed to it |
| No ports, stdio only | no `ports` key |
| Hardening | `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges`, `/tmp` as tmpfs, `restart: "no"` |

HCP Terraform is not a deployment dependency, and nothing in the platform calls it.

## 4. Environment variable names

Names only. No value is written to any file in this repository.

| Name | Where | Rule |
|---|---|---|
| `SBE_MCP_TOKEN` | Cursor, `sbe-infrastructure` entry (`.cursor/mcp.json` uses `${env:SBE_MCP_TOKEN}`) | passed by reference, never a literal |
| `TFE_TOKEN` | not used | must not be set for this server (HCP operations off) |
| `ENABLE_TF_OPERATIONS` | not used | must stay unset (HCP operations off) |

The HashiCorp server itself needs no environment variable for the registry toolset. If the owner decides it must sit
behind a token, the token is passed by reference only (`SBE_MCP_TOKEN` name with no value), and this document is
updated first.

## 5. Docker run line (Cursor, stdio)

Written with the pinned digest once Stage E setup supplies it. Shape only:

```
docker run -i --rm --read-only --cap-drop ALL --security-opt no-new-privileges:true hashicorp/terraform-mcp-server@sha256:<PINNED-DIGEST> --toolsets registry
```

The `--toolsets registry` flag and the absence of `ENABLE_TF_OPERATIONS` and `TFE_TOKEN` must be confirmed against the
pinned release reference before the real test (T-E-real-04).

## 6. Health check (offline)

`bash scripts/check-hashicorp-mcp.sh` reads files only. It makes no network call, pulls no image, and starts no
container. It checks:

1. `docker-compose.hashicorp-mcp.yml` parses as YAML and has a `terraform-mcp` service.
2. The image is not `latest` or untagged. A placeholder prints a warning, which stays until the digest is pinned.
3. The command uses `--toolsets registry` only, with no `terraform` or `registry-private` toolset.
4. No `TFE_TOKEN` or `TFE_*` variable is set, and `ENABLE_TF_OPERATIONS` is not set to a true value.
5. The documented environment variable names listed in section 4 appear in this document.

It prints check names and results only, never a token or a value.

## 7. Tests (file-only, no network)

`api/tests/contract/test_hashicorp_mcp_config.py`, run from `api/`:
`.venv\Scripts\python.exe -m pytest tests/contract/test_hashicorp_mcp_config.py -q`.
They cover the compose checks (T-E21-01), `.cursor/mcp.json` containing no literal secret (T-E21-02), the rule text
(T-E21-03), and the version-constraint rule on a fixture diff (T-E21-04). The second `terraform` server entry in
`.cursor/mcp.json` is not added by this task (see section 9).

## 8. Version and lock rules

Generated code must match the provider constraints in the source repository and its `.terraform.lock.hcl`. The
Cursor Agent may read version information. It must not change a provider or module version. A version change is a
separate owner-approved request. Stage F rejects a normal diff that changes `required_providers`, the lock file, or a
module `version` line. The Cursor rule file `.cursor/rules/hashicorp-terraform-mcp.mdc` states these rules.

## 9. Open items and decisions

- **Image digest (blocking for any real run):** replace the placeholder with the verified digest and tag. Owner
  approves the image source.
- **Tool list (E21-3):** confirm the tool names and the `--toolsets` flag against the pinned release reference.
  Do not assume names from third-party listings.
- **`.cursor/mcp.json` second entry (Tech Lead decision):** the `terraform` server entry is not in `.cursor/mcp.json`
  yet, because that file is outside this task's ownership. The entry, when added, uses only `${env:...}` references.
- **`docs/setup/cursor-mcp.md` (E.11):** the setup page should show both servers. Not written by this task.
- **`.cursor/rules/sbe-platform.mdc` (E21-6):** the HashiCorp rules live in the new rule file. The Tech Lead decides
  whether `sbe-platform.mdc` also points to them.
- **Token for the HashiCorp server (owner):** this design gives it no platform token. Confirm that choice.
- **Real test (T-E-real-04, owner setup):** Cursor asks the terraform MCP for `aws_instance` arguments, and the answer
  matches the pinned provider schema.
