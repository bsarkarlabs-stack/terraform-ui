import type { CatalogState } from "./catalog-api";

export const STATE_LABEL: Record<CatalogState, string> = {
  enabled: "Enabled: form offered",
  discovered: "Discovered: not enabled",
  blocked: "Blocked",
};

// The subnet type already has a reviewed page with live validation, so it keeps that page.
export function catalogHref(resourceType: string, state: CatalogState): string | null {
  if (state !== "enabled") return null;
  if (resourceType === "aws_security_group") return "/catalog/security-group";
  return resourceType === "aws_subnet" ? "/catalog/subnet" : `/catalog/${resourceType}`;
}

// Search for the "discovered" list. Plain, case-insensitive substring match on the type name.
export function matchesQuery(resourceType: string, query: string): boolean {
  const q = query.trim().toLowerCase();
  return q === "" || resourceType.toLowerCase().includes(q);
}

export const DISCOVERED_PAGE_SIZE = 100;
