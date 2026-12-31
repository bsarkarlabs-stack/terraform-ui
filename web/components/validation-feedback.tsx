// F06: correction feedback panel. Presentational only. It takes the API feedback (or null) and renders the view that
// buildFeedbackView returns. The request page loads the report; LiveUpdates refreshes the page on request events.
import type { ValidationFeedbackOut } from "../lib/api/validation";
import { buildFeedbackView } from "../lib/validation-feedback";
import { Alert, DefinitionList, EmptyState, TableWrap } from "./ui";

export function ValidationFeedback({ feedback }: { feedback: ValidationFeedbackOut | null }) {
  const view = buildFeedbackView(feedback);

  if (view.kind === "none") {
    return (
      <section className="card" aria-labelledby="validation-feedback-heading">
        <h2 id="validation-feedback-heading">Correction feedback</h2>
        <EmptyState title="No feedback yet">Feedback for the code appears here after a validation run.</EmptyState>
      </section>
    );
  }

  return (
    <section className="card" aria-labelledby="validation-feedback-heading">
      <h2 id="validation-feedback-heading">
        Correction feedback <span className={`badge ${view.status.tone}`}>{view.status.label}</span>
      </h2>

      <Alert tone={view.terminal ? "error" : "info"}>{view.nextActionText}</Alert>

      <DefinitionList
        items={[
          ["Attempt", view.attemptText],
          ["Retries", view.retriesText],
          ["Checked base", view.baseText],
          ["Checked diff", view.diffText],
        ]}
      />

      <h3>Findings to correct</h3>
      {view.findings.length === 0 ? (
        <p className="hint">No findings to correct.</p>
      ) : (
        <TableWrap caption="Correction findings">
          <table>
            <thead>
              <tr>
                <th>Code</th>
                <th>Rule</th>
                <th>Location</th>
                <th>Message</th>
                <th>Severity</th>
                <th>Retry</th>
              </tr>
            </thead>
            <tbody>
              {view.findings.map((f) => (
                <tr key={f.key}>
                  <td>
                    <code>{f.code}</code>
                  </td>
                  <td>{f.ruleId}</td>
                  <td>{f.location}</td>
                  <td>
                    <code>{f.messageCode}</code>
                  </td>
                  <td>{f.severity}</td>
                  <td>{f.retryable ? "Yes" : "No"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
      {view.droppedText && <p className="hint">{view.droppedText}</p>}
      {view.omittedText && <p className="hint">{view.omittedText}</p>}
    </section>
  );
}
