import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { ResourceRequestForm } from "@/components/ResourceRequestForm";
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
        Generated from AWS provider {form.provider_version}. Creating a request from this form is not connected yet. Use{" "}
        <Link href="/requests/new">New change</Link> to create one.
      </p>

      <div className="notice warn" role="note">
        <strong>Temporary.</strong> The prompt builder below is a stopgap for testing with Cursor. It creates no request.
        Requests are stored, and Cursor claims them through the queue, when you use New change. This form does not create a request yet.
      </div>

      <ResourceRequestForm form={form} />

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
