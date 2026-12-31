import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { Alert, EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { listSecrets } from "@/lib/api/secrets";
import { featureEnabled } from "@/lib/features";
import { resolveProject } from "@/lib/project-session";
import { SecretWriteForm } from "./SecretWriteForm";

type SearchParams = Promise<{ project?: string }>;

// Secret references only: a name and a fingerprint, never the value (B.8, I03-A).
export default function SecretsPage(props: Parameters<typeof SecretsContent>[0]) {
  return (
    <Streamed>
      <SecretsContent {...props} />
    </Streamed>
  );
}

async function SecretsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const inputOn = await featureEnabled("secret_input");
  const listed = inputOn ? await listSecrets(resolved.project.slug) : null;

  return (
    <>
      <PageHeader title="Secrets" subtitle="Where this project's secrets are kept. Only references are shown, never values." />
      {!inputOn && (
        <Alert tone="info">
          Secret input is off. This page lists no form, and the platform never stores secret values in ordinary fields.
        </Alert>
      )}
      {inputOn && listed && !listed.ok && (
        <ErrorState title="Secret references could not be loaded. Try again in a moment." />
      )}
      {inputOn && listed?.ok && listed.data.length === 0 && (
        <EmptyState title="No secret references yet">Store a value with the write-only form. Only the fingerprint is kept on this page.</EmptyState>
      )}
      {inputOn && listed?.ok && listed.data.length > 0 && (
        <TableWrap caption="Secret references">
          <table>
            <thead>
              <tr>
                <th>Reference</th>
                <th>Fingerprint</th>
                <th>Value</th>
              </tr>
            </thead>
            <tbody>
              {listed.data.map((item) => (
                <tr key={item.name}>
                  <td>
                    <code>{item.name}</code>
                  </td>
                  <td>
                    <code>{item.fingerprint}</code>
                  </td>
                  <td>
                    <span className="redacted" aria-label="Value redacted">
                      Redacted: never shown
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
      {inputOn && <SecretWriteForm slug={resolved.project.slug} />}
    </>
  );
}
