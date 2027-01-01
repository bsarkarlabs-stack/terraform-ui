"use client";

// Create Project wizard (feature project_wizard). Nine steps, Save Draft at any step, Resume and Edit through the
// saved draft. Only the API decides validity. Required fields carry no marker; optional fields say (Optional).
import Link from "next/link";
import { useState, type ReactNode } from "react";
import {
  createProjectAction,
  saveDraftAction,
  validateDraftAction,
} from "@/app/projects/wizard/actions";
import type { Draft, DraftPayload, DraftValidation, WizardMeta } from "@/lib/api/project-drafts";
import { createdNotice, normalisePayload, parseList, withCustomTags, withSection, withTag } from "./payload";
import { SourceOverview, SourcePicker, useSourceNames } from "./SourceOverview";

type Props = {
  draft: Draft | null;
  meta: WizardMeta;
  canCreate: boolean;
};

const DEFAULT_STEP = 1;

export function ProjectWizard({ draft, meta, canCreate }: Props) {
  const [id, setId] = useState<string | null>(draft?.id ?? null);
  const [name, setName] = useState(draft?.name ?? "");
  const [step, setStep] = useState(draft?.step ?? DEFAULT_STEP);
  const [payload, setPayload] = useState<DraftPayload>(() => normalisePayload(draft?.payload ?? {}));
  const [validation, setValidation] = useState<DraftValidation | null>(null);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<{ href: string; notice: ReturnType<typeof createdNotice> } | null>(null);

  const update = (next: DraftPayload) => {
    setPayload(next);
    setValidation(null);
  };

  async function save(nextStep = step, quiet = false) {
    setBusy(true);
    const result = await saveDraftAction({ id, name, step: nextStep, payload });
    setBusy(false);
    if (!result.ok) {
      setMessage({ kind: "error", text: result.message });
      return false;
    }
    setId(result.id);
    setStep(nextStep);
    setMessage(quiet ? null : { kind: "ok", text: "Draft saved." });
    return true;
  }

  // Moving between steps saves the draft first, so the work on a step is kept when the page is reloaded.
  async function goTo(target: number) {
    if (target < 1 || target > 9) return;
    await save(target, true);
  }

  async function check() {
    if (!(await save(step, true)) || id === null) return;
    setBusy(true);
    const result = await validateDraftAction(id);
    setBusy(false);
    if (!result.ok) {
      setMessage({ kind: "error", text: result.message });
      return;
    }
    setValidation(result.result);
    setMessage(null);
  }

  async function create() {
    if (id === null) return;
    setBusy(true);
    const result = await createProjectAction(id);
    setBusy(false);
    if (!result.ok) {
      setMessage({ kind: "error", text: result.message });
      return;
    }
    setCreated({ href: result.href, notice: createdNotice(result.created) });
  }

  if (created) {
    return (
      <div className="panel">
        <p>The project was created. Continue on its page.</p>
        {created.notice.warning ? <p className="alert warn">{created.notice.warning}</p> : null}
        {created.notice.targetLines.length > 0 ? (
          <p className="hint">
            Suggested targets, not created yet. Add each one on the project page: {created.notice.targetLines.join("; ")}.
          </p>
        ) : null}
        {created.notice.unmappedNote ? <p className="hint">{created.notice.unmappedNote}</p> : null}
        <p>
          <Link href={created.href}>Open the project</Link>
        </p>
      </div>
    );
  }

  const tags = payload.project?.tags ?? {};
  const customTags = payload.project?.custom_tags ?? [];
  const current = meta.steps.find((s) => s.step === step);

  return (
    <div className="wizard">
      <p className="hint">
        Fields without (Optional) are required. Steps 1, 2 and 5 are checked by the platform now. The other steps are
        saved for later and are not checked yet.
      </p>

      <nav className="wizard-steps" aria-label="Wizard steps">
        <ol>
          {meta.steps.map((s) => {
            const result = validation?.steps.find((v) => v.step === s.step);
            const status = result ? result.status : s.validated ? "unchecked" : "not checked yet";
            return (
              <li key={s.step}>
                <button
                  type="button"
                  className={s.step === step ? "btn primary" : "btn"}
                  aria-current={s.step === step ? "step" : undefined}
                  onClick={() => goTo(s.step)}
                  disabled={busy}
                >
                  {s.step}. {s.title}
                </button>
                <span className="hint"> {status}</span>
              </li>
            );
          })}
        </ol>
      </nav>

      <div className="panel">
        <label className="field wide">
          <span>Draft name (Optional)</span>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} />
        </label>

        <h2>{current?.title}</h2>

        {step === 1 ? (
          <StepProjectInfo
            payload={payload}
            meta={meta}
            tags={tags}
            customTags={customTags}
            onChange={update}
          />
        ) : null}
        {step === 2 ? <StepGit payload={payload} meta={meta} onChange={update} /> : null}
        {step === 3 ? (
          <StepCloud payload={payload} onChange={update} />
        ) : null}
        {step === 4 ? (
          <Field label="Environments (Optional)" hint="Names separated by commas, for example dev, uat, staging, production.">
            <textarea
              value={(payload.environments ?? []).join(", ")}
              onChange={(e) => update({ ...payload, environments: parseList(e.target.value) })}
            />
          </Field>
        ) : null}
        {step === 5 ? <StepTerraform payload={payload} onChange={update} /> : null}
        {step === 6 ? (
          <Field label="Cursor and MCP (Optional)" hint="Recorded as your intent only. Turn MCP on for this project from its Agents page after it is created.">
            <label className="check">
              <input
                type="checkbox"
                checked={payload.cursor?.enable_mcp ?? false}
                onChange={(e) => update(withSection(payload, "cursor", { enable_mcp: e.target.checked }))}
              />
              I plan to connect Cursor to this project
            </label>
          </Field>
        ) : null}
        {step === 7 ? (
          <Field label="Project admins (Optional)" hint="Email addresses or user names, separated by commas. Access is granted after creation.">
            <textarea
              value={(payload.team?.admins ?? []).join(", ")}
              onChange={(e) => update(withSection(payload, "team", { admins: parseList(e.target.value) }))}
            />
          </Field>
        ) : null}
        {step === 8 ? (
          <Field label="Automation and governance (Optional)" hint="Changes wait for an approver before they are applied.">
            <label className="check">
              <input
                type="checkbox"
                checked={payload.automation?.approval_required ?? true}
                onChange={(e) => update(withSection(payload, "automation", { approval_required: e.target.checked }))}
              />
              Require approval before any change is applied
            </label>
          </Field>
        ) : null}
        {step === 9 ? (
          <StepReview validation={validation} canCreate={canCreate} draftSaved={id !== null} />
        ) : null}
      </div>

      {message ? (
        <p className={message.kind === "error" ? "alert warn" : "hint"} role="status">
          {message.text}
        </p>
      ) : null}

      <div className="wizard-actions">
        <button type="button" className="btn" onClick={() => goTo(step - 1)} disabled={busy || step === 1}>
          Previous
        </button>
        <button type="button" className="btn" onClick={() => save()} disabled={busy}>
          Save draft
        </button>
        <button type="button" className="btn" onClick={check} disabled={busy}>
          Check draft
        </button>
        {step < 9 ? (
          <button type="button" className="btn primary" onClick={() => goTo(step + 1)} disabled={busy}>
            Next
          </button>
        ) : null}
        {step === 9 && validation?.ready && canCreate && id !== null ? (
          <button type="button" className="btn primary" onClick={create} disabled={busy}>
            Create project
          </button>
        ) : null}
      </div>
    </div>
  );
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="field wide">
      <span>{label}</span>
      {children}
      {hint ? <span className="hint">{hint}</span> : null}
    </label>
  );
}

