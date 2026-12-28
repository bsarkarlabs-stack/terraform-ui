// Standard states for API results (C8-3). Only fixed text is shown, never the API's own message.
import Link from "next/link";
import { ErrorState } from "@/components/ui";

// Unknown project and a project the caller cannot see get the same answer, as in the API (B.2).
export function UnknownOrForbidden({ id }: { id: string }) {
  return (
    <ErrorState title="Project not found">
      <p>
        There is no project you can open with the name <code>{id}</code>. <Link href="/projects">Choose a project</Link>.
      </p>
    </ErrorState>
  );
}

export function ForbiddenState({ what }: { what: string }) {
  return (
    <ErrorState title="Not allowed for your role">
      <p>You do not have permission to {what}. Ask a project admin if you need it.</p>
    </ErrorState>
  );
}
