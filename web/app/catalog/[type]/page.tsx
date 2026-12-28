import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { fetchResourceForm } from "@/lib/catalog-api";

// Data is read inside Suspense so Cache Components can prerender the shell (Next 16 rule).
export default function ResourceFormPage({ params }: { params: Promise<{ type: string }> }) {
  return (
    <Suspense fallback={<p>Loading the form definition…</p>}>
      <ResourceForm params={params} />
    </Suspense>
  );
}

async function ResourceForm({ params }: { params: Promise<{ type: string }> }) {
  const { type } = await params;
  const result = await fetchResourceForm(type);

  if (!result.ok) {
    if (result.status === 403 || result.status === 404) notFound();
    return (
      <>
        <h1>Resource form</h1>
        <p role="alert">
          The platform API is not reachable{result.status ? ` (HTTP ${result.status})` : ""}.{" "}
          <Link href="/catalog">Back to the catalog</Link>
        </p>
      </>
    );
  }

  const form = result.data;
  return (
    <>
      <h1>{form.resource_type}</h1>
      <p className="subtitle">
        Generated from AWS provider {form.provider_version}. Preview only: creating a request waits for the database
        step (D3), so this form cannot be submitted yet.
      </p>

      <form aria-label={`${form.resource_type} form (preview)`}>
        <fieldset disabled>
          {form.fields.map((field) => (
            <p key={field.name}>
              <label>
                {field.name}
                {field.required ? " (required)" : ""}
                <br />
                {field.kind === "bool" ? (
                  <input type="checkbox" name={field.name} />
                ) : (
                  <input
                    type={field.kind === "number" ? "number" : "text"}
                    name={field.name}
                    required={field.required}
                  />
                )}
              </label>
              <br />
              <small>{field.description || "No description in the provider schema."}</small>
            </p>
          ))}
          <button type="button">Create request (not yet available)</button>
        </fieldset>
      </form>

      {form.unsupported_required.length > 0 && (
        <p>
          Required fields not offered in this step (nested or complex): {form.unsupported_required.join(", ")}.
        </p>
      )}

      <p>
        <Link href="/catalog">Back to the catalog</Link>
      </p>
    </>
  );
}
