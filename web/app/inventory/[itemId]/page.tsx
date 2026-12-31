import Link from "next/link";
import { notFound } from "next/navigation";
import type { ReactNode } from "react";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { Alert, DefinitionList, EmptyState, ErrorState, PageHeader } from "@/components/ui";
import {
  getImportEligibility,
  getInventoryItem,
  getItemImpact,
  type InventoryItem,
  type ItemImpact,
} from "@/lib/api/inventory";
import {
  DEPLOYMENT_LABELS,
  evidenceOf,
  freshnessOf,
  isImportOnly,
  isItemId,
  labelOf,
  OWNERSHIP_LABELS,
  RESOURCE_TYPE_LABELS,
  safeText,
  SOURCE_LABELS,
  utcTime,
} from "@/lib/inventory-view";
import { resolveProject } from "@/lib/project-session";
import { stateLabel } from "@/lib/request-view";
import { catalogTypeFor, isModifyChoice } from "@/lib/selector-fields";

type Params = Promise<{ itemId: string }>;
type SearchParams = Promise<{ project?: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status

// One inventory item (D04): where its data comes from, how old it is, the allowed next step, and what a change to it
// would also touch. Unknown stays unknown: nothing on this page claims that an item is unused.
export default async function InventoryItemPage({ params, searchParams }: { params: Params; searchParams: SearchParams }) {
  const { itemId } = await params;
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;
  if (!isItemId(itemId)) notFound();

  const slug = resolved.project.slug;
  const [found, impact, eligibility] = await Promise.all([
    getInventoryItem(slug, itemId),
    getItemImpact(slug, itemId),
    getImportEligibility(slug, itemId),
  ]);
  if (!found.ok) {
    if (found.kind === "not_found") notFound(); // also an item of another project or of a target the caller cannot see
    if (found.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="This inventory item could not be loaded. Try again in a moment." />;
  }
  const item = found.data;
  const freshness = freshnessOf(item);

  return (
    <>
      <p>
        <Link href={`/inventory?project=${encodeURIComponent(slug)}&target=${encodeURIComponent(item.target)}`}>
          Back to inventory
        </Link>
      </p>
      <PageHeader
        title={item.name === null ? item.identifier : safeText(item.name)}
        subtitle={`${labelOf(RESOURCE_TYPE_LABELS, item.resource_type)} in ${item.target}`}
        actions={<span className={`badge ${freshness.tone}`}>{freshness.label}</span>}
      />
      {freshness.note && (
        <Alert tone="warn">
          <strong>{freshness.label}:</strong> {freshness.note}{" "}
          <Link href={`/inventory?project=${encodeURIComponent(slug)}&target=${encodeURIComponent(item.target)}`}>
            Refresh the inventory
          </Link>{" "}
          before you rely on it.
        </Alert>
      )}

      <h2>Where this data comes from</h2>
      <DefinitionList items={provenance(item)} />

      <h2>Next step</h2>
      <NextStep
        slug={slug}
        item={item}
        importStatus={eligibility.ok ? eligibility.data.status : null}
        importMessage={eligibility.ok ? eligibility.data.message : null}
      />

      <h2>What a change would also touch</h2>
      {impact.ok ? (
        <Impact slug={slug} item={item} impact={impact.data} />
      ) : (
        <ErrorState title="The impact could not be loaded. Treat it as unknown and try again in a moment." />
      )}
    </>
  );
}

function provenance(item: InventoryItem): [string, ReactNode][] {
  const file = item.attributes.source_file;
  return [
    ["Evidence", evidenceOf(item)],
    ["Observed", utcTime(item.observed_at)],
    ["Observed by refresh", <code key="run">{item.observed_run_id}</code>],
    ["AWS account reference", safeText(item.account_ref)],
    ["Region", safeText(item.region)],
    ["Identifier", <code key="id">{item.identifier}</code>],
    ["Terraform address", item.terraform_address ? <code key="address">{item.terraform_address}</code> : "Not in Terraform"],
    ["Stack", item.stack ?? "None"],
    ["Source file", file ? safeText(file) : "None"],
    ["Source revision", item.source_revision ? <code key="revision">{item.source_revision}</code> : "None"],
    ["Source", labelOf(SOURCE_LABELS, item.source_status)],
    ["Deployment", labelOf(DEPLOYMENT_LABELS, item.deployment_status)],
    ["Ownership", labelOf(OWNERSHIP_LABELS, item.ownership_status)],
  ];
}

function NextStep({
  slug,
  item,
  importStatus,
  importMessage,
}: {
  slug: string;
  item: InventoryItem;
  importStatus: string | null;
  importMessage: string | null;
}) {
  const type = catalogTypeFor(item.resource_type);
  if (type !== null && isModifyChoice([item], item.id)) {
    const query = new URLSearchParams({ project: slug, target: item.target, type, operation: "modify", item: item.id });
    return (
      <p>
        <Link href={`/requests/new?${query.toString()}`}>Request a change</Link>. Check the impact below first.
      </p>
    );
  }
  if (isImportOnly(item)) {
    return (
      <>
        <p>
          <span className="badge neutral">Import only</span> This item was seen in AWS and has no verified Terraform source, so
          it cannot be changed from here. A controlled import needs an explicit stack and address.
        </p>
        {importStatus === "eligible" ? (
          <p>It meets the conditions for a controlled import.</p>
        ) : (
          <p>
            It cannot be imported now: {importMessage ?? "the import check could not be loaded"}.
          </p>
        )}
      </>
    );
  }
  return <p>No change can be requested for this item yet. Refresh the inventory, or check its Terraform source.</p>;
}

function Impact({ slug, item, impact }: { slug: string; item: InventoryItem; impact: ItemImpact }) {
  const users = impact.declared_users_read ? impact.declared_users : null;
  const moreUsers = (impact.declared_user_count ?? 0) - (users?.length ?? 0);
  const moreRequests = impact.open_request_count - impact.open_requests.length;
  return (
    <>
      {impact.sharing === "shared" ? (
        <Alert tone="warn">
          <strong>Shared:</strong> a change here also affects what is listed below. There can be more: the platform does not
          read which AWS resources use this item.
        </Alert>
      ) : (
        <Alert tone="info">
          <strong>Sharing unknown:</strong> the platform does not read which AWS resources use this item, so other resources can
          depend on it.
        </Alert>
      )}

      {item.resource_type === "security_group" && (
        <>
          <h3>Terraform resources that name this group</h3>
          {users === null ? (
            <p>Not known. The Terraform source does not list users for this item.</p>
          ) : users.length === 0 ? (
            <p>No resource in the same stack names it directly. Other stacks and indirect use are not checked.</p>
          ) : (
            <ul className="plain-list">
              {users.map((user) => (
                <li key={user}>
                  <code>{user}</code>
                </li>
              ))}
              {moreUsers > 0 && <li>and {moreUsers} more</li>}
            </ul>
          )}
        </>
      )}

      <h3>Other targets that list this item</h3>
      {impact.other_targets.length === 0 ? (
        <p>None that you can open in this project.</p>
      ) : (
        <ul className="plain-list">
          {impact.other_targets.map((target) => (
            <li key={target}>{target}</li>
          ))}
        </ul>
      )}

      <h3>Open change requests that use this item</h3>
      {impact.open_requests.length === 0 ? (
        <p>None that you can open in this project.</p>
      ) : (
        <ul className="plain-list">
          {impact.open_requests.map((request) => (
            <li key={request.code}>
              <Link href={`/requests/${encodeURIComponent(request.code)}?project=${encodeURIComponent(slug)}`}>{request.code}</Link>
              {` · ${request.operation} ${request.resource_type} · ${request.target} · ${stateLabel(request.state)}`}
            </li>
          ))}
          {moreRequests > 0 && <li>and {moreRequests} more</li>}
        </ul>
      )}
    </>
  );
}
