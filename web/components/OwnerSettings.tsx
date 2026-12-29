// Owner-level facts on the Settings page (DEV-15). Every value is a placeholder until the owner confirms it.
// Each value shows the badge "Placeholder: owner to confirm". No login button is offered: company SSO is deferred.
import type { ReactNode } from "react";
import { Alert, DefinitionList, TableWrap } from "./ui";
import { approverWarning, PLACEHOLDER_BADGE, type OwnerPlaceholderLoad } from "../lib/owner-placeholders";

export function PlaceholderBadge() {
  return <span className="tag mock">{PLACEHOLDER_BADGE}</span>;
}

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id}>
      <h2 id={id}>
        {title} <PlaceholderBadge />
      </h2>
      {children}
    </section>
  );
}

function ValueList({ items, empty }: { items: string[]; empty: string }) {
  if (items.length === 0) return <p className="hint">{empty}</p>;
  return (
    <ul>
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  );
}

export function OwnerSettings({ load }: { load: OwnerPlaceholderLoad }) {
  const { values, source } = load;
  const warning = approverWarning(values.approvers);

  return (
    <>
      <Alert tone="info">
        Owner-level facts. These values are placeholders from the {source} source, not confirmed by the owner. The
        platform API does not provide them yet. Company SSO is deferred, so there is no sign-in on this page.
      </Alert>

      <Section id="owner-idp" title="Identity provider">
        <DefinitionList items={[["IdP name", values.idpName || "Not set"]]} />
      </Section>

      <Section id="owner-teams" title="Team roster">
        <ValueList items={values.teamRoster} empty="No teams listed yet." />
      </Section>

      <Section id="owner-github" title="GitHub logins">
        <ValueList items={values.githubLogins} empty="No GitHub logins listed yet." />
      </Section>

      <Section id="owner-membership" title="Membership">
        {values.membership.length === 0 ? (
          <p className="hint">No members listed yet.</p>
        ) : (
          <TableWrap caption="Owner membership placeholders">
            <table>
              <thead>
                <tr>
                  <th>GitHub login</th>
                  <th>Role</th>
                </tr>
              </thead>
              <tbody>
                {values.membership.map((m) => (
                  <tr key={m.login}>
                    <td>{m.login}</td>
                    <td>{m.role}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </Section>

      <Section id="owner-approvers" title="Approvers">
        {warning && <Alert tone="warn">{warning}</Alert>}
        <ValueList items={values.approvers} empty="No approvers listed yet." />
      </Section>

      <Section id="owner-automation" title="Automation repository">
        <DefinitionList items={[["Repository name", values.automationRepository || "Not set"]]} />
      </Section>
    </>
  );
}
