import { notFound } from "next/navigation";
import { ClientOffboardForm, ClientProvisionForm } from "@/components/client-lifecycle/client-forms";
import { ForbiddenState } from "@/components/ApiStates";
import { ErrorState, PageHeader } from "@/components/ui";
import { getMe } from "@/lib/api/projects";
import { featureEnabled } from "@/lib/features";

export const instant = false; // blocking: notFound() gives a real 404 status

// Client lifecycle (J02). Off by default: with the flag off the page is a real 404. Only a platform administrator sees
// the forms; the API checks the same role on every call.
export default async function ClientsPage() {
  if (!(await featureEnabled("client_lifecycle"))) notFound();
  const me = await getMe();
  if (!me.ok) return <ErrorState title="Your session could not be checked. Try again in a moment." />;
  if (!me.data.platform_admin) return <ForbiddenState what="manage client lifecycle" />;

  return (
    <>
      <PageHeader
        title="Clients"
        subtitle="Provision a second client, or archive a client project. Platform administrators only."
      />
      <section aria-labelledby="provision-title">
        <h2 id="provision-title">Provision a client</h2>
        <ClientProvisionForm />
      </section>
      <section aria-labelledby="offboard-title">
        <h2 id="offboard-title">Archive a client project</h2>
        <ClientOffboardForm />
      </section>
    </>
  );
}
