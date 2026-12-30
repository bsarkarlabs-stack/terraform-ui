import Link from "next/link";
import { ChoiceGate } from "@/components/ChoiceGate";
import { ForbiddenState, UnknownOrForbidden } from "@/components/ApiStates";
import { EmptyState, ErrorState } from "@/components/ui";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { ResourceRequestForm, type RequestContext } from "@/components/ResourceRequestForm";
import { listSelector } from "@/lib/api/inventory";
import { listTargets } from "@/lib/api/projects";
import { fetchResourceForm, type ResourceForm as FormDefinition } from "@/lib/catalog-api";
import { resolveProject } from "@/lib/project-session";
import { canCreateRequest } from "@/lib/roles";
import { selectorKindFor, type SelectorKind } from "@/lib/selector-fields";

type SearchParams = Promise<{ project?: string; target?: string }>;

// Data is read inside Suspense so Cache Components can prerender the shell (Next 16 rule).
export default function ResourceFormPage({
  params,
  searchParams,
}: {
  params: Promise<{ type: string }>;
  searchParams: SearchParams;
}) {
  return (
    <Suspense fallback={<p>Loading the form definition…</p>}>
      <ResourceForm params={params} searchParams={searchParams} />
    </Suspense>
  );
}

// The project's targets and the selector values of the chosen one.
async function requestContext(search: Awaited<SearchParams>, form: FormDefinition) {
  const resolved = await resolveProject(search.project);
  if (resolved.kind !== "ok") return null;
  const slug = resolved.project.slug;
  const targets = await listTargets(slug);
  if (!targets.ok) return null;
  const target = targets.data.find((t) => t.key === search.target) ?? targets.data[0];
  if (!target) return null;
  const kinds = [
    ...new Set(form.fields.map((f) => selectorKindFor(f.name)).filter((k): k is SelectorKind => k !== null)),
  ];
  const selectors: RequestContext["selectors"] = {};
  await Promise.all(
    kinds.map(async (kind) => {
      const result = await listSelector(slug, target.key, kind);
      selectors[kind] = result.ok ? result.data.options : null;
    }),
  );
  const context: RequestContext = {
    slug,
    targetKey: target.key,
    targetLabel: `${target.label} (${target.environment})`,
    selectors,
  };
  return { context, targets: targets.data };
}

async function ResourceForm({
  params,
  searchParams,
}: {
  params: Promise<{ type: string }>;
  searchParams: SearchParams;
}) {
  const { type } = await params;
  const result = await fetchResourceForm(type);

  if (!result.ok) {
    if (result.status === 403 || result.status === 404) notFound();
    return (
      <>
        <h1>Resource form</h1>
        <p role="alert">
          The platform API is not reachable{result.status ? ` (HTTP ${result.status})` : ""}.{" "}
          <Link href="/catalog">Back to the catalog</Link>
        </p>
      </>
    );
  }

  const form = result.data;
  const search = await searchParams;
  const resolved = await resolveProject(search.project);
  // Same order as /requests/new: unreachable API, unknown project, no project, then the role check, then the form.
  if (resolved.kind === "unavailable") {
    return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  }
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") {
    return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;
  }
  // Viewers and auditors can reach this URL directly. They get the forbidden state, not a form that cannot be sent.
  if (!canCreateRequest(resolved.project.role)) {
    return <ForbiddenState what="create a change request" />;
  }
  const request = await requestContext(search, form);
  const body = (
    <>
      <div className="notice warn" role="note">
        <strong>Temporary.</strong> The prompt builder below the form is a stopgap for testing with Cursor. It creates no
        request.
      </div>

      {/* Keyed by target, so choices made for another target are dropped. */}
      <ResourceRequestForm
        key={request ? `${request.context.slug}:${request.context.targetKey}` : "none"}
        form={form}
        context={request?.context}
      />
    </>
  );

  return (
    <>
      <h1>{form.resource_type}</h1>
      <p className="subtitle">
        Generated from AWS provider {form.provider_version}. Fill in the form, review it and submit the request. You can
        also use <Link href="/requests/new">New change</Link>.
      </p>

      {request ? (
        <ChoiceGate
          key={request.context.targetKey}
          action={`/catalog/${form.resource_type}`}
          formLabel="Choose target"
          submitLabel="Show values for this target"
          hidden={{ project: request.context.slug }}
          choices={[
            {
              name: "target",
              id: "target",
              label: "Target",
              value: request.context.targetKey,
              options: request.targets.map((t) => ({ value: t.key, label: `${t.label} (${t.environment})` })),
            },
          ]}
        >
          {body}
        </ChoiceGate>
      ) : (
        body
      )}

      {form.unsupported_required.length > 0 && (
        <p>
          Required fields not offered in this step (nested or complex): {form.unsupported_required.join(", ")}.
        </p>
      )}

      <p>
        <Link href="/catalog">Back to the catalog</Link>
      </p>
    </>
  );
}
