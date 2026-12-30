# HashiCorp Terraform MCP (optional)

Decision D-010, task N03. The `sbe-infrastructure` MCP server is mandatory. The HashiCorp server is an optional,
read-only reference for public registry provider and module documentation.

## Status

- Off by default. `docker-compose.yml` does not include or depend on it, and `.cursor/mcp.json` does not list it.
- Image digest is a placeholder, so the service cannot start yet. Pinning needs a reviewed digest for an approved
  release. This is pending: nothing has been pulled or run.
- Tests only read files. They use no network, Docker image or token.

## Limits

- Toolsets: `registry` only. No `terraform` or `registry-private` toolset.
- HCP Terraform operations stay disabled: no `TFE_TOKEN`, no other `TFE_*` variable and no `ENABLE_TF_OPERATIONS`
  is passed to the container.
- No ports, volumes or environment. Read-only filesystem, all capabilities dropped.
- It never receives `SBE_MCP_TOKEN`; that variable belongs to the `sbe-infrastructure` entry only.
- Agent behaviour: `.cursor/rules/hashicorp-terraform-mcp.mdc`.

## Enabling (not verified)

1. Replace the placeholder in `docker-compose.hashicorp-mcp.yml` with the reviewed digest.
2. Add a local, uncommitted `terraform` entry to your Cursor MCP settings that runs over stdio:
   `docker compose -f docker-compose.hashicorp-mcp.yml run --rm -T terraform-mcp`
3. A real run needs outbound access to the public registry. Confirm the transport and toolset flag against the
   pinned release before relying on it.

Offline config check: `bash scripts/check-hashicorp-mcp.sh`.
