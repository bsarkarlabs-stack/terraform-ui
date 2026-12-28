import Link from "next/link";
import { Suspense } from "react";
import { EmptyState, LoadingState, MockNotice, PageHeader, TableWrap, UnknownProject } from "@/components/ui";
import { inventory, type InventoryItem } from "@/lib/mock-data";
import { lookupProject, projectInventory, projectTargets, targetLabel } from "@/lib/projects";

type SearchParams = Promise<{ project?: string; target?: string; type?: string }>;

const TYPE_LABEL: Record<InventoryItem["type"], string> = {
  vpc: "VPC",
  subnet: "Subnet",
  security_group: "Security group",
  instance: "EC2 instance",
};

export default function InventoryPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<LoadingState label="Loading inventory" />}>
      <InventoryContent searchParams={searchParams} />
    </Suspense>
  );
}

async function InventoryContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw, target = "", type = "" } = await searchParams;
  const found = lookupProject(raw);
  if (!("project" in found)) return <UnknownProject id={found.unknownId} />;
  const projectId = found.project.id;

  const targets = projectTargets(projectId);
  const all = projectInventory(projectId);
  const items = all.filter(
    (item) => (target === "" || item.targetId === target) && (type === "" || item.type === type),
  );

  return (
    <>
      <PageHeader
        title="Infrastructure inventory"
        mock
        subtitle={`Resources found in the accounts of ${found.project.name}. Use a row to start a change to it.`}
      />
      <MockNotice>
        This list is not read from AWS. Real discovery uses a read-only role (phase M0). Managed and not-managed labels are
        examples.
      </MockNotice>

      <form method="get" action="/inventory" aria-label="Filter inventory" className="panel" style={{ marginBottom: 16 }}>
        <input type="hidden" name="project" value={projectId} />
        <div className="form-grid">
          <div className="field">
            <label htmlFor="f-target">Target</label>
            <select id="f-target" name="target" defaultValue={target}>
              <option value="">All targets</option>
              {targets.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="f-type">Resource type</label>
            <select id="f-type" name="type" defaultValue={type}>
              <option value="">All types</option>
              {(Object.keys(TYPE_LABEL) as InventoryItem["type"][]).map((t) => (
                <option key={t} value={t}>
                  {TYPE_LABEL[t]}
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

      {all.length === 0 ? (
        <EmptyState title="Nothing discovered for this project">
          No inventory yet. Discovery is not connected.
        </EmptyState>
      ) : items.length === 0 ? (
        <EmptyState title="No resources match these filters">Change the filters above.</EmptyState>
      ) : (
        <TableWrap caption="Inventory">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Type</th>
                <th>Address or range</th>
                <th>Target</th>
                <th>Managed</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.id}>
                  <td>{item.name}</td>
                  <td>{TYPE_LABEL[item.type]}</td>
                  <td>{item.cidr}</td>
                  <td>{targetLabel(item.targetId)}</td>
                  <td>
                    <span className={`badge ${item.managed === "Terraform managed" ? "good" : "attention"}`}>
                      {item.managed}
                    </span>
                  </td>
                  <td>
                    {item.type === "vpc" ? (
                      <Link href="/catalog/subnet">Add a subnet</Link>
                    ) : (
                      <span className="hint">Modify: not connected</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      <p className="hint">{inventory.length} mock resources across all projects.</p>
    </>
  );
}
