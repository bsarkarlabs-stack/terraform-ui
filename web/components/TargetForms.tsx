"use client";

// Environment target and stack forms on the Environments page (GAP-2, K02). Project admins only: the page does not render
// them for other roles, and the API refuses them anyway. Each form calls a server action that checks the same rules
// as the API first. The API decides every uniqueness, permission and source check; the form only shows the result.
// Only an available AWS account whose environment is known can be chosen, and the environment control offers that
// account's environment alone. A mismatch is also refused on the environment field before submit.
import { fieldA11y } from "../lib/field-a11y";
import { useMemo, useState, type FormEvent } from "react";
import { createStackAction, createTargetAction } from "../lib/actions/targets";
import {
  ENVIRONMENT_LABELS,
  availableAccountPairs,
  environmentsForAccount,
  type AccountPair,
} from "../lib/target-stack-form";
import type { TargetOut } from "../lib/api/types";
import type { DetectedStack, SourceGuidance } from "../lib/api/source-stacks";
import { Notice, useSubmit } from "./FormState";
import { EmptyState } from "./ui";

export type AccountOption = AccountPair;
export type RepositoryOption = { label: string };

// Empty state: an environment target needs an available AWS account reference first.
export function EnvironmentTargetForm({ slug, accounts }: { slug: string; accounts: AccountOption[] }) {
  const available = useMemo(() => availableAccountPairs(accounts), [accounts]);
  const [key, setKey] = useState("");
  const [label, setLabel] = useState("");
  const [awsAccountLabel, setAwsAccountLabel] = useState(available[0]?.label ?? "");
  const [environment, setEnvironment] = useState<string>(available[0]?.environment ?? "");
  const [regionLabel, setRegionLabel] = useState("");
  const [branch, setBranch] = useState("main");
  const { pending, message, success, fields, run } = useSubmit();

  const selected = available.find((account) => account.label === awsAccountLabel);
  const environmentChoices = environmentsForAccount(selected);

  if (accounts.length === 0) {
    return (
      <EmptyState
        title="No AWS account reference yet"
        action={{ href: `/accounts?project=${encodeURIComponent(slug)}`, label: "Open AWS accounts" }}
      >
        An environment target uses an AWS account reference. Add one first.
      </EmptyState>
    );
  }

  if (available.length === 0) {
    return (
      <EmptyState
        title="No available AWS account and environment pair"
        action={{ href: `/accounts?project=${encodeURIComponent(slug)}`, label: "Open AWS accounts" }}
      >
        An environment target needs an active AWS account whose connection has not failed. Add or restore one first.
      </EmptyState>
    );
  }

  function onAccountChange(nextLabel: string) {
    setAwsAccountLabel(nextLabel);
    const next = available.find((account) => account.label === nextLabel);
    setEnvironment(next?.environment ?? "");
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run(
      () => createTargetAction({ slug, key, label, awsAccountLabel, environment, regionLabel, branch }),
      "Environment target added.",
      () => {
        setKey("");
        setLabel("");
        setRegionLabel("");
      },
    );
  }

  return (
    <form aria-label="Add environment target" onSubmit={onSubmit} noValidate>
      <div className="form-grid">
        <div className="field">
          <label htmlFor="et-key">Target key</label>
          <input
            id="et-key"
            value={key}
            onChange={(e) => setKey(e.target.value)}
            {...fieldA11y("et-key", fields.key, "et-key-hint")}
          />
          <div className="hint" id="et-key-hint">
            Lowercase letters, digits and hyphens. It names the target and cannot be changed later.
          </div>
          {fields.key && <div className="error" id="et-key-error">{fields.key}</div>}
        </div>
        <div className="field">
          <label htmlFor="et-label">Target label</label>
          <input id="et-label" value={label} onChange={(e) => setLabel(e.target.value)} {...fieldA11y("et-label", fields.label)} />
          {fields.label && <div className="error" id="et-label-error">{fields.label}</div>}
        </div>
        <div className="field">
          <label htmlFor="et-account">AWS account reference</label>
          <select
            id="et-account"
            value={awsAccountLabel}
            onChange={(e) => onAccountChange(e.target.value)}
            {...fieldA11y("et-account", fields.aws_account_label)}
          >
            {available.map((a) => (
              <option key={a.label} value={a.label}>
                {a.label}
              </option>
            ))}
          </select>
          {fields.aws_account_label && <div className="error" id="et-account-error">{fields.aws_account_label}</div>}
        </div>
        <div className="field">
          <label htmlFor="et-env">Environment</label>
          <select id="et-env" {...fieldA11y("et-env", fields.environment)} value={environment} onChange={(e) => setEnvironment(e.target.value)}>
            {environmentChoices.map((env) => (
              <option key={env} value={env}>
                {ENVIRONMENT_LABELS[env]}
              </option>
            ))}
          </select>
          {fields.environment && <div className="error" id="et-env-error">{fields.environment}</div>}
        </div>
        <div className="field">
          <label htmlFor="et-region">Region</label>
          <input
            id="et-region"
            value={regionLabel}
            onChange={(e) => setRegionLabel(e.target.value)}
            {...fieldA11y("et-region", fields.region_label, "et-region-hint")}
          />
          <div className="hint" id="et-region-hint">
            An AWS region name, such as eu-west-2.
          </div>
          {fields.region_label && <div className="error" id="et-region-error">{fields.region_label}</div>}
        </div>
        <div className="field">
          <label htmlFor="et-branch">Default branch</label>
          <input id="et-branch" value={branch} onChange={(e) => setBranch(e.target.value)} {...fieldA11y("et-branch", fields.branch)} />
          {fields.branch && <div className="error" id="et-branch-error">{fields.branch}</div>}
        </div>
      </div>
      <p>
        <button className="btn primary" type="submit" disabled={pending}>
          {pending ? "Adding…" : "Add environment target"}
        </button>
      </p>
      <Notice message={message} success={success} />
    </form>
  );
}

