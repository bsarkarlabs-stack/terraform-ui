import { Suspense } from "react";
import { Alert, ErrorState, LoadingState, PageHeader, TableWrap } from "@/components/ui";
import { integrationCatalog } from "@/lib/mock-data";
import { checkMcpEndpoint } from "@/lib/integration-api";

export default function IntegrationsPage() {
  return (
    <>
      <PageHeader
        title="Integrations"
        subtitle="Cursor and MCP, source repository, GitHub Actions and sign-in. Only the MCP row is checked live; the others are not connected yet."
      />
      <Suspense fallback={<LoadingState label="Checking the MCP endpoint" />}>
        <McpSection />
      </Suspense>

      <h2>Other integrations</h2>
      <TableWrap caption="Integration status">
        <table>
          <thead>
            <tr>
              <th>Integration</th>
              <th>Status</th>
              <th>Note</th>
            </tr>
          </thead>
          <tbody>
            {integrationCatalog
              .filter((i) => i.id !== "mcp")
              .map((i) => (
                <tr key={i.id}>
                  <td>{i.name}</td>
                  <td>
                    <span className="badge attention">{i.status}</span>
                  </td>
                  <td>{i.note}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </TableWrap>
    </>
  );
}

async function McpSection() {
  const check = await checkMcpEndpoint();
  return (
    <>
      <h2>Cursor MCP server (sbe-infrastructure)</h2>
      {!check.ok ? (
        <ErrorState title="The MCP endpoint is not reachable.">
          Start the stack with docker compose up -d. The Cursor agent cannot claim requests until the API answers.
        </ErrorState>
      ) : check.tokenRequired ? (
        <Alert tone="success">
          Reachable (HTTP {check.status}). The endpoint asks for the bearer token, as it should. The token itself is not
          checked or shown here.
        </Alert>
      ) : (
        <Alert tone="warn">
          Reachable (HTTP {check.status}), but the endpoint did not ask for a token. Check the server configuration before
          using it.
        </Alert>
      )}
      <div className="panel">
        <p>
          Cursor reads the token from its own environment variable (<code>SBE_MCP_TOKEN</code>). The project file{" "}
          <code>.cursor/mcp.json</code> holds the reference, never the value. Activity is written to{" "}
          <code>work/_activity.log</code>.
        </p>
      </div>
    </>
  );
}
