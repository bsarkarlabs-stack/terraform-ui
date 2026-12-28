// Shared UI pieces for every page. Keep pages built from these, so spacing, states and labels stay the same.
import Link from "next/link";
import type { ReactNode } from "react";

export function PageHeader({
  title,
  subtitle,
  actions,
  mock = false,
}: {
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
  mock?: boolean;
}) {
  return (
    <header className="page-header">
      <div>
        <h1>
          {title} {mock && <span className="tag mock">Mock data</span>}
        </h1>
        {subtitle && <p className="subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function MockNotice({ children }: { children: ReactNode }) {
  return (
    <div className="alert warn" role="note">
      <strong>Mock data.</strong> {children}
    </div>
  );
}

export function Alert({
  tone,
  children,
}: {
  tone: "info" | "success" | "error" | "warn";
  children: ReactNode;
}) {
  const role = tone === "error" ? "alert" : "status";
  return (
    <div className={`alert ${tone}`} role={role}>
      {children}
    </div>
  );
}

export function Kpi({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="card">
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {hint && <div className="hint">{hint}</div>}
    </div>
  );
}

export function EmptyState({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: { href: string; label: string };
}) {
  return (
    <div className="empty">
      <h2>{title}</h2>
      {children && <p>{children}</p>}
      {action && (
        <p>
          <Link className="btn secondary" href={action.href}>
            {action.label}
          </Link>
        </p>
      )}
    </div>
  );
}

export function LoadingState({ label = "Loading" }: { label?: string }) {
  return (
    <div className="loading" role="status" aria-live="polite">
      <span className="sr-only">{label}…</span>
      <div className="skeleton line" />
      <div className="skeleton line short" />
      <div className="skeleton line" />
    </div>
  );
}

export function ErrorState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="alert error" role="alert">
      <strong>{title}</strong>
      {children && <div>{children}</div>}
    </div>
  );
}

export function DefinitionList({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="kv">
      {items.map(([label, value]) => (
        <div key={label} className="kv-row">
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

// Tables scroll sideways on narrow screens. The hint shows only there, and the wrapper is keyboard-focusable.
export function TableWrap({ children, caption }: { children: ReactNode; caption: string }) {
  return (
    <>
      <p className="scroll-hint" aria-hidden="true">
        Scroll sideways to see every column.
      </p>
      <div className="table-wrap" tabIndex={0} role="region" aria-label={caption}>
        {children}
      </div>
    </>
  );
}

export function UnknownProject({ id }: { id: string }) {
  return (
    <ErrorState title="Unknown project">
      <p>
        No project called <code>{id}</code> exists. <Link href="/projects">Choose a project from the list</Link>.
      </p>
    </ErrorState>
  );
}
