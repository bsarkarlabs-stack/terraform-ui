import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { NewChangeForm } from "@/components/NewChangeForm";
import { EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { listInventory, listSelector, type SelectorOption } from "@/lib/api/inventory";
import { listTargets } from "@/lib/api/projects";
import { fetchCatalog, fetchResourceForm } from "@/lib/catalog-api";
import { resolveProject } from "@/lib/project-session";
import {
  inventoryTypeFor,
  isModifyChoice,
  modifyChoices,
  selectorKindFor,
  type SelectorKind,
} from "@/lib/selector-fields";
import type { SelectorValues } from "@/components/NewChangeForm";

// operation=modify with item=<inventory item id> starts a modify request from an inventory row (D.10-3).
type SearchParams = Promise<{
  project?: string;
  target?: string;
  type?: string;
  operation?: string;
  item?: string;
}>;

// The main flow (C4-7): choose a target and an enabled resource type, fill in the form, and create a request.
// The API keeps the request, and the Cursor Agent makes the Terraform change from it.
export default function NewChangePage(props: Parameters<typeof NewChangeContent>[0]) {
  return (
    <Streamed>
      <NewChangeContent {...props} />
    </Streamed>
  );
}

async function NewChangeContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw, target: targetParam, type: typeParam, operation, item } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") {
    return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  }
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") {
    return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;
  }

  const slug = resolved.project.slug;
  const [targets, catalog] = await Promise.all([listTargets(slug), fetchCatalog()]);
  if (!targets.ok) {
    if (targets.kind === "not_found" || targets.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="Targets could not be loaded. Try again in a moment." />;
  }
  // A project with no targets cannot take a change. It gets its own empty state, not a form-load error.
  const noTargets = targets.data.length === 0;
  const enabledTypes = catalog.ok ? catalog.data.items.filter((i) => i.state === "enabled") : [];
  const target = targets.data.find((t) => t.key === targetParam) ?? targets.data[0];
  const resourceType = enabledTypes.find((i) => i.resource_type === typeParam) ?? enabledTypes[0];
  const form = resourceType ? await fetchResourceForm(resourceType.resource_type) : null;
  const formReady = form && form.ok && target && resourceType ? form.data : null;

  // Selectors replace typed IDs where a selector exists (D.10-3). Values come from the API's inventory only.
  const kinds = formReady
    ? [...new Set(formReady.fields.map((f) => selectorKindFor(f.name)).filter((k): k is SelectorKind => k !== null))]
    : [];
  const selectorResults = target
    ? await Promise.all(kinds.map((kind) => listSelector(slug, target.key, kind)))
    : [];
  const selectors: SelectorValues = {};
  kinds.forEach((kind, index) => {
    const result = selectorResults[index];
    const options: SelectorOption[] | null = result?.ok ? result.data.options : null;
    selectors[kind] = options;
  });

  // The modify selector lists the inventory items the portal shows as managed, computed on the server (D.10-3).
  const inventoryType = resourceType ? inventoryTypeFor(resourceType.resource_type) : null;
  const inventory =
    target && inventoryType ? await listInventory(slug, { target: target.key, resource_type: inventoryType }) : null;
  const choices = inventoryType === null ? [] : inventory?.ok ? modifyChoices(inventory.data.items) : null;
  const initialOperation = operation === "modify" ? "modify" : "create";
  const initialItemId =
    initialOperation === "modify" && item && inventory?.ok && isModifyChoice(inventory.data.items, item) ? item : null;

  return (
    <>
      <PageHeader
        title="New change"
        subtitle={`Project ${resolved.project.name}. Describe the change here. The Cursor Agent makes the Terraform change, and its diff comes back to this portal.`}
      />

      {!noTargets && (
        <form method="get" action="/requests/new" aria-label="Choose target and resource type" className="panel" style={{ marginBottom: 16 }}>
          <input type="hidden" name="project" value={slug} />
          <div className="grid-2">
            <div className="field">
              <label htmlFor="f-target">Target</label>
              <select id="f-target" name="target" defaultValue={target?.key ?? ""}>
                {targets.data.map((t) => (
                  <option key={t.key} value={t.key}>
                    {t.label} ({t.environment})
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="f-type">Resource type (enabled)</label>
              <select id="f-type" name="type" defaultValue={resourceType?.resource_type ?? ""}>
                {enabledTypes.map((i) => (
                  <option key={i.resource_type} value={i.resource_type}>
                    {i.resource_type}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <p>
            <button className="btn secondary" type="submit">
              Show form
            </button>
          </p>
        </form>
      )}

      {noTargets ? (
        <EmptyState title="No targets yet" action={{ href: `/accounts?project=${encodeURIComponent(slug)}`, label: "Open AWS accounts" }}>
          A change needs a target. A target appears once an AWS account is connected by reference.
        </EmptyState>
      ) : !catalog.ok ? (
        <ErrorState title="The platform API is not reachable, so the enabled types cannot be listed.">
          Start the stack with docker compose up -d, then reload.
        </ErrorState>
      ) : enabledTypes.length === 0 ? (
        <EmptyState title="No resource type is enabled yet">
          Enable a type in the catalog before a change can be requested.
        </EmptyState>
      ) : !form || !form.ok || !target ? (
        <ErrorState title="The form for this resource type could not be loaded. Try again in a moment." />
      ) : (
        <section aria-labelledby="change-form">
          <h2 id="change-form">Change details</h2>
          <NewChangeForm
            slug={slug}
            targetKey={target.key}
            targetLabel={`${target.label} (${target.environment})`}
            form={form.data}
            selectors={selectors}
            modifyChoices={choices}
            initialOperation={initialOperation}
            initialItemId={initialItemId}
          />
        </section>
      )}
    </>
  );
}
