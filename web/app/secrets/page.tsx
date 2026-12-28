import { Suspense } from "react";
import { Alert, EmptyState, LoadingState, PageHeader, TableWrap, UnknownProject } from "@/components/ui";
import { lookupProject, projectSecrets } from "@/lib/projects";

type SearchParams = Promise<{ project?: string }>;

export default function SecretsPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<LoadingState label="Loading secret references" />}>
      <SecretsContent searchParams={searchParams} />
    </Suspense>
  );
}

async function SecretsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const found = lookupProject(raw);
  if (!("project" in found)) return <UnknownProject id={found.unknownId} />;
  const refs = projectSecrets(found.project.id);

  return (
    <>
      <PageHeader
        title="Secrets"
        mock
        subtitle="References only: a name and where the value lives. Values are never stored, shown or sent to Cursor."
      />

      <Alert tone="info">
        The portal keeps references (names and ARNs), never secret values. A new value is entered through a separate,
        secured path that is not built yet. Rotation is shown as a status only.
      </Alert>

      {refs.length === 0 ? (
        <EmptyState title="No secret references for this project">
          References are added with the project settings (phase B). Nothing is stored here.
        </EmptyState>
      ) : (
        <TableWrap caption="Secret references">
          <table>
            <thead>
              <tr>
                <th>Reference name</th>
                <th>Stored in</th>
                <th>Used by</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {refs.map((s) => (
                <tr key={s.name}>
                  <td>
                    <code>{s.name}</code>
                  </td>
                  <td>{s.store}</td>
                  <td>{s.usedBy}</td>
                  <td>
                    <span className={`badge ${s.status === "Rotation due" ? "attention" : ""}`}>{s.status}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
    </>
  );
}
