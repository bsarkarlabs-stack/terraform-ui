// Which project roles may do what, for what a page offers. The API decides on every call (api/app/auth/rbac.py);
// these only keep a page from showing a form the caller cannot submit.
export function canCreateRequest(role: string | null | undefined): boolean {
  return role === "requester" || role === "approver" || role === "admin";
}
