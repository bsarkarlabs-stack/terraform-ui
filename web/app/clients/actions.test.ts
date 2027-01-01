import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ provisionClient: vi.fn(), offboardProject: vi.fn() }));
const flags = vi.hoisted(() => ({ featureEnabled: vi.fn() }));

vi.mock("../../lib/api/client-lifecycle", () => api);
vi.mock("../../lib/features", () => flags);

import { offboardProjectAction, provisionClientAction } from "./actions";

const VALID = { slug: "acme-uat", name: "Acme UAT", adminLogin: "acme.admin" };

beforeEach(() => {
  api.provisionClient.mockReset();
  api.offboardProject.mockReset();
  flags.featureEnabled.mockReset();
  flags.featureEnabled.mockResolvedValue(true);
});

describe("provisionClientAction", () => {
  it("refuses everything when the client_lifecycle flag is off, without calling the API", async () => {
    flags.featureEnabled.mockResolvedValue(false);
    const result = await provisionClientAction(VALID);
    expect(result).toMatchObject({ ok: false, message: "Client lifecycle is not available." });
    expect(api.provisionClient).not.toHaveBeenCalled();
  });

  it("checks the fields before the API, and names the bad ones", async () => {
    const result = await provisionClientAction({ ...VALID, slug: "Bad Slug" });
    expect(result).toMatchObject({ ok: false });
    if (!result.ok) expect(result.fields).toHaveProperty("slug");
    expect(api.provisionClient).not.toHaveBeenCalled();
  });

  it("sends the trimmed body and reports the new client", async () => {
    api.provisionClient.mockResolvedValue({ ok: true, data: { slug: "acme-uat", name: "Acme UAT", status: "active" } });
    const result = await provisionClientAction({ ...VALID, name: "  Acme UAT  " });
    expect(api.provisionClient).toHaveBeenCalledWith({ slug: "acme-uat", name: "Acme UAT", admin_login: "acme.admin" });
    expect(result).toEqual({ ok: true, message: "Client acme-uat is provisioned. Its admin is acme.admin." });
  });

  it("shows the platform-administrator message when the API refuses the role", async () => {
    api.provisionClient.mockResolvedValue({ ok: false, kind: "forbidden" });
    const result = await provisionClientAction(VALID);
    expect(result).toMatchObject({ ok: false, message: "Only a platform administrator can do this." });
  });

  it("shows the slug-taken message on a conflict", async () => {
    api.provisionClient.mockResolvedValue({ ok: false, kind: "conflict" });
    const result = await provisionClientAction(VALID);
    expect(result).toMatchObject({ ok: false, message: "A project with this slug already exists.", fields: { slug: "Choose another slug." } });
  });
});

describe("offboardProjectAction", () => {
  it("refuses a confirmation that does not match, without calling the API", async () => {
    const result = await offboardProjectAction({ slug: "acme-uat", confirmSlug: "acme-ua" });
    expect(result).toMatchObject({ ok: false });
    expect(api.offboardProject).not.toHaveBeenCalled();
  });

  it("archives with the confirmed slug and reports what was removed", async () => {
    api.offboardProject.mockResolvedValue({
      ok: true,
      data: { slug: "acme-uat", status: "archived", secret_references_revoked: 2, connection_references_removed: 1 },
    });
    const result = await offboardProjectAction({ slug: "acme-uat", confirmSlug: "acme-uat" });
    expect(api.offboardProject).toHaveBeenCalledWith("acme-uat", "acme-uat");
    expect(result).toEqual({
      ok: true,
      message: "Project acme-uat is archived. 2 secret reference(s) and 1 connection reference(s) were removed. Its history is kept.",
    });
  });
});
