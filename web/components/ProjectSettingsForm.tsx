"use client";

import { useState, type FormEvent } from "react";
import { Alert } from "@/components/ui";
import type { MockProject } from "@/lib/mock-data";

type Values = { name: string; description: string; sourceRepo: string; automationRepo: string };
type Errors = Partial<Record<keyof Values, string>>;

// Mock form. Saving keeps the values in this page's memory only (not in the browser storage, and not on the
// server), so the success state can be checked without pretending the platform stored anything.
export function ProjectSettingsForm({ project }: { project: MockProject }) {
  const [values, setValues] = useState<Values>({
    name: project.name,
    description: project.description,
    sourceRepo: project.sourceRepo,
    automationRepo: project.automationRepo,
  });
  const [errors, setErrors] = useState<Errors>({});
  const [saved, setSaved] = useState(false);

  function update(key: keyof Values, value: string) {
    setValues((prev) => ({ ...prev, [key]: value }));
    setSaved(false);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next: Errors = {};
    if (values.name.trim() === "") next.name = "Enter a project name.";
    if (values.name.length > 80) next.name = "Keep the name under 80 characters.";
    setErrors(next);
    setSaved(Object.keys(next).length === 0);
  }

  return (
    <form aria-label="Project settings form" onSubmit={submit} noValidate>
      <div className="form-grid">
        <div className="field">
          <label htmlFor="ps-name">Project name</label>
          <input id="ps-name" value={values.name} onChange={(e) => update("name", e.target.value)} aria-invalid={!!errors.name} />
          {errors.name && <div className="error">{errors.name}</div>}
        </div>

        <div className="field">
          <label htmlFor="ps-source">Source repository</label>
          <input id="ps-source" value={values.sourceRepo} onChange={(e) => update("sourceRepo", e.target.value)} />
          <div className="hint">Name or URL placeholder. The real connection is set up in Integrations.</div>
        </div>

        <div className="field wide">
          <label htmlFor="ps-description">Description</label>
          <input id="ps-description" value={values.description} onChange={(e) => update("description", e.target.value)} />
        </div>

        <div className="field">
          <label htmlFor="ps-automation">Automation repository</label>
          <input id="ps-automation" value={values.automationRepo} onChange={(e) => update("automationRepo", e.target.value)} />
          <div className="hint">Holds the protected workflows. Its name is open decision S2.</div>
        </div>
      </div>

      <div style={{ marginTop: 16, display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
        <button className="btn primary" type="submit">
          Save for this session
        </button>
        <span className="button-disabled" aria-disabled="true" title="Needs the backend (phase B)">
          Test connection
        </span>
      </div>

      {saved && (
        <Alert tone="success">
          Saved for this session only. This is a mock: nothing was sent to the platform or to Git.
        </Alert>
      )}
    </form>
  );
}
