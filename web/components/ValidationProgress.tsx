// F.12: validation progress panel. Presentational only. It takes the source state as a prop and renders what
// buildValidationProgressView returns. The request page loads the report; LiveUpdates refreshes that page on events.
import { Alert, DefinitionList, EmptyState, ErrorState, LoadingState, TableWrap } from "./ui";
import { buildValidationProgressView, type ValidationProgressSource } from "../lib/validation-progress";

export function ValidationProgress({ source }: { source: ValidationProgressSource }) {
  const view = buildValidationProgressView(source);

  if (view.kind === "empty") {
    return (
      <section className="card" aria-labelledby="validation-progress-heading">
        <h2 id="validation-progress-heading">Validation progress</h2>
        <EmptyState title={view.title}>{view.hint}</EmptyState>
      </section>
    );
  }

  if (view.kind === "loading") {
    return (
      <section className="card" aria-labelledby="validation-progress-heading">
        <h2 id="validation-progress-heading">Validation progress</h2>
        <LoadingState label={view.label} />
      </section>
    );
  }

  if (view.kind === "error") {
    return (
      <section className="card" aria-labelledby="validation-progress-heading">
        <h2 id="validation-progress-heading">Validation progress</h2>
        <ErrorState title={view.title}>
          <p>Try again later. Details are not shown here.</p>
          {view.detail && <p>{view.detail}</p>}
        </ErrorState>
      </section>
    );
  }

  return (
    <section className="card" aria-labelledby="validation-progress-heading">
      <h2 id="validation-progress-heading">
        Validation progress <span className={`badge ${view.status.tone}`}>{view.status.label}</span>
      </h2>

      <Alert tone={view.message.tone}>{view.message.text}</Alert>

      {view.modeText && <p className="hint">{view.modeText}</p>}

      <p>
        <strong>Current check:</strong> {view.currentCheck}
      </p>

      <ol className="timeline" aria-label="Validation steps">
        {view.steps.map((step) => (
          <li key={step.id} className={step.current ? "current" : undefined} aria-current={step.current ? "step" : undefined}>
            {step.label} <span className={`badge ${step.tone}`}>{step.stateLabel}</span>
          </li>
        ))}
      </ol>

      <h3>Failed checks</h3>
      {view.failureCodes.length === 0 ? (
        <p className="hint">No failed checks.</p>
      ) : (
        <ul>
          {view.failureCodes.map((code) => (
            <li key={code}>
              <code>{code}</code>
            </li>
          ))}
        </ul>
      )}
      {view.failureNote && <p className="hint">{view.failureNote}</p>}

      {view.findings.length > 0 && (
        <TableWrap caption="Findings">
          <table>
            <thead>
              <tr>
                <th>Code</th>
                <th>Rule</th>
                <th>Location</th>
                <th>Severity</th>
              </tr>
            </thead>
            <tbody>
              {view.findings.map((f, i) => (
                <tr key={`${f.ruleId}-${f.path}-${i}`}>
                  <td>{f.code}</td>
                  <td>{f.ruleId}</td>
                  <td>{f.line === null ? f.path : `${f.path}:${f.line}`}</td>
                  <td>{f.severity}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
      {view.findingsNote && <p className="hint">{view.findingsNote}</p>}

      {view.history.length > 0 && (
        <TableWrap caption="Submission history">
          <table>
            <thead>
              <tr>
                <th>Submission</th>
                <th>Result</th>
                <th>Validator</th>
                <th>Findings</th>
                <th>When</th>
              </tr>
            </thead>
            <tbody>
              {view.history.map((h, i) => (
                <tr key={`${h.revision}-${h.at}-${i}`}>
                  <td>{h.revision}</td>
                  <td>{h.status}</td>
                  <td>{h.mode}</td>
                  <td>{h.findingsTotal}</td>
                  <td>{h.at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      <h3>Local branch</h3>
      <p className="hint">The commit stays in a local repository. Nothing is pushed.</p>
      <DefinitionList
        items={[
          ["Retries", view.retryExhausted ? `${view.retryText}. No retries left.` : view.retryText],
          ["Branch", view.branchText],
          ...(view.baseText ? [["Base", view.baseText] as [string, string]] : []),
          ["Commit", view.commitText],
        ]}
      />
    </section>
  );
}
