import { beforeEach, describe, expect, it, vi } from "vitest";
import { postAwsAccount } from "../api/references";
import { REFERENCE_REFUSAL, ROLE_REF_FORMAT_REFUSAL } from "../reference-rules";
import { addAwsAccountAction } from "./manage";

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

  it("shows the API's own refusal reason for the field when the API refuses", async () => {
    const reason = "Use a reference name, not an ID or ARN.";
    vi.mocked(postAwsAccount).mockResolvedValue({
      ok: false,
      kind: "invalid",
      fields: { read_role_ref: "Check this value." },
      refusal: { field: "read_role_ref", reason },
    });
    const result = await addAwsAccountAction(accountInput("uat-read-only"));
    expect(result).toEqual({ ok: false, message: reason, fields: { read_role_ref: reason } });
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
