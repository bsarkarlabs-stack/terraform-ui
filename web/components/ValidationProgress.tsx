// F.12 (display part): validation progress panel. Presentational only. It takes the source state as a prop and
// renders what buildValidationProgressView returns. It makes no API call and opens no event stream. Stub data is
// passed in until the API and SSE wiring exist.
import { Alert, DefinitionList, EmptyState, ErrorState, LoadingState } from "./ui";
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

      <DefinitionList
        items={[
          ["Retries", view.retryExhausted ? `${view.retryText}. No retries left.` : view.retryText],
          ["Branch", view.branchText],
          ["Commit", view.commitText],
        ]}
      />
    </section>
  );
}
