import Link from "next/link";
import { Suspense } from "react";
import { LoadingState, TableWrap } from "@/components/ui";
import { fetchCatalog, type CatalogItem, type CatalogState } from "@/lib/catalog-api";
import { DISCOVERED_PAGE_SIZE, STATE_LABEL, catalogHref, matchesQuery } from "@/lib/catalog-view";

type SearchParams = Promise<{ state?: string; q?: string }>;

function isState(value: string | undefined): value is CatalogState {
  return value === "discovered" || value === "enabled" || value === "blocked";
}

// Data is read inside Suspense so Cache Components can prerender the shell (Next 16 rule).
export default function CatalogPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<LoadingState label="Loading the catalog" />}>
      <CatalogContent searchParams={searchParams} />
    </Suspense>
  );
}

async function CatalogContent({ searchParams }: { searchParams: SearchParams }) {
  const { state: rawState, q = "" } = await searchParams;
  const view: CatalogState = isState(rawState) ? rawState : "enabled";
  const result = await fetchCatalog();

  return (
    <>
      <h1>Resource catalog</h1>
      <p className="subtitle">
        Read from the pinned AWS provider schema. A new resource type from a provider upgrade appears here as
        &quot;discovered&quot;, and it stays unavailable until it is enabled.
      </p>

      {!result.ok ? (
        <p role="alert">The platform API is not reachable. Try again in a moment.</p>
      ) : (
        <CatalogBody
          providerVersion={result.data.provider_version}
          items={result.data.items}
          view={view}
          query={q}
        />
      )}
    </>
  );
}

function CatalogBody({
  providerVersion,
  items,
  view,
  query,
}: {
  providerVersion: string;
  items: CatalogItem[];
  view: CatalogState;
  query: string;
}) {
  const counts = {
    enabled: items.filter((i) => i.state === "enabled").length,
    discovered: items.filter((i) => i.state === "discovered").length,
    blocked: items.filter((i) => i.state === "blocked").length,
  };
  const inView = items.filter((i) => i.state === view && matchesQuery(i.resource_type, query));
  const shown = view === "discovered" ? inView.slice(0, DISCOVERED_PAGE_SIZE) : inView;

  return (
    <>
      <p className="subtitle">
        AWS provider {providerVersion} (pinned). Enabled: {counts.enabled}. Discovered: {counts.discovered}. Blocked:{" "}
        {counts.blocked}.
      </p>

      <nav aria-label="Catalog views">
        <ul>
          <li>
            <Link href="/catalog">Enabled ({counts.enabled})</Link>
          </li>
          <li>
            <Link href="/catalog?state=discovered">Discovered ({counts.discovered})</Link>
          </li>
          <li>
            <Link href="/catalog?state=blocked">Blocked ({counts.blocked})</Link>
          </li>
        </ul>
      </nav>

      <h2>{STATE_LABEL[view]}</h2>

      {view === "discovered" && (
        <form method="get" action="/catalog">
          <input type="hidden" name="state" value="discovered" />
          <label>
            Search type name <input name="q" defaultValue={query} />
          </label>{" "}
          <button type="submit">Search</button>
          {inView.length > shown.length && (
            <p>
              Showing {shown.length} of {inView.length}. Narrow the search to see more.
            </p>
          )}
        </form>
      )}

      {shown.length === 0 ? (
        <p>
          Nothing to show in this view.
          {query !== "" && (
            <>
              {" "}
              <Link href={`/catalog?state=${view}`}>Clear search</Link>
            </>
          )}
        </p>
      ) : (
        <TableWrap caption="Resource types">
        <table>
          <thead>
            <tr>
              <th>Resource type</th>
              <th>Required fields</th>
              <th>Description (from provider)</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((item) => {
              const href = catalogHref(item.resource_type, item.state);
              return (
                <tr key={item.resource_type}>
                  <td>{href ? <Link href={href}>{item.resource_type}</Link> : item.resource_type}</td>
                  <td>{item.required.length > 0 ? item.required.join(", ") : "none listed"}</td>
                  <td>{item.description || "No description in the provider schema."}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        </TableWrap>
      )}
    </>
  );
}
