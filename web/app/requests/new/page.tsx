import { Streamed } from "@/components/Streamed";
import { ForbiddenState, UnknownOrForbidden } from "@/components/ApiStates";
import { ChoiceGate } from "@/components/ChoiceGate";
import { NewChangeForm } from "@/components/NewChangeForm";
import { EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { listInventory, listSelector } from "@/lib/api/inventory";
import { listTargets } from "@/lib/api/projects";
import { fetchCatalog, fetchResourceForm } from "@/lib/catalog-api";
import { catalogHref } from "@/lib/catalog-view";
import { projectQuery, resolveProject } from "@/lib/project-session";
import { canCreateRequest } from "@/lib/roles";
import {
  inventoryTypeFor,
  isModifyChoice,
  modifyChoices,
  selectorKindFor,
  type SelectorKind,
} from "@/lib/selector-fields";
import type { SelectorValues } from "@/components/NewChangeForm";
import { listVpcs } from "../../../lib/api/subnets";
import { changeFields } from "../../../lib/change-payload";

// operation=modify with item=<inventory item id> starts a modify request from an inventory row (D.10-3).
type SearchParams = Promise<{
  project?: string;
  target?: string;
  type?: string;
  operation?: string;
  item?: string;
}>;

const OWN_FORM_TYPES: readonly string[] = ["aws_subnet", "aws_security_group"];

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
  // Viewers and auditors can reach this URL directly. They get the forbidden state, not a form that cannot be sent.
  if (!canCreateRequest(resolved.project.role)) return <ForbiddenState what="create a change request" />;
  const [targets, catalog] = await Promise.all([listTargets(slug), fetchCatalog()]);
  if (!targets.ok) {
    if (targets.kind === "not_found" || targets.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="Targets could not be loaded. Try again in a moment." />;
  }
  // A project with no targets cannot take a change. It gets its own empty state, not a form-load error.
  const noTargets = targets.data.length === 0;
  const enabledTypes = catalog.ok ? catalog.data.items.filter((i) => i.state === "enabled") : [];
  const target = targets.data.find((t) => t.key === targetParam) ?? targets.data[0];
  // A present type that is not enabled must not fall back to another enabled type (D-027). An absent type still
  // opens the first enabled type, so the chooser has a form to show.
  const resourceType = typeParam
    ? enabledTypes.find((i) => i.resource_type === typeParam)
    : enabledTypes[0];
  const typeNotEnabled = Boolean(typeParam) && catalog.ok && enabledTypes.length > 0 && resourceType === undefined;
  const form = resourceType ? await fetchResourceForm(resourceType.resource_type) : null;
  const formReady = form && form.ok && target && resourceType ? form.data : null;

  // Selectors replace typed IDs where a selector exists (D.10-3). Values come from the API's inventory only. The form
  // switches between create and modify in the browser, so the selectors of both are loaded.
  const shownFields = formReady
    ? (["create", "modify"] as const).flatMap((op) => changeFields(formReady.resource_type, op, formReady.fields))
    : [];
  const kinds = [
    ...new Set(shownFields.map((f) => f.selector ?? selectorKindFor(f.name)).filter((k): k is SelectorKind => k !== null)),
  ];
  // A subnet or security group is checked against the target's VPC list, so its VPC is chosen from that same list.
  const usesVpcList = resourceType !== undefined && OWN_FORM_TYPES.includes(resourceType.resource_type);
  const selectors: SelectorValues = {};
  if (target) {
    await Promise.all(
      kinds.map(async (kind) => {
        if (kind === "vpc" && usesVpcList) {
          const vpcs = await listVpcs(slug, target.key);
          selectors[kind] = vpcs.ok ? vpcs.data.map((v) => ({ id: v.id, value: v.id, label: `${v.name} (${v.cidr})` })) : null;
          return;
        }
        const result = await listSelector(slug, target.key, kind);
        selectors[kind] = result.ok ? result.data.options : null;
      }),
    );
  }

  // The modify selector lists the inventory items the portal shows as managed, computed on the server (D.10-3).
  const inventoryType = resourceType ? inventoryTypeFor(resourceType.resource_type) : null;
  const inventory =
    target && inventoryType ? await listInventory(slug, { target: target.key, resource_type: inventoryType }) : null;
  const choices = inventoryType === null ? [] : inventory?.ok ? modifyChoices(inventory.data.items) : null;
  const initialOperation = operation === "modify" ? "modify" : "create";
  const initialItemId =
    initialOperation === "modify" && item && inventory?.ok && isModifyChoice(inventory.data.items, item) ? item : null;

  const content = (
    <>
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
      ) : typeNotEnabled ? (
        <EmptyState title="This resource type is not enabled">
          <code>{typeParam}</code> cannot be requested. Choose an enabled type.
        </EmptyState>
      ) : !form || !form.ok || !target ? (
        <ErrorState title="The form for this resource type could not be loaded. Try again in a moment." />
      ) : (
        <section aria-labelledby="change-form">
          <h2 id="change-form">Change details</h2>
          <NewChangeForm
            key={`${target.key}:${form.data.resource_type}`}
            dedicatedHref={
              OWN_FORM_TYPES.includes(form.data.resource_type)
                ? `${catalogHref(form.data.resource_type, "enabled")}?${projectQuery(slug)}&target=${encodeURIComponent(target.key)}`
                : undefined
            }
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

  return (
    <>
      <PageHeader
        title="New change"
        subtitle={`Project ${resolved.project.name}. Describe the change here. The Cursor Agent makes the Terraform change, and its diff comes back to this portal.`}
      />

      {noTargets ? (
        content
      ) : (
        <ChoiceGate
          key={`${target?.key}:${resourceType?.resource_type}`}
          action="/requests/new"
          formLabel="Choose target and resource type"
          submitLabel="Show form"
          hidden={{ project: slug }}
          choices={[
            {
              name: "target",
              id: "f-target",
              label: "Target",
              value: target?.key ?? "",
              options: targets.data.map((t) => ({ value: t.key, label: `${t.label} (${t.environment})` })),
            },
            {
              name: "type",
              id: "f-type",
              label: "Resource type (enabled)",
              value: resourceType?.resource_type ?? "",
              options: enabledTypes.map((i) => ({ value: i.resource_type, label: i.resource_type })),
            },
          ]}
        >
          {content}
        </ChoiceGate>
      )}
    </>
  );
}
