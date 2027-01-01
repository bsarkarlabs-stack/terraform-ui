import { notFound } from "next/navigation";
import { RotateTokenForm } from "@/components/token-rotation/RotateTokenForm";
import { ForbiddenState } from "@/components/ApiStates";
import { ErrorState, PageHeader } from "@/components/ui";
import { getMe } from "@/lib/api/projects";
import { featureEnabled } from "@/lib/features";

export const instant = false; // blocking: notFound() gives a real 404 status

// MCP token rotation (I03). Off by default: with the flag off the page is a real 404. Only a platform administrator
// sees the form; the API checks the same role and the current token on every call.
export default async function McpTokenPage() {
  if (!(await featureEnabled("token_rotation"))) notFound();
  const me = await getMe();
  if (!me.ok) return <ErrorState title="Your session could not be checked. Try again in a moment." />;
  if (!me.data.platform_admin) return <ForbiddenState what="rotate the MCP token" />;

  return (
    <>
      <PageHeader
        title="MCP token"
        subtitle="Rotate the platform MCP token. The new token is shown once: copy it before you leave this page."
      />
      <RotateTokenForm />
    </>
  );
}
