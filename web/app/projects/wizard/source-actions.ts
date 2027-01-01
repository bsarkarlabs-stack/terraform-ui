"use server";

// Wizard source picker and overview. Server-only. The API checks the flag and the registry; the UI gets names only.
import { getWizardSourceOverview, listWizardSourceNames, type SourceOverview } from "@/lib/api/source-overview";
import { featureEnabled } from "@/lib/features";

const UNAVAILABLE = "Source overview is not available.";

export async function listSourceNamesAction(): Promise<{ ok: true; names: string[] } | { ok: false; message: string }> {
  if (!(await featureEnabled("project_wizard"))) return { ok: false, message: UNAVAILABLE };
  const result = await listWizardSourceNames();
  if (!result.ok) return { ok: false, message: UNAVAILABLE };
  return { ok: true, names: result.data.names };
}

export async function sourceOverviewAction(input: {
  sourceName: string;
  branch: string | null;
}): Promise<{ ok: true; data: SourceOverview } | { ok: false; message: string }> {
  if (!(await featureEnabled("project_wizard"))) return { ok: false, message: UNAVAILABLE };
  const result = await getWizardSourceOverview(input.sourceName, input.branch);
  if (!result.ok) {
    return { ok: false, message: "The source could not be read. Check the name and try again." };
  }
  return { ok: true, data: result.data };
}