// Empty state: a stack belongs to one environment target, so a target must exist first. The repository choices are
// reference names from the project's connections; none is required. The state key is the backend mapping name.
// Shown in place of the stack form when no stack folder is detected: why, the supported layouts with an example, and
// the corrective steps. Nothing here reveals the server's source path.
export function StackGuidance({ guidance }: { guidance: SourceGuidance | null }) {
  return (
    <div className="notice" role="note" aria-labelledby="sk-guidance-title">
      <h3 id="sk-guidance-title">No stack folder detected</h3>
      <p>{guidance?.reason ?? "The verified source has no stack folder yet."}</p>
      {guidance?.layouts.map((layout) => (
        <div key={layout.name}>
          <p>
            <strong>{layout.name}</strong>
          </p>
          <pre>
            <code>{layout.example}</code>
          </pre>
        </div>
      ))}
      {guidance && guidance.steps.length > 0 && (
        <ol>
          {guidance.steps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      )}
    </div>
  );
}

// The folder is chosen from the stacks the API detected in the verified source. When none is found, the form is
// replaced by guidance on the supported layouts, so nobody has to type a path or restructure the repository blind.
export function StackForm({
  slug,
  targets,
  repositories = [],
  stacks = [],
  detected = [],
  guidance = null,
}: {
  slug: string;
  targets: TargetOut[];
  repositories?: RepositoryOption[];
  stacks?: { target_key: string; source_dir: string }[];
  detected?: DetectedStack[];
  guidance?: SourceGuidance | null;
}) {
  const [targetKey, setTargetKey] = useState(targets[0]?.key ?? "");
  const [sourceDir, setSourceDir] = useState(detected[0]?.source_dir ?? "");
  const [repositoryLabel, setRepositoryLabel] = useState("");
  const [stateKeyRef, setStateKeyRef] = useState("");
  const [dependsOn, setDependsOn] = useState("");
  const { pending, message, success, fields, run } = useSubmit();

  if (targets.length === 0) {
    return (
      <EmptyState title="No environment target yet">A stack belongs to one environment target. Add one first.</EmptyState>
    );
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run(
      () => createStackAction({ slug, targetKey, sourceDir, repositoryLabel, stateKeyRef, dependsOn }),
      "Stack added.",
      () => {
        setSourceDir(detected[0]?.source_dir ?? "");
        setRepositoryLabel("");
        setStateKeyRef("");
        setDependsOn("");
      },
    );
  }

  if (detected.length === 0) {
    return <StackGuidance guidance={guidance} />;
  }

  return (
    <form aria-label="Add stack" onSubmit={onSubmit} noValidate>
      <div className="form-grid">
        <div className="field">
          <label htmlFor="sk-target">Environment target</label>
          <select
            id="sk-target"
            value={targetKey}
            onChange={(e) => setTargetKey(e.target.value)}
            {...fieldA11y("sk-target", fields.target_key)}
          >
            {targets.map((t) => (
              <option key={t.key} value={t.key}>
                {t.label} ({t.environment})
              </option>
            ))}
          </select>
          {fields.target_key && <div className="error" id="sk-target-error">{fields.target_key}</div>}
        </div>
        <div className="field">
          <label htmlFor="sk-dir">Detected stack folder</label>
          <select
            id="sk-dir"
            value={sourceDir}
            onChange={(e) => setSourceDir(e.target.value)}
            {...fieldA11y("sk-dir", fields.source_dir, "sk-dir-hint")}
          >
            {detected.map((stack) => (
              <option key={stack.source_dir} value={stack.source_dir}>
                {stack.label}
                {stack.mapped_to.length > 0 ? ` (already mapped to ${stack.mapped_to.join(", ")})` : ""}
              </option>
            ))}
          </select>
          <div className="hint" id="sk-dir-hint">
            Found in the verified source. Pick the folder to map to the target above.
          </div>
          {fields.source_dir && <div className="error" id="sk-dir-error">{fields.source_dir}</div>}
        </div>
        <div className="field">
          <label htmlFor="sk-repo">Repository (optional)</label>
          <select
            id="sk-repo"
            value={repositoryLabel}
            onChange={(e) => setRepositoryLabel(e.target.value)}
            {...fieldA11y("sk-repo", fields.repository_label)}
          >
            <option value="">No repository</option>
            {repositories.map((r) => (
              <option key={r.label} value={r.label}>
                {r.label}
              </option>
            ))}
          </select>
          {fields.repository_label && <div className="error" id="sk-repo-error">{fields.repository_label}</div>}
        </div>
        <div className="field">
          <label htmlFor="sk-state">State key reference (optional)</label>
          <input
            id="sk-state"
            value={stateKeyRef}
            onChange={(e) => setStateKeyRef(e.target.value)}
            {...fieldA11y("sk-state", fields.state_key_ref, "sk-state-hint")}
          />
          <div className="hint" id="sk-state-hint">A name only. The state itself is never read here.</div>
          {fields.state_key_ref && <div className="error" id="sk-state-error">{fields.state_key_ref}</div>}
        </div>
        <div className="field">
          <label htmlFor="sk-depends">Depends on (optional)</label>
          <input
            id="sk-depends"
            list="sk-depends-choices"
            value={dependsOn}
            onChange={(e) => setDependsOn(e.target.value)}
            {...fieldA11y("sk-depends", fields.depends_on, "sk-depends-hint")}
          />
          <datalist id="sk-depends-choices">
            {stacks.map((stack) => (
              <option key={`${stack.target_key}:${stack.source_dir}`} value={`${stack.target_key}:${stack.source_dir}`} />
            ))}
          </datalist>
          <div className="hint" id="sk-depends-hint">
            One other stack, as target-key:source-folder. A cycle is refused.
          </div>
          {fields.depends_on && <div className="error" id="sk-depends-error">{fields.depends_on}</div>}
        </div>
      </div>
      <p>
        <button className="btn primary" type="submit" disabled={pending}>
          {pending ? "Adding…" : "Add stack"}
        </button>
      </p>
      <Notice message={message} success={success} />
    </form>
  );
}