function StepProjectInfo({
  payload,
  meta,
  tags,
  customTags,
  onChange,
}: {
  payload: DraftPayload;
  meta: WizardMeta;
  tags: Record<string, string>;
  customTags: { key: string; value: string }[];
  onChange: (next: DraftPayload) => void;
}) {
  const project = payload.project ?? {};
  return (
    <>
      <Field label="Project short name (slug)" hint="Lowercase letters, numbers and dashes. Used in links.">
        <input
          value={project.slug ?? ""}
          onChange={(e) => onChange({ ...payload, project: { ...project, slug: e.target.value } })}
        />
      </Field>
      <Field label="Project name">
        <input
          value={project.name ?? ""}
          onChange={(e) => onChange({ ...payload, project: { ...project, name: e.target.value } })}
        />
      </Field>
      <Field label="Description (Optional)">
        <textarea
          value={project.description ?? ""}
          onChange={(e) => onChange({ ...payload, project: { ...project, description: e.target.value } })}
        />
      </Field>

      <h3>Mandatory tags</h3>
      <p className="hint">Tag keys your installation requires. The values are written into the Terraform that Cursor produces.</p>
      {meta.mandatory_tags.map((tag) => {
        const fixed = meta.fixed_values[tag];
        return (
          <Field key={tag} label={tag}>
            {fixed ? (
              <select value={tags[tag] ?? ""} onChange={(e) => onChange(withTag(payload, tag, e.target.value))}>
                <option value="">Choose one</option>
                {fixed.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            ) : (
              <input value={tags[tag] ?? ""} onChange={(e) => onChange(withTag(payload, tag, e.target.value))} />
            )}
          </Field>
        );
      })}

      <h3>Custom tags (Optional)</h3>
      {customTags.map((entry, index) => (
        <div key={index} className="form-grid">
          <input
            aria-label={`Custom tag ${index + 1} key`}
            value={entry.key}
            onChange={(e) =>
              onChange(withCustomTags(payload, customTags.map((c, i) => (i === index ? { ...c, key: e.target.value } : c))))
            }
          />
          <input
            aria-label={`Custom tag ${index + 1} value`}
            value={entry.value}
            onChange={(e) =>
              onChange(withCustomTags(payload, customTags.map((c, i) => (i === index ? { ...c, value: e.target.value } : c))))
            }
          />
          <button
            type="button"
            className="btn"
            onClick={() => onChange(withCustomTags(payload, customTags.filter((_, i) => i !== index)))}
          >
            Remove
          </button>
        </div>
      ))}
      <button
        type="button"
        className="btn"
        onClick={() => onChange(withCustomTags(payload, [...customTags, { key: "", value: "" }]))}
      >
        Add custom tag
      </button>
    </>
  );
}

function StepGit({ payload, meta, onChange }: { payload: DraftPayload; meta: WizardMeta; onChange: (next: DraftPayload) => void }) {
  const git = payload.git ?? {};
  const names = useSourceNames();
  return (
    <>
      <Field label="Git provider">
        <select value={git.provider ?? ""} onChange={(e) => onChange(withSection(payload, "git", { provider: e.target.value }))}>
          <option value="">Choose one</option>
          {meta.providers.map((provider) => (
            <option key={provider} value={provider}>
              {provider}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Repository URL" hint="https address of the repository. Credentials are not accepted here.">
        <input
          value={git.repository_url ?? ""}
          onChange={(e) => onChange(withSection(payload, "git", { repository_url: e.target.value }))}
        />
      </Field>
      <Field label="Default branch">
        <input
          value={git.default_branch ?? ""}
          onChange={(e) => onChange(withSection(payload, "git", { default_branch: e.target.value }))}
        />
      </Field>
      <Field label="Other branches to track (Optional)" hint="Separated by commas.">
        <textarea
          value={(git.branches ?? []).join(", ")}
          onChange={(e) => onChange(withSection(payload, "git", { branches: parseList(e.target.value) }))}
        />
      </Field>
      <SourcePicker
        names={names}
        value={git.source_name ?? ""}
        onChange={(name) => onChange(withSection(payload, "git", { source_name: name }))}
      />
      {git.source_name ? (
        <SourceOverview
          sourceName={git.source_name}
          branch={git.default_branch || null}
          mode="git"
          onBranch={(branch) => onChange(withSection(payload, "git", { default_branch: branch }))}
        />
      ) : null}
    </>
  );
}

function StepCloud({ payload, onChange }: { payload: DraftPayload; onChange: (next: DraftPayload) => void }) {
  const cloud = payload.cloud ?? {};
  return (
    <>
      <p className="hint">
        Accounts are connected on the <Link href="/accounts">AWS accounts page</Link>. An account can only be attached to
        a project that exists, so attach it there after you create the project.
      </p>
      <Field label="Account label (Optional)" hint="A note only. The account itself is added on the AWS accounts page after the project is created.">
        <input
          value={cloud.account_label ?? ""}
          onChange={(e) => onChange(withSection(payload, "cloud", { account_label: e.target.value }))}
        />
      </Field>
      <Field label="Region (Optional)">
        <input value={cloud.region ?? ""} onChange={(e) => onChange(withSection(payload, "cloud", { region: e.target.value }))} />
      </Field>
    </>
  );
}

function StepTerraform({ payload, onChange }: { payload: DraftPayload; onChange: (next: DraftPayload) => void }) {
  const tf = payload.terraform ?? {};
  const git = payload.git ?? {};
  return (
    <>
      {git.source_name ? (
        <SourceOverview
          sourceName={git.source_name}
          branch={git.default_branch || null}
          mode="stacks"
          onStack={(folder) => onChange(withSection(payload, "terraform", { directory: folder }))}
        />
      ) : (
        <p className="hint">Choose a local source on the Git step to list the Terraform stacks on its branches.</p>
      )}
      <Field
        label="Terraform folder (Optional)"
        hint="A folder inside the repository, such as envs/network. Leave it empty or enter . for the root. Cursor writes the Terraform; the platform only reads it."
      >
        <input
          value={tf.directory ?? "."}
          onChange={(e) => onChange(withSection(payload, "terraform", { directory: e.target.value }))}
        />
      </Field>
      <Field label="Modules folder (Optional)" hint="A folder inside the repository, for example modules.">
        <input
          value={tf.modules_directory ?? ""}
          onChange={(e) => onChange(withSection(payload, "terraform", { modules_directory: e.target.value }))}
        />
      </Field>
      <p className="hint">
        This step checks the folder names only. It does not scan the repository. Stack folders can be listed on the
        repository mapping screen once the project exists and a Terraform source is linked.
      </p>
    </>
  );
}

function StepReview({
  validation,
  canCreate,
  draftSaved,
}: {
  validation: DraftValidation | null;
  canCreate: boolean;
  draftSaved: boolean;
}) {
  if (!draftSaved) return <p className="hint">Save the draft first, then check it here.</p>;
  if (!validation) return <p className="hint">Press Check draft to run the platform checks on every step.</p>;
  return (
    <>
      <table className="table">
        <thead>
          <tr>
            <th>Step</th>
            <th>Status</th>
            <th>Problems</th>
          </tr>
        </thead>
        <tbody>
          {validation.steps.map((step) => (
            <tr key={step.step}>
              <td>
                {step.step}. {step.title}
              </td>
              <td>{step.status === "not_validated" ? "Not checked yet" : step.status === "valid" ? "Valid" : "Needs fixing"}</td>
              <td>
                {step.issues.length === 0
                  ? "None"
                  : step.issues.map((issue) => (
                      <div key={issue.field}>
                        {issue.field}: {issue.message}
                      </div>
                    ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {validation.ready ? (
        canCreate ? (
          <p className="hint">Every checked step passes. Create the project when you are ready.</p>
        ) : (
          <p className="alert warn">Every checked step passes. Only a platform admin can create the project.</p>
        )
      ) : (
        <p className="alert warn">Fix the steps marked Needs fixing, then check again.</p>
      )}
    </>
  );
}
