import { beforeEach, describe, expect, it, vi } from "vitest";
import { postStack, postTarget } from "../api/targets";
import { REFERENCE_REFUSAL } from "../reference-rules";
import { createStackAction, createTargetAction } from "./targets";

// The API client is mocked: these tests check what the action decides before the call and what it shows after it.
vi.mock("../api/targets", () => ({
  postTarget: vi.fn(),
  postStack: vi.fn(),
}));

const FAKE_ACCOUNT_ID = "1".repeat(12);

const target = {
  slug: "payments",
  label: "  UAT network  ",
  awsAccountLabel: "uat-account",
  environment: "uat",
  regionLabel: "eu-west-2",
  branch: "",
  stateKeyRef: "",
};

const stack = { slug: "payments", targetKey: "uat-network", sourceDir: " stacks/network ", stateKeyRef: "" };

beforeEach(() => {
  vi.mocked(postTarget).mockReset();
  vi.mocked(postStack).mockReset();
});

describe("createTargetAction (GAP-2)", () => {
  it("refuses an invalid region before any API call", async () => {
    const result = await createTargetAction({ ...target, regionLabel: "london" });
    expect(result).toEqual({
      ok: false,
      message: "Fix the highlighted fields.",
      fields: { region_label: "Use an AWS region name, such as eu-west-2." },
    });
    expect(postTarget).not.toHaveBeenCalled();
  });

  it("refuses an ARN or account ID in the state key reference before any API call", async () => {
    const result = await createTargetAction({ ...target, stateKeyRef: FAKE_ACCOUNT_ID });
    expect(result).toMatchObject({ ok: false, fields: { state_key_ref: REFERENCE_REFUSAL } });
    expect(postTarget).not.toHaveBeenCalled();
  });

  it("sends the trimmed values, with main as the default branch and no state key when empty", async () => {
    vi.mocked(postTarget).mockResolvedValue({
      ok: true,
      data: { key: "uat-network", label: "UAT network", environment: "uat", region_label: "eu-west-2", status: "active" },
    });
    expect(await createTargetAction(target)).toEqual({ ok: true });
    expect(postTarget).toHaveBeenCalledWith("payments", {
      label: "UAT network",
      aws_account_label: "uat-account",
      environment: "uat",
      region_label: "eu-west-2",
      branch: "main",
      state_key_ref: null,
    });
  });

  it("shows the API's refusal reason for the field it names", async () => {
    const reason = "Use a plain branch name.";
    vi.mocked(postTarget).mockResolvedValue({
      ok: false,
      kind: "invalid",
      fields: { branch: "Check this value." },
      refusal: { field: "branch", reason },
    });
    expect(await createTargetAction({ ...target, branch: "feature/x" })).toEqual({
      ok: false,
      message: reason,
      fields: { branch: reason },
    });
  });

  it("shows the form-level duplicate wording on a conflict, with no field marked", async () => {
    vi.mocked(postTarget).mockResolvedValue({ ok: false, kind: "conflict" });
    expect(await createTargetAction(target)).toEqual({
      ok: false,
      message: "An environment target with this name already exists in this project. Choose another name.",
      fields: {},
    });
  });

  it("shows the role wording when the caller is not a project admin (permission state)", async () => {
    vi.mocked(postTarget).mockResolvedValue({ ok: false, kind: "forbidden" });
    expect(await createTargetAction(target)).toEqual({
      ok: false,
      message: "Your role in this project does not allow adding an environment target.",
      fields: {},
    });
  });

  it("shows the API's field errors next to their fields, under one form message", async () => {
    vi.mocked(postTarget).mockResolvedValue({
      ok: false,
      kind: "invalid",
      fields: { region_label: "Check this value.", environment: "Check this value." },
    });
    expect(await createTargetAction(target)).toEqual({
      ok: false,
      message: "The platform did not accept these values.",
      fields: { region_label: "Check this value.", environment: "Check this value." },
    });
  });

  it("shows the fixed wording for a server error, never the API text", async () => {
    vi.mocked(postTarget).mockResolvedValue({ ok: false, kind: "unavailable" });
    expect(await createTargetAction(target)).toEqual({
      ok: false,
      message: "The change could not be saved. Try again in a moment.",
      fields: {},
    });
  });

  it("shows the not-available wording for a project the caller cannot use", async () => {
    vi.mocked(postTarget).mockResolvedValue({ ok: false, kind: "not_found" });
    expect(await createTargetAction(target)).toEqual({
      ok: false,
      message: "This project is not available to you.",
      fields: {},
    });
  });
});

describe("createStackAction (GAP-2)", () => {
  it("refuses a folder that climbs out of the source before any API call", async () => {
    const result = await createStackAction({ ...stack, sourceDir: "../outside" });
    expect(result).toMatchObject({ ok: false, fields: { source_dir: expect.any(String) } });
    expect(postStack).not.toHaveBeenCalled();
  });

  it("sends the trimmed folder and no state key when empty", async () => {
    vi.mocked(postStack).mockResolvedValue({
      ok: true,
      data: { target_key: "uat-network", source_dir: "stacks/network", status: "active" },
    });
    expect(await createStackAction(stack)).toEqual({ ok: true });
    expect(postStack).toHaveBeenCalledWith("payments", {
      target_key: "uat-network",
      source_dir: "stacks/network",
      state_key_ref: null,
    });
  });

  it("shows the API's reason when the folder is not in the verified source", async () => {
    const reason = "The folder is not in the verified source.";
    vi.mocked(postStack).mockResolvedValue({
      ok: false,
      kind: "invalid",
      fields: { source_dir: "Check this value." },
      refusal: { field: "source_dir", reason },
    });
    expect(await createStackAction(stack)).toEqual({ ok: false, message: reason, fields: { source_dir: reason } });
  });

  it("keeps the fixed wording for a refusal with no reason", async () => {
    vi.mocked(postStack).mockResolvedValue({ ok: false, kind: "invalid", fields: null });
    expect(await createStackAction(stack)).toEqual({
      ok: false,
      message: "The platform did not accept these values.",
      fields: {},
    });
  });

  it("shows the role wording when the caller is not an admin", async () => {
    vi.mocked(postStack).mockResolvedValue({ ok: false, kind: "forbidden" });
    expect(await createStackAction(stack)).toEqual({
      ok: false,
      message: "Your role in this project does not allow adding a stack.",
      fields: {},
    });
  });

  it("shows the form-level duplicate wording when the stack already exists in the project", async () => {
    vi.mocked(postStack).mockResolvedValue({ ok: false, kind: "conflict" });
    expect(await createStackAction(stack)).toEqual({
      ok: false,
      message: "A stack for this environment target and folder already exists in this project.",
      fields: {},
    });
  });

  it("shows the fixed wording for a server error on a stack, never the API text", async () => {
    vi.mocked(postStack).mockResolvedValue({ ok: false, kind: "unavailable" });
    expect(await createStackAction(stack)).toEqual({
      ok: false,
      message: "The change could not be saved. Try again in a moment.",
      fields: {},
    });
  });

  it("shows the API field error on target_key when the chosen target is unknown", async () => {
    vi.mocked(postStack).mockResolvedValue({
      ok: false,
      kind: "invalid",
      fields: { target_key: "Check this value." },
    });
    expect(await createStackAction(stack)).toEqual({
      ok: false,
      message: "The platform did not accept these values.",
      fields: { target_key: "Check this value." },
    });
  });
});
