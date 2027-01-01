// Client lifecycle API (J02): provision a second client and offboard (archive) a client project. Server-only.
// Flag client_lifecycle; both routes need a platform administrator. The API checks both on every call.
import { apiPost, segment, type ApiResult } from "./client";

export type ProvisionedClient = { slug: string; name: string; status: string };

export type OffboardedProject = {
  slug: string;
  status: string;
  secret_references_revoked: number;
  connection_references_removed: number;
};

export function provisionClient(body: {
  slug: string;
  name: string;
  admin_login: string;
}): Promise<ApiResult<ProvisionedClient>> {
  return apiPost<ProvisionedClient>("/api/v1/client-lifecycle/clients", body);
}

export function offboardProject(slug: string, confirmSlug: string): Promise<ApiResult<OffboardedProject>> {
  return apiPost<OffboardedProject>(`/api/v1/projects/${segment(slug)}/offboarding`, { confirm_slug: confirmSlug });
}
