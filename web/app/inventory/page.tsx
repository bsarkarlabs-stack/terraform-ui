import Link from "next/link";
import { DiscoveryRunButton } from "@/components/DiscoveryRunButton";
import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { Alert, EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { listDiscoveryRuns, listInventory, type InventoryItem } from "@/lib/api/inventory";
import { listTargets } from "@/lib/api/projects";
import {
  DEPLOYMENT_LABELS,
  DEPLOYMENT_STATUSES,
  displayState,
  inventoryQuery,
  labelOf,
  OWNERSHIP_LABELS,
  OWNERSHIP_STATUSES,
  parseInventoryFilters,
  RESOURCE_TYPE_LABELS,
  RESOURCE_TYPES,
  SOURCE_LABELS,
  SOURCE_STATUSES,
  stateTone,
  targetDiscovery,
  verifiedItem,
} from "@/lib/inventory-view";
import { resolveProject } from "@/lib/project-session";
import { catalogTypeFor, modifyChoices } from "@/lib/selector-fields";

type SearchParams = Promise<{
  project?: string;
  target?: string;
  resource_type?: string;
  source_status?: string;
  deployment_status?: string;
  ownership_status?: string;
}>;

export default function InventoryPage(props: Parameters<typeof InventoryContent>[0]) {
  return (
    <Streamed>
      <InventoryContent {...props} />
    </Streamed>
  );
}

// The inventory of the project's targets (D.10-1). Items come from the API, which checks membership and scope.
// The Stage D pending panel stays for a target until a real discovery run has succeeded for that target.
async function InventoryContent({ searchParams }: { searchParams: SearchParams }) {
  const params = await searchParams;
  const resolved = await resolveProject(params.project);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  const filters = parseInventoryFilters(params);
  const [targets, runs, items] = await Promise.all([
    listTargets(slug),
    listDiscoveryRuns(slug),
    listInventory(slug, inventoryQuery(filters)),
  ]);
  for (const result of [targets, runs, items]) {
    if (!result.ok) {
      if (result.kind === "not_found" || result.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
      return <ErrorState title="The inventory could not be loaded. Try again in a moment." />;
    }
  }
  const targetList = targets.ok ? targets.data : [];
  const runList = runs.ok ? runs.data.runs : [];
  // DEF-10: a row shows Deployed or Managed only with verified evidence (verifiedItem). The raw rows still decide the
  // modify link, because a configuration-only change needs no AWS run (S4).
  const rawRows = items.ok ? items.data.items : [];
  const rows = rawRows.map((item) => verifiedItem(item, runList));
  const labelFor = new Map(targetList.map((t) => [t.key, `${t.label} (${t.environment})`]));
  const pending = targetList
    .filter((t) => filters.target === "" || t.key === filters.target)
    .map((t) => ({ key: t.key, label: labelFor.get(t.key) ?? t.key, discovery: targetDiscovery(t.key, runList) }))
    .filter((p) => !p.discovery.succeeded);
  // Only these rows can start a modify request (D.10-3). The same rule as the new change form's selector.
  const eligible = new Set(modifyChoices(rawRows).map((choice) => choice.id));

  return (
    <>
      <PageHeader
        title="Inventory"
        subtitle="Resources in this project's AWS accounts, and how each one relates to Terraform. Each status is shown on its own."
      />

      {pending.map((p) => (
        <Alert key={p.key} tone="warn">
          <strong>Discovery for {p.label}:</strong> {p.discovery.reason} Until a discovery run succeeds for this target, its
          inventory is not complete and nothing here is confirmed against AWS.
          <DiscoveryRunButton
            slug={slug}
            targetKey={p.key}
            label={p.label}
            disabled={runList.some((run) => run.target === p.key && run.status === "running")}
          />
        </Alert>
      ))}

      <form method="get" action="/inventory" aria-label="Filter inventory" className="panel" style={{ marginBottom: 16 }}>
        <input type="hidden" name="project" value={slug} />
        <div className="grid-2">
          <div className="field">
            <label htmlFor="f-target">Target</label>
            <select id="f-target" name="target" defaultValue={filters.target}>
              <option value="">All targets</option>
              {targetList.map((t) => (
                <option key={t.key} value={t.key}>
                  {labelFor.get(t.key)}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="f-resource-type">Resource type</label>
            <select id="f-resource-type" name="resource_type" defaultValue={filters.resourceType}>
              <option value="">All types</option>
              {RESOURCE_TYPES.map((type) => (
                <option key={type} value={type}>
                  {RESOURCE_TYPE_LABELS[type]}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="f-source-status">Source status</label>
            <select id="f-source-status" name="source_status" defaultValue={filters.sourceStatus}>
              <option value="">All</option>
              {SOURCE_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {SOURCE_LABELS[s]}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="f-deployment-status">Deployment status</label>
            <select id="f-deployment-status" name="deployment_status" defaultValue={filters.deploymentStatus}>
              <option value="">All</option>
              {DEPLOYMENT_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {DEPLOYMENT_LABELS[s]}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="f-ownership-status">Ownership status</label>
            <select id="f-ownership-status" name="ownership_status" defaultValue={filters.ownershipStatus}>
              <option value="">All</option>
              {OWNERSHIP_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {OWNERSHIP_LABELS[s]}
                </option>
              ))}
            </select>
          </div>
        </div>
        <p>
          <button className="btn secondary" type="submit">
            Apply filters
          </button>
        </p>
      </form>

      {rows.length === 0 ? (
        <EmptyState title="No inventory items match these filters">
          Items appear after a discovery run for their target. Nothing is marked as deployed without a verified match.
        </EmptyState>
      ) : (
        <>
          <p className="hint">
            {rows.length} {rows.length === 1 ? "item" : "items"} shown.
          </p>
          <TableWrap caption="Inventory items">
            <table>
              <thead>
                <tr>
                  <th>Type</th>
                  <th>Name</th>
                  <th>Identifier</th>
                  <th>Target</th>
                  <th>Terraform address</th>
                  <th>State</th>
                  <th>Deployment</th>
                  <th>Ownership</th>
                  <th>Source</th>
                  <th>Observed</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((item) => (
                  <InventoryRow key={item.id} item={item} changeHref={changeHref(slug, item, eligible)} />
                ))}
              </tbody>
            </table>
          </TableWrap>
        </>
      )}

      <h2>State meanings</h2>
      <ul className="plain-list">
        <li>
          <strong>Deployed</strong>: Terraform defines it and AWS has a verified match.
        </li>
        <li>
          <strong>Not deployed</strong>: Terraform defines it, and a successful AWS scan found no match.
        </li>
        <li>
          <strong>Unmanaged</strong>: AWS has it and no Terraform definition does.
        </li>
        <li>
          <strong>Terraform-defined</strong>: Terraform defines it; no other status applies yet.
        </li>
        <li>
          <strong>Pending</strong>: a discovery run has not finished.
        </li>
        <li>
          <strong>Unverified</strong>: the platform cannot confirm a status. It is never treated as deployed.
        </li>
      </ul>
    </>
  );
}

// The new change form, opened on the modify path with this item chosen (D.10-3). Null when the item cannot be changed.
function changeHref(slug: string, item: InventoryItem, eligible: Set<string>): string | null {
  const type = catalogTypeFor(item.resource_type);
  if (type === null || !eligible.has(item.id)) return null;
  const query = new URLSearchParams({ project: slug, target: item.target, type, operation: "modify", item: item.id });
  return `/requests/new?${query.toString()}`;
}

function InventoryRow({ item, changeHref }: { item: InventoryItem; changeHref: string | null }) {
  const state = displayState(item);
  return (
    <tr>
      <td>{labelOf(RESOURCE_TYPE_LABELS, item.resource_type)}</td>
      <td>{item.name ?? "No name"}</td>
      <td>
        <code>{item.identifier}</code>
        {changeHref && (
          <>
            {" "}
            <Link href={changeHref}>Request a change</Link>
          </>
        )}
      </td>
      <td>{item.target}</td>
      <td>{item.terraform_address ? <code>{item.terraform_address}</code> : "Not in Terraform"}</td>
      <td>
        <span className={`badge ${stateTone(state)}`}>{state}</span>
      </td>
      <td>{labelOf(DEPLOYMENT_LABELS, item.deployment_status)}</td>
      <td>{labelOf(OWNERSHIP_LABELS, item.ownership_status)}</td>
      <td>{labelOf(SOURCE_LABELS, item.source_status)}</td>
      <td>{item.observed_at.slice(0, 16).replace("T", " ")}</td>
    </tr>
  );
}
