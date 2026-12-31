"use client";

// The mapping view for onboarding (K02): environment targets, backends (state key references) and stacks in one place.
// Only targets with a validated available AWS pair are offered for a new stack. Every problem is listed with its
// subject, so a user can fix it before saving. The rules are in ./mapping-rules and the API still decides on save.
import { useState } from "react";
import type { AccountPair, ExistingStack } from "@/lib/target-stack-form";
import { mappingReview, selectableTargets, stackId, type MappingTarget } from "./mapping-rules";

export type OnboardingMappingProps = {
  targets: MappingTarget[];
  accounts: AccountPair[];
  stacks: ExistingStack[];
  selectedTarget?: string;
};

export function OnboardingMapping({ targets, accounts, stacks, selectedTarget }: OnboardingMappingProps) {
  const review = mappingReview({ targets, accounts, stacks });
  const choices = selectableTargets({ targets, accounts, stacks });
  const [pick, setPick] = useState(selectedTarget ?? choices[0]?.key ?? "");
  const chosen = choices.find((target) => target.key === pick) ?? choices[0];
  const issuesBySubject = new Map<string, string[]>();
  for (const issue of review.issues) {
    issuesBySubject.set(issue.subject, [...(issuesBySubject.get(issue.subject) ?? []), issue.message]);
  }

  return (
    <section aria-labelledby="mapping-heading" className="panel">
      <h2 id="mapping-heading">Target, backend and stack mapping</h2>
      <p role="status" className={review.ready ? "notice" : "notice warn"}>
        {review.ready
          ? `Mapping is ready: ${review.targets} target(s), ${review.stacks} stack(s).`
          : `${review.issues.length} problem(s) to fix before this mapping can be used.`}
      </p>

      {review.issues.length > 0 && (
        <ul aria-label="Mapping problems" className="error-list">
          {review.issues.map((issue, index) => (
            <li key={`${issue.kind}-${issue.subject}-${index}`} role="alert">
              <strong>{issue.subject}:</strong> {issue.message}
            </li>
          ))}
        </ul>
      )}

      <h3>Environment targets</h3>
      {targets.length === 0 ? (
        <p className="hint">No environment target yet. Add one, then map its stacks.</p>
      ) : (
        <table>
          <caption>Targets and their AWS pair</caption>
          <thead>
            <tr>
              <th scope="col">Target</th>
              <th scope="col">Environment</th>
              <th scope="col">Region</th>
              <th scope="col">Pair</th>
            </tr>
          </thead>
          <tbody>
            {targets.map((target) => {
              const usable = choices.some((c) => c.key === target.key);
              return (
                <tr key={target.key}>
                  <th scope="row">{target.label} ({target.key})</th>
                  <td>{target.environment}</td>
                  <td>{target.region_label}</td>
                  <td>{usable ? "Available" : "Missing: no available account for this environment"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}

      <h3>Stacks and backends</h3>
      {stacks.length === 0 ? (
        <p className="hint">No stack yet. A stack maps one source folder to one target and one state key reference.</p>
      ) : (
        <table>
          <caption>Stacks, backends and dependencies</caption>
          <thead>
            <tr>
              <th scope="col">Stack</th>
              <th scope="col">Target</th>
              <th scope="col">Backend (state key reference)</th>
              <th scope="col">Depends on</th>
              <th scope="col">Problems</th>
            </tr>
          </thead>
          <tbody>
            {stacks.map((stack) => {
              const id = stackId(stack);
              const problems = issuesBySubject.get(id) ?? [];
              return (
                <tr key={id}>
                  <th scope="row">{stack.source_dir}</th>
                  <td>{stack.target_key}</td>
                  <td>{stack.state_key_ref ?? "Not set"}</td>
                  <td>{stack.depends_on ?? "None"}</td>
                  <td>{problems.length === 0 ? "None" : problems.join(" ")}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}

      <h3>Map a new stack to a target</h3>
      {choices.length === 0 ? (
        <p className="notice" role="note">
          No target can be selected yet. Each target needs an active AWS account reference for its environment.
        </p>
      ) : (
        <div className="form-grid">
          <div className="field">
            <label htmlFor="om-target">Environment target</label>
            <select id="om-target" value={chosen?.key ?? ""} onChange={(event) => setPick(event.target.value)}>
              {choices.map((target) => (
                <option key={target.key} value={target.key}>
                  {target.label} ({target.environment})
                </option>
              ))}
            </select>
            <div className="hint">Only targets with an available AWS pair are listed.</div>
          </div>
        </div>
      )}
    </section>
  );
}
