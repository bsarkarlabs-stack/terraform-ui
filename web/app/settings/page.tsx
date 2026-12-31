import { OwnerSettings } from "@/components/OwnerSettings";
import { PageHeader } from "@/components/ui";
import { loadOwnerPlaceholders } from "@/lib/owner-placeholders";

// Settings: owner-level facts (DEV-15). Every value is a placeholder until the owner confirms it. The values come from
// the fixture in lib/owner-placeholders.ts because the API route is not on this branch yet. No external call is made.
export default function SettingsPage() {
  const load = loadOwnerPlaceholders();
  return (
    <>
      <PageHeader
        title="Settings"
        mock
        subtitle="Owner-level facts for this platform. Each value is a placeholder until the owner confirms it."
      />
      <OwnerSettings load={load} />
    </>
  );
}
