"use client";

// Connections by reference and member management forms (C3-1, C7-2, C7-4). Each one calls a server action.
// The API checks every permission. These forms only show the result.
import { fieldA11y } from "../lib/field-a11y";
import { useState, type FormEvent } from "react";
import { addAwsAccountAction, addMemberAction, addRepositoryAction, changeMemberRoleAction, removeMemberAction } from "@/lib/actions/manage";
import { PROJECT_ROLES } from "@/lib/api/references";
import { roleRefRefusal } from "@/lib/reference-rules";
import { Notice, useSubmit } from "./FormState";

export function AwsAccountForm({ slug }: { slug: string }) {
  const [label, setLabel] = useState("");
  const [environment, setEnvironment] = useState("uat");
  const [accountRef, setAccountRef] = useState("");
  const [readRoleRef, setReadRoleRef] = useState("");
  const { pending, message, success, fields, run } = useSubmit();
  // The same rule the action and the API apply, shown while typing. After a refusal the field shows the fixed copy
  // ("Check this value."), never the API's reason.
  const roleError = roleRefRefusal(readRoleRef) ?? fields.read_role_ref ?? null;

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run(
      () => addAwsAccountAction({ slug, label, environment, accountRef, readRoleRef }),
      "AWS account reference saved.",
      () => {
        setLabel("");
        setAccountRef("");
        setReadRoleRef("");
      },
    );
  }

  return (
    <form aria-label="Add AWS account reference" onSubmit={onSubmit} noValidate>
      <div className="form-grid">
        <div className="field">
          <label htmlFor="aa-label">Label</label>
          <input id="aa-label" value={label} onChange={(e) => setLabel(e.target.value)} {...fieldA11y("aa-label", fields.label)} />
          {fields.label && <div className="error" id="aa-label-error">{fields.label}</div>}
        </div>
        <div className="field">
          <label htmlFor="aa-env">Environment</label>
          <select id="aa-env" {...fieldA11y("aa-env", fields.environment)} value={environment} onChange={(e) => setEnvironment(e.target.value)}>
            <option value="dev">Dev</option>
            <option value="qa">QA</option>
            <option value="staging">Staging</option>
            <option value="uat">UAT</option>
            <option value="production">Production</option>
            <option value="custom">Custom</option>
          </select>
          {fields.environment && <div className="error" id="aa-env-error">{fields.environment}</div>}
        </div>
        <div className="field">
          <label htmlFor="aa-account">Account reference</label>
          <input id="aa-account" value={accountRef} onChange={(e) => setAccountRef(e.target.value)} {...fieldA11y("aa-account", fields.account_ref, "aa-account-hint")} />
          <div className="hint" id="aa-account-hint">A name you choose, not the 12-digit account number.</div>
          {fields.account_ref && <div className="error" id="aa-account-error">{fields.account_ref}</div>}
        </div>
        <div className="field">
          <label htmlFor="aa-role">Read role reference (optional)</label>
          <input
            id="aa-role"
            value={readRoleRef}
            onChange={(e) => setReadRoleRef(e.target.value)}
            {...fieldA11y("aa-role", roleError, "aa-role-hint")}
          />
          <div className="hint" id="aa-role-hint">A name only, never an ARN.</div>
          {roleError && (
            <div className="error" id="aa-role-error">
              {roleError}
            </div>
          )}
        </div>
      </div>
      <p>
        <button className="btn primary" type="submit" disabled={pending}>
          {pending ? "Saving…" : "Save reference"}
        </button>
      </p>
      <Notice message={message} success={success} />
    </form>
  );
}

