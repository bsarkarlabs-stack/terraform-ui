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
  evidenceOf,
  freshnessOf,
  inventoryQuery,
  isImportOnly,
  isSharedGroup,
  itemHref,
  labelOf,
  OWNERSHIP_LABELS,
  OWNERSHIP_STATUSES,
  parseInventoryFilters,
  RESOURCE_TYPE_LABELS,
  RESOURCE_TYPES,
  safeText,
  SOURCE_LABELS,
  SOURCE_STATUSES,
  stateTone,
  targetDiscovery,
  targetRefresh,
  utcTime,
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
  // Switching project keeps the target filter in the URL. A target that this project does not have (or that the caller
  // cannot see) is not a missing project, so it gets its own answer and no rows.
  if (filters.target !== "" && targets.ok && !items.ok && items.kind === "not_found") {
    return (
      <EmptyState
        title="This target is not in this project"
        action={{ href: `/inventory?project=${encodeURIComponent(slug)}`, label: "Show all targets" }}
      >
        The target filter does not match a target you can open here.
      </EmptyState>
    );
  }
  for (const result of [targets, items]) {
    if (!result.ok) {
      if (result.kind === "not_found" || result.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
      return <ErrorState title="The inventory could not be loaded. Try again in a moment." />;
    }
  }
  // The refresh state is read apart from the rows. When it cannot be read, the rows still show (with their own
  // freshness labels) and the page says the refresh state is unknown. No refresh is offered and no run is assumed.
  if (!runs.ok && (runs.kind === "not_found" || runs.kind === "forbidden")) return <UnknownOrForbidden id={slug} />;
  const refreshKnown = runs.ok;
  const targetList = targets.ok ? targets.data : [];
  const runList = runs.ok ? runs.data.runs : [];
  // The rows are the API's rows as they are. The modify link is decided from them too (S4).
  const rows = items.ok ? items.data.items : [];
  const labelFor = new Map(targetList.map((t) => [t.key, `${t.label} (${t.environment})`]));
  const shown = targetList
    .filter((t) => filters.target === "" || t.key === filters.target)
    .map((t) => ({
      key: t.key,
      label: labelFor.get(t.key) ?? t.key,
      discovery: targetDiscovery(t.key, runList),
      refresh: targetRefresh(t.key, runList),
    }));
  // Without the refresh state, neither "not started" nor "refresh available" is true, so no panel or button is shown.
  const pending = refreshKnown ? shown.filter((p) => !p.discovery.succeeded) : [];
  const ready = refreshKnown ? shown.filter((p) => p.discovery.succeeded) : [];
  // Only these rows can start a modify request (D.10-3). The same rule as the new change form's selector.
  const eligible = new Set(modifyChoices(rows).map((choice) => choice.id));

  return (
    <>
      <PageHeader
        title="Inventory"
        subtitle="Resources in this project's AWS accounts, and how each one relates to Terraform. Each status is shown on its own."
      />

      {!refreshKnown && (
        <Alert tone="warn">
          <strong>Refresh status could not be loaded.</strong> The rows below are what the platform returned. Whether a
          refresh is running, and when the last good one finished, is unknown. Try again in a moment.
        </Alert>
      )}

      {pending.map((p) => (
        <div key={p.key} style={{ marginBottom: 16 }}>
          <Alert tone="warn">
            <strong>Discovery for {p.label}:</strong> {p.discovery.reason} Until a discovery run succeeds for this target, its
            inventory is not complete and nothing here is confirmed against AWS.
          </Alert>
          {/* The start message is its own status. Nesting the button in the warn alert made two nodes match that text. */}
          <DiscoveryRunButton
            key={`${slug}:${p.key}`}
            slug={slug}
            targetKey={p.key}
            label={p.label}
            disabled={p.refresh.running}
          />
        </div>
      ))}

      {/* D04: a target that has data can be refreshed too. A failed refresh keeps the data and says how old it is. */}
      {ready.map((p) => {
        const button = (
          <DiscoveryRunButton
            key={`${slug}:${p.key}`}
            slug={slug}
            targetKey={p.key}
            label={p.label}
            action="Refresh inventory"
            disabled={p.refresh.running}
          />
        );
        const lastGood = p.refresh.lastGood === null ? "unknown" : utcTime(p.refresh.lastGood);
        return p.refresh.problem === null ? (
          <div key={p.key} className="panel" style={{ marginBottom: 16 }}>
            <strong>Refresh for {p.label}:</strong> last good refresh {lastGood}.
            {button}
          </div>
        ) : (
          <div key={p.key} style={{ marginBottom: 16 }}>
            <Alert tone="warn">
              <strong>Refresh for {p.label}:</strong> the last refresh{" "}
              {p.refresh.outcome === "failed" ? "failed" : "was incomplete"}: {p.refresh.problem}. The last good refresh was{" "}
              {lastGood}. Items it did not confirm again are marked Stale.
            </Alert>
            {button}
          </div>
        );
      })}

      {/* The key resets the uncontrolled selects when the project or a filter changes without a page load. */}
      <form
        key={JSON.stringify([slug, filters])}
        method="get"
        action="/inventory"
        aria-label="Filter inventory"
        className="panel"
        style={{ marginBottom: 16 }}
      >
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
                  <th>Next step</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((item) => (
                  <InventoryRow
                    key={item.id}
                    item={item}
                    detailHref={itemHref(slug, item.id)}
                    changeHref={changeHref(slug, item, eligible)}
                  />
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
        <li>
          <strong>Current, Incomplete or Stale</strong>: whether the latest refresh confirmed the row. A stale row is older data.
        </li>
        <li>
          <strong>Import only</strong>: seen in AWS with no verified Terraform source. It cannot be changed from here.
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

function InventoryRow({
  item,
  detailHref,
  changeHref,
}: {
  item: InventoryItem;
  detailHref: string;
  changeHref: string | null;
}) {
  const state = displayState(item);
  const freshness = freshnessOf(item);
  const name = item.name === null ? "No name" : safeText(item.name);
  return (
    <tr>
      <td>{labelOf(RESOURCE_TYPE_LABELS, item.resource_type)}</td>
      <td>
        {name}
        {isSharedGroup(item) && (
          <>
            {" "}
            <span className="badge attention">Shared</span>
          </>
        )}
      </td>
      <td>
        <code>{item.identifier}</code>
      </td>
      <td>{item.target}</td>
      <td>{item.terraform_address ? <code>{item.terraform_address}</code> : "Not in Terraform"}</td>
      <td>
        <span className={`badge ${stateTone(state)}`}>{state}</span>
      </td>
      <td>{labelOf(DEPLOYMENT_LABELS, item.deployment_status)}</td>
      <td>{labelOf(OWNERSHIP_LABELS, item.ownership_status)}</td>
      <td>{labelOf(SOURCE_LABELS, item.source_status)}</td>
      <td>
        {utcTime(item.observed_at)} <span className={`badge ${freshness.tone}`}>{freshness.label}</span>
        <div className="hint">{evidenceOf(item)}</div>
        {freshness.note && <div className="hint">{freshness.note}</div>}
      </td>
      <td>
        {changeHref && (
          <div>
            <Link href={changeHref}>Request a change</Link>
          </div>
        )}
        {isImportOnly(item) && <span className="badge neutral">Import only</span>}{" "}
        <Link href={detailHref} aria-label={`Source and impact of ${name}`}>
          Source and impact
        </Link>
      </td>
    </tr>
  );
}
