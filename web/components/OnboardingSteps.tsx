// Shared pieces of the onboarding wizard (Stage K): the step indicator and the pending-integration list.
// Server-renderable. The step logic is in lib/onboarding.ts.
import { PENDING_INTEGRATIONS, stepStatuses, type OnboardingStepId } from "../lib/onboarding";

const STATUS_LABEL = { done: "Done", current: "Current", todo: "Not started" } as const;

export function OnboardingProgress({ current }: { current: OnboardingStepId }) {
  return (
    <nav aria-label="Onboarding steps">
      <ol>
        {stepStatuses(current).map((step, index) => (
          <li key={step.id} aria-current={step.status === "current" ? "step" : undefined}>
            {index + 1}. {step.title} <span className="tag">{STATUS_LABEL[step.status]}</span>
          </li>
        ))}
      </ol>
    </nav>
  );
}

// Steps with no endpoint yet. Each one says why it is pending, so nothing looks finished when it is not.
export function PendingIntegrations() {
  return (
    <section aria-labelledby="onboarding-pending-title">
      <h2 id="onboarding-pending-title">Pending integration</h2>
      <p className="hint">These steps have no API yet. They are not done and are not simulated here.</p>
      <ul>
        {PENDING_INTEGRATIONS.map((item) => (
          <li key={item.id}>
            <span className="tag">Pending</span> <strong>{item.title}.</strong> {item.reason}
          </li>
        ))}
      </ul>
    </section>
  );
}
