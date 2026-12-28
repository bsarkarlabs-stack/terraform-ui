import { Suspense } from "react";
import { EmptyState, LoadingState, PageHeader, TableWrap, UnknownProject } from "@/components/ui";
import { lookupProject, projectTargets } from "@/lib/projects";

type SearchParams = Promise<{ project?: string }>;

export default function AccountsPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<LoadingState label="Loading accounts" />}>
      <AccountsContent searchParams={searchParams} />
    </Suspense>
  );
}

async function AccountsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const found = lookupProject(raw);
  if (!("project" in found)) return <UnknownProject id={found.unknownId} />;
  const targets = projectTargets(found.project.id);

  return (
    <>
      <PageHeader
        title="AWS accounts"
        mock
        subtitle={`Accounts and regions for ${found.project.name}. Account IDs here are placeholders. Real IDs come from the project registry.`}
      />

      <div className="notice">
        Role checks (STS identity and read-only discovery) are not run. They need the read-only role from the owner
        (phase M0, input I-2).
      </div>

      {targets.length === 0 ? (
        <EmptyState title="No AWS accounts for this project">
          Accounts are added in the project registry. This project has none yet.
        </EmptyState>
      ) : (
        <TableWrap caption="AWS accounts for this project">
          <table>
            <thead>
              <tr>
                <th>Target</th>
                <th>Account (placeholder)</th>
                <th>Region</th>
                <th>Environment</th>
                <th>Source branch</th>
                <th>Role check</th>
              </tr>
            </thead>
            <tbody>
              {targets.map((t) => (
                <tr key={t.id}>
                  <td>{t.label}</td>
                  <td>{t.accountLabel}</td>
                  <td>{t.region}</td>
                  <td>{t.environment}</td>
                  <td>{t.sourceBranch}</td>
                  <td>
                    <span className="badge attention">{t.roleStatus}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      {targets.length > 0 && (
        <p className="hint">
          <span className="button-disabled" aria-disabled="true" title="Needs the backend (phase B)">
            Add account (not connected)
          </span>
        </p>
      )}
    </>
  );
}
