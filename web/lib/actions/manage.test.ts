import { beforeEach, describe, expect, it, vi } from "vitest";
import { failureFor } from "../api/client";
import { addMember, changeMemberRole, postAwsAccount, postRepository, removeMember } from "../api/references";
import { REFERENCE_REFUSAL, ROLE_REF_FORMAT_REFUSAL } from "../reference-rules";
import {
  addAwsAccountAction,
  addMemberAction,
  addRepositoryAction,
  changeMemberRoleAction,
  removeMemberAction,
} from "./manage";

// The references API is mocked: these tests check what the action decides before and after the call.
vi.mock("../api/references", () => ({
  postAwsAccount: vi.fn(),
  postRepository: vi.fn(),
  addMember: vi.fn(),
  changeMemberRole: vi.fn(),
  removeMember: vi.fn(),
  PROJECT_ROLES: ["viewer", "requester", "approver", "auditor", "admin"],
}));

// Fixture values only. The 12-digit value is a placeholder of ones, not an account.
const FAKE_ACCOUNT_ID = "1".repeat(12);
const FAKE_ARN = `arn:aws:iam::${FAKE_ACCOUNT_ID}:role/example`;

function accountInput(readRoleRef: string) {
  return { slug: "payments", label: "UAT account", environment: "uat", accountRef: "uat-ref", readRoleRef };
}

beforeEach(() => {
  vi.mocked(postAwsAccount).mockReset();
});

describe("AWS account form: role reference (GAP-3, UI part)", () => {
  it("refuses an ARN before any API call, with the API's reference text", async () => {
    const result = await addAwsAccountAction(accountInput(FAKE_ARN));
    expect(result).toEqual({ ok: false, message: "Fix the highlighted fields.", fields: { read_role_ref: REFERENCE_REFUSAL } });
    expect(postAwsAccount).not.toHaveBeenCalled();
  });

  it("refuses a 12-digit account ID before any API call", async () => {
    const result = await addAwsAccountAction(accountInput(FAKE_ACCOUNT_ID));
    expect(result).toMatchObject({ ok: false, fields: { read_role_ref: REFERENCE_REFUSAL } });
    expect(postAwsAccount).not.toHaveBeenCalled();
  });

  it("refuses a value that is not a short name", async () => {
    const result = await addAwsAccountAction(accountInput("Not A Name"));
    expect(result).toMatchObject({ ok: false, fields: { read_role_ref: ROLE_REF_FORMAT_REFUSAL } });
    expect(postAwsAccount).not.toHaveBeenCalled();
  });

  it("sends a short name to the API, and sends null when none is set", async () => {
    vi.mocked(postAwsAccount).mockResolvedValue({ ok: true, data: { label: "UAT account", status: "unverified" } });
    expect(await addAwsAccountAction(accountInput("uat-read-only"))).toEqual({ ok: true });
    expect(postAwsAccount).toHaveBeenLastCalledWith("payments", expect.objectContaining({ read_role_ref: "uat-read-only" }));

    expect(await addAwsAccountAction(accountInput(""))).toEqual({ ok: true });
    expect(postAwsAccount).toHaveBeenLastCalledWith("payments", expect.objectContaining({ read_role_ref: null }));
  });

  it("shows fixed field copy when the API refuses, and logs the API reason on the server only", async () => {
    const reason = "Use a reference name, not an ID or ARN.";
    const serverLog = vi.spyOn(console, "error").mockImplementation(() => {});
    vi.mocked(postAwsAccount).mockResolvedValue({
      ok: false,
      kind: "invalid",
      fields: { read_role_ref: "Check this value." },
      refusal: { field: "read_role_ref", reason },
    });
    const result = await addAwsAccountAction(accountInput("uat-read-only"));
    expect(result).toEqual({
      ok: false,
      message: "The platform did not accept these values.",
      fields: { read_role_ref: "Check this value." },
    });
    expect(JSON.stringify(result)).not.toContain(reason);
    expect(serverLog).toHaveBeenCalledWith(expect.stringContaining(reason));
    serverLog.mockRestore();
  });

  it("keeps the fixed wording for an invalid response without a reason", async () => {
    vi.mocked(postAwsAccount).mockResolvedValue({ ok: false, kind: "invalid", fields: { label: "Check this value." } });
    expect(await addAwsAccountAction(accountInput("uat-read-only"))).toEqual({
      ok: false,
      message: "The platform did not accept these values.",
      fields: { label: "Check this value." },
    });
  });

  it("keeps the fixed wording for a server error", async () => {
    vi.mocked(postAwsAccount).mockResolvedValue({ ok: false, kind: "unavailable" });
    expect(await addAwsAccountAction(accountInput("uat-read-only"))).toEqual({
      ok: false,
      message: "The change could not be saved. Try again in a moment.",
      fields: {},
    });
  });
});

// Every action here changes data. The API checks the caller's identity on each write route and answers 401 when there
// is none. The web has no login of its own yet (D2), so a 401 must be shown as a sign-in answer, never as saved.
const SIGN_IN = { ok: false, message: "Sign in to make this change.", fields: {} };

describe("write actions: a 401 from the API is a sign-in answer, never a saved change (web security review, low item 1)", () => {
  it("does not report the AWS account as saved", async () => {
    vi.mocked(postAwsAccount).mockResolvedValueOnce({ ok: false, kind: "unauthorized" });
    expect(await addAwsAccountAction(accountInput("uat-read-only"))).toEqual(SIGN_IN);
  });

  it("does not report the repository as saved", async () => {
    vi.mocked(postRepository).mockResolvedValueOnce({ ok: false, kind: "unauthorized" });
    const input = { slug: "payments", label: "Platform", repoRef: "acme/platform", defaultBranch: "main" };
    expect(await addRepositoryAction(input)).toEqual(SIGN_IN);
  });

  it("does not report the member as added", async () => {
    vi.mocked(addMember).mockResolvedValueOnce({ ok: false, kind: "unauthorized" });
    expect(await addMemberAction({ slug: "payments", login: "alice", role: "viewer" })).toEqual(SIGN_IN);
  });

  it("does not report the role as changed", async () => {
    vi.mocked(changeMemberRole).mockResolvedValueOnce({ ok: false, kind: "unauthorized" });
    expect(await changeMemberRoleAction({ slug: "payments", login: "alice", role: "approver" })).toEqual(SIGN_IN);
  });

  it("does not report the member as removed", async () => {
    vi.mocked(removeMember).mockResolvedValueOnce({ ok: false, kind: "unauthorized" });
    expect(await removeMemberAction({ slug: "payments", login: "alice" })).toEqual(SIGN_IN);
  });
});

describe("a 500 answer never reaches the page (web security review, low item 3)", () => {
  it("shows the fixed wording whatever the 500 body says", async () => {
    const leak = 'relation "members" does not exist at db.internal:5432';
    vi.mocked(postRepository).mockResolvedValueOnce({ ok: false, ...failureFor(500, { detail: leak }) });
    const input = { slug: "payments", label: "Platform", repoRef: "acme/platform", defaultBranch: "main" };
    const result = await addRepositoryAction(input);
    expect(result).toEqual({
      ok: false,
      message: "The change could not be saved. Try again in a moment.",
      fields: {},
    });
    expect(JSON.stringify(result)).not.toContain("db.internal");
  });
});
