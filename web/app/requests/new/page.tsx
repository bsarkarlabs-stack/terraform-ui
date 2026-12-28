import Link from "next/link";
import { Suspense } from "react";
import { ErrorState, LoadingState, PageHeader, UnknownProject } from "@/components/ui";
import { fetchCatalog } from "@/lib/catalog-api";
import { lookupProject, projectHref, projectTargets } from "@/lib/projects";

type SearchParams = Promise<{ project?: string; target?: string }>;

export default function NewChangePage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<LoadingState label="Loading the new change form" />}>
      <NewChangeContent searchParams={searchParams} />
    </Suspense>
  );
}

// Where each resource type is created today. Only the subnet form has a reviewed page of its own.
const ROUTE_FOR_TYPE: Record<string, string> = {
  aws_subnet: "/catalog/subnet",
};

async function NewChangeContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw, target: targetParam } = await searchParams;
  const found = lookupProject(raw);
  if (!("project" in found)) return <UnknownProject id={found.unknownId} />;
  const projectId = found.project.id;
  const targets = projectTargets(projectId);
  const selected = targets.find((t) => t.id === targetParam);
  const catalog = await fetchCatalog();

  return (
    <>
      <PageHeader
        title="New change"
        mock
        subtitle="Three steps: choose the target, choose create or modify, choose the resource type. Submitting needs the database step (D3), so nothing is sent yet."
      />

      <section aria-labelledby="step1">
        <h2 id="step1">1. Target</h2>
        {targets.length === 0 ? (
          <p>No targets in this project. Add one in AWS accounts first.</p>
        ) : (
          <ul className="plain-list">
            {targets.map((t) => (
              <li key={t.id}>
                <Link
                  href={projectHref(`/requests/new?target=${encodeURIComponent(t.id)}`, projectId)}
                  aria-current={selected?.id === t.id ? "true" : undefined}
                >
                  {t.label}
                </Link>{" "}
                <span className="hint">({t.environment})</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="step2">
        <h2 id="step2">2. Create or modify</h2>
        <div className="grid-2">
          <div className="panel">
            <strong>Create a new resource</strong>
            <p className="hint">Pick a resource type below.</p>
          </div>
          <div className="panel">
            <strong>Modify an existing resource</strong>
            <p className="hint">
              Start from the inventory row. <Link href={projectHref("/inventory", projectId)}>Open inventory</Link>. Modify
              is not connected yet.
            </p>
          </div>
        </div>
      </section>

      <section aria-labelledby="step3">
        <h2 id="step3">3. Resource type (enabled in the catalog)</h2>
        {!catalog.ok ? (
          <ErrorState title="The platform API is not reachable, so the enabled types cannot be listed.">
            Start the stack with docker compose up -d, then reload.
          </ErrorState>
        ) : (
          <ul className="plain-list">
            {catalog.data.items
              .filter((i) => i.state === "enabled")
              .map((i) => (
                <li key={i.resource_type}>
                  <Link href={ROUTE_FOR_TYPE[i.resource_type] ?? `/catalog/${i.resource_type}`}>{i.resource_type}</Link>
                  <span className="hint"> (temporary prompt builder for this type)</span>
                </li>
              ))}
          </ul>
        )}
      </section>

      <div className="notice warn" style={{ marginTop: 20 }}>
        Create request is disabled. It waits for the database (D3) and the web-to-API step (D4). Until then the forms only
        preview the change or build a prompt for Cursor.
      </div>
      <p>
        <span className="button-disabled" aria-disabled="true">
          Create request (not connected)
        </span>
      </p>
    </>
  );
}
