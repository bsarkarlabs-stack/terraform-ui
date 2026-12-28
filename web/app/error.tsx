"use client";

// Last-resort error boundary. Shows a plain message and a retry button. It never shows the raw error text,
// which can contain internal details.
export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div className="alert error" role="alert">
      <h1 style={{ fontSize: 20 }}>Something went wrong on this page</h1>
      <p>Nothing was changed. Try again, or go back to the dashboard.</p>
      <p>
        <button className="btn primary" type="button" onClick={() => reset()}>
          Try again
        </button>
      </p>
    </div>
  );
}
