import Link from "next/link";
import { Streamed } from "@/components/Streamed";
import { ForbiddenState, UnknownOrForbidden } from "@/components/ApiStates";
import { MemberAddForm } from "@/components/ManageForms";
import { OnboardingDisconnect } from "@/components/onboarding-disconnect";
import { OnboardingDraftEditor } from "@/components/onboarding-draft-editor";
import { OnboardingProgress, PendingIntegrations } from "@/components/OnboardingSteps";
import { ProjectCreateForm } from "@/components/ProjectForms";
import { Alert, EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { listConnections } from "@/lib/api/connections";
import { getMe, listTargets } from "@/lib/api/projects";
import { listMembers } from "@/lib/api/references";
import {
  accessForStep,
  canEditOnboardingDraft,
  canManageMembers,
  isProjectSlug,
  memberListState,
  nextStep,
  onboardingHref,
  parseStep,
  previousStep,
  ONBOARDING_STEPS,
  targetSummary,
  withProject,
  type OnboardingStepId,
} from "@/lib/onboarding";
import { featureEnabled } from "@/lib/features";
import { resolveProject } from "@/lib/project-session";
import { ConnectionRefsPanel } from "@/components/connection-panel/ConnectionRefsPanel";
import { getOnboardingDraft } from "./draft-api";

type SearchParams = Promise<{ step?: string; project?: string; created?: string }>;

// Project onboarding wizard (Stage K). It walks through the steps that have APIs today and shows every other step as
// a pending integration. Draft save, reopen and cancel use the onboarding-draft routes.
export default function OnboardingPage(props: { searchParams: SearchParams }) {
  return (
    <Streamed>
      <OnboardingContent searchParams={props.searchParams} />
    </Streamed>
  );
}

async function OnboardingContent({ searchParams }: { searchParams: SearchParams }) {
  const { step: rawStep, project: rawProject, created } = await searchParams;
  const step = parseStep(rawStep);
  const slug = isProjectSlug(rawProject) ? rawProject : null;

  if (rawProject && !slug && step !== "project") return <UnknownOrForbidden id={rawProject} />;
  const access = accessForStep(step, slug);
  if (!access.ok) {
    return (
      <>
        <PageHeader title="Project onboarding" />
        <OnboardingProgress current={access.redirectTo} />
        <EmptyState title="Create a project first" action={{ href: onboardingHref(access.redirectTo), label: "Go to step 1" }}>
          This step needs a project. Create one or choose an existing project first.
        </EmptyState>
      </>
    );
  }

  if (step === "project") return <CreateProjectStep />;
  if (!slug) return null; // unreachable: accessForStep sent every other step to step 1 above
  if (step === "members") return <MembersStep slug={slug} justCreated={created === "1"} />;
  return <ConnectStep slug={slug} />;
}

function StepFrame({
  step,
  title,
  slug,
  children,
}: {
  step: OnboardingStepId;
  title: string;
  slug?: string;
  children: React.ReactNode;
}) {
  const index = ONBOARDING_STEPS.findIndex((item) => item.id === step);
  return (
    <>
      <PageHeader title="Project onboarding" subtitle={`Step ${index + 1} of ${ONBOARDING_STEPS.length}: ${title}`} />
      <OnboardingProgress current={step} />
      <div className="panel">{children}</div>
      <StepLinks step={step} slug={slug} />
    </>
  );
}

// K03 connection references on the onboarding page. Shown only with both flags on (onboarding_connections, and
// connection_tests for the API routes). Only a project admin gets the form, as on the Accounts page.
async function ConnectionsSection({ slug, role }: { slug: string; role: string }) {
  const [panelOn, testsOn] = await Promise.all([
    featureEnabled("onboarding_connections"),
    featureEnabled("connection_tests"),
  ]);
  if (!panelOn || !testsOn) return null;
  const refs = await listConnections(slug);
  if (!refs.ok) {
    if (refs.kind === "not_found" || refs.kind === "forbidden") return null;
    return <ErrorState title="Connection references could not be loaded. Try again in a moment." />;
  }
  if (role !== "admin") {
    return (
      <section aria-labelledby="onboarding-connections">
        <h2 id="onboarding-connections">Connection references</h2>
        <p className="hint">{refs.data.length} reference(s) saved. A project admin can change them.</p>
      </section>
    );
  }
  return <ConnectionRefsPanel slug={slug} initial={refs.data} />;
}

// K05 disconnect: one reference at a time, removed through the onboarding-connections route. Shown only with the
// onboarding_edit flag on, and only to a project admin (the API checks the same role on every call).
async function DisconnectSection({ slug, role }: { slug: string; role: string }) {
  if (role !== "admin") return null;
  if (!(await featureEnabled("onboarding_edit"))) return null;
  const refs = await listConnections(slug);
  if (!refs.ok) {
    if (refs.kind === "not_found" || refs.kind === "forbidden") return null;
    return <ErrorState title="Connection references could not be loaded. Try again in a moment." />;
  }
  return (
    <section aria-labelledby="onboarding-disconnect">
      <h2 id="onboarding-disconnect">Disconnect a reference</h2>
      <OnboardingDisconnect slug={slug} refs={refs.data} />
    </section>
  );
}

async function DraftSection({ slug, role }: { slug: string; role: string }) {
  const draft = await getOnboardingDraft(slug);
  if (!draft.ok) {
    if (draft.kind === "not_found" || draft.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="The onboarding draft could not be loaded. Try again in a moment." />;
  }
  return (
    <OnboardingDraftEditor
      slug={slug}
      canEdit={canEditOnboardingDraft(role)}
      initial={{ name: draft.data.name, description: draft.data.description, version: draft.data.version }}
    />
  );
}

function StepLinks({ step, slug }: { step: OnboardingStepId; slug?: string }) {
  const back = previousStep(step);
  const forward = nextStep(step);
  return (
    <p>
      {back && <Link href={onboardingHref(back, slug)}>Back</Link>} {back && forward && " · "}
      {forward && slug && <Link href={onboardingHref(forward, slug)}>Continue</Link>}
    </p>
  );
}

async function CreateProjectStep() {
  const me = await getMe();
  if (!me.ok) return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (!me.data.platform_admin) {
    return (
      <StepFrame step="project" title="Create project">
        <ForbiddenState what="create a project" />
        <p>
          A platform admin creates the project. You can still open a project you belong to from the{" "}
          <Link href="/projects">projects page</Link>.
        </p>
      </StepFrame>
    );
  }
  return (
    <StepFrame step="project" title="Create project">
      <p className="hint">The creator becomes the project&apos;s first admin. The short name cannot be changed later.</p>
      <ProjectCreateForm continueTo="/onboarding?step=members&created=1" />
    </StepFrame>
  );
}

async function MembersStep({ slug, justCreated }: { slug: string; justCreated: boolean }) {
  const resolved = await resolveProject(slug);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind !== "ok") return <UnknownOrForbidden id={slug} />;

  const members = await listMembers(slug);
  if (!members.ok) {
    if (members.kind === "not_found" || members.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="Members could not be loaded. Try again in a moment." />;
  }
  const list = memberListState(members.data.length, true);
  const canManage = canManageMembers(resolved.project.role);

  return (
    <StepFrame step="members" title="Add members" slug={slug}>
      <p className="subtitle">Project: {resolved.project.name}</p>
      {justCreated && <Alert tone="success">Project created. You are its first admin.</Alert>}
      {list.kind === "error" && <ErrorState title="Members could not be loaded. Try again in a moment." />}
      {list.kind === "empty" && (
        <EmptyState title="No members yet">Add an existing user below, or continue and add members later.</EmptyState>
      )}
      {list.kind === "ready" && (
        <TableWrap caption="Project members">
          <table>
            <thead>
              <tr>
                <th>Login</th>
                <th>Name</th>
                <th>Role</th>
              </tr>
            </thead>
            <tbody>
              {members.data.map((m) => (
                <tr key={m.login}>
                  <td>{m.login}</td>
                  <td>{m.display_name}</td>
                  <td>{m.role}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
      {canManage ? (
        <MemberAddForm slug={slug} />
      ) : (
        <Alert tone="info">Only a project admin can add members. Ask one to add the team.</Alert>
      )}
      <p className="hint">
        <Link href={withProject("/users", slug)}>Users and roles</Link> shows every role change.
      </p>
      <DraftSection slug={slug} role={resolved.project.role} />
    </StepFrame>
  );
}

async function ConnectStep({ slug }: { slug: string }) {
  const resolved = await resolveProject(slug);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind !== "ok") return <UnknownOrForbidden id={slug} />;

  const targets = await listTargets(slug);
  if (!targets.ok) {
    if (targets.kind === "not_found" || targets.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="Environments could not be loaded. Try again in a moment." />;
  }
  const summary = targetSummary(targets.data.length);

  return (
    <StepFrame step="connect" title="Connect target and stack" slug={slug}>
      <p className="subtitle">Project: {resolved.project.name}</p>
      {summary.kind === "ready" ? (
        <Alert tone="success">{summary.message}</Alert>
      ) : (
        <EmptyState title="No environments yet" action={{ href: withProject("/accounts", slug), label: "Add an AWS account reference" }}>
          An environment appears once an AWS account is referenced.
        </EmptyState>
      )}
      <ul>
        <li>
          <Link href={withProject("/accounts", slug)}>AWS accounts</Link>: reference an account and its read role by name.
        </li>
        <li>
          <Link href={withProject("/integrations", slug)}>Integrations</Link>: reference a repository by owner/name.
        </li>
        <li>
          <Link href={withProject("/environments", slug)}>Environments</Link>: the targets this project can change.
        </li>
        <li>
          <Link href={withProject("/requests/new", slug)}>New change</Link>: choose a stack and resources for a request.
        </li>
      </ul>
      <PendingIntegrations />
      <ConnectionsSection slug={slug} role={resolved.project.role} />
      <DisconnectSection slug={slug} role={resolved.project.role} />
      <DraftSection slug={slug} role={resolved.project.role} />
      <p>
        <Link className="btn primary" href={withProject(`/projects/${encodeURIComponent(slug)}`, slug)}>
          Open the project
        </Link>
      </p>
    </StepFrame>
  );
}