export function RepositoryForm({ slug }: { slug: string }) {
  const [label, setLabel] = useState("");
  const [repoRef, setRepoRef] = useState("");
  const [branch, setBranch] = useState("main");
  const { pending, message, success, fields, run } = useSubmit();

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run(
      () => addRepositoryAction({ slug, label, repoRef, defaultBranch: branch }),
      "Repository reference saved.",
      () => {
        setLabel("");
        setRepoRef("");
      },
    );
  }

  return (
    <form aria-label="Add repository reference" onSubmit={onSubmit} noValidate>
      <div className="form-grid">
        <div className="field">
          <label htmlFor="rr-label">Label</label>
          <input id="rr-label" value={label} onChange={(e) => setLabel(e.target.value)} {...fieldA11y("rr-label", fields.label)} />
          {fields.label && <div className="error" id="rr-label-error">{fields.label}</div>}
        </div>
        <div className="field">
          <label htmlFor="rr-ref">Repository (owner/name)</label>
          <input id="rr-ref" value={repoRef} onChange={(e) => setRepoRef(e.target.value)} {...fieldA11y("rr-ref", fields.repo_ref)} />
          {fields.repo_ref && <div className="error" id="rr-ref-error">{fields.repo_ref}</div>}
        </div>
        <div className="field">
          <label htmlFor="rr-branch">Default branch</label>
          <input id="rr-branch" value={branch} onChange={(e) => setBranch(e.target.value)} {...fieldA11y("rr-branch", fields.default_branch)} />
          {fields.default_branch && <div className="error" id="rr-branch-error">{fields.default_branch}</div>}
        </div>
      </div>
      <p>
        <button className="btn primary" type="submit" disabled={pending}>
          {pending ? "Saving…" : "Save repository"}
        </button>
      </p>
      <Notice message={message} success={success} />
    </form>
  );
}

export function MemberAddForm({ slug }: { slug: string }) {
  const [login, setLogin] = useState("");
  const [role, setRole] = useState<string>("viewer");
  const { pending, message, success, fields, run } = useSubmit();

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run(() => addMemberAction({ slug, login, role }), "Member added.", () => setLogin(""));
  }

  return (
    <form aria-label="Add member" onSubmit={onSubmit} noValidate>
      <div className="form-grid">
        <div className="field">
          <label htmlFor="am-login">Existing user login</label>
          <input id="am-login" value={login} onChange={(e) => setLogin(e.target.value)} {...fieldA11y("am-login", fields.login)} />
          {fields.login && <div className="error" id="am-login-error">{fields.login}</div>}
        </div>
        <div className="field">
          <label htmlFor="am-role">Project role</label>
          <select id="am-role" {...fieldA11y("am-role", fields.role)} value={role} onChange={(e) => setRole(e.target.value)}>
            {PROJECT_ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
          {fields.role && <div className="error" id="am-role-error">{fields.role}</div>}
        </div>
      </div>
      <p>
        <button className="btn primary" type="submit" disabled={pending}>
          {pending ? "Adding…" : "Add member"}
        </button>
      </p>
      <Notice message={message} success={success} />
    </form>
  );
}

// Role change and removal for one member. Admins only; the API refuses everyone else (C7-4).
export function MemberRowActions({ slug, login, role }: { slug: string; login: string; role: string }) {
  const [current, setCurrent] = useState(role);
  const { pending, message, success, run } = useSubmit();

  return (
    <div>
      <select
        id={`role-${login}`}
        aria-label={`Role for ${login}`}
        value={current}
        disabled={pending}
        onChange={(e) => {
          const next = e.target.value;
          const before = current;
          setCurrent(next);
          // A failed change puts the previous role back, so the select never shows a role the API did not save.
          void run(
            () => changeMemberRoleAction({ slug, login, role: next }),
            "Role changed.",
            undefined,
            () => setCurrent(before),
          );
        }}
      >
        {PROJECT_ROLES.map((r) => (
          <option key={r} value={r}>
            {r}
          </option>
        ))}
      </select>{" "}
      <button
        type="button"
        className="btn secondary"
        disabled={pending}
        onClick={() => void run(() => removeMemberAction({ slug, login }), "Member removed.")}
      >
        Remove
      </button>
      <Notice message={message} success={success} />
    </div>
  );
}
