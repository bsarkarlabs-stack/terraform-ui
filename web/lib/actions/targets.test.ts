import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getConnections } from "../api/audit-and-connections";
import { listTargets } from "../api/projects";
import { listStacks, postStack } from "../api/stacks";
import { postTarget } from "../api/targets";
import { ENVIRONMENT_MISMATCH, WRONG_TARGET } from "../target-stack-form";
import { REFERENCE_REFUSAL } from "../reference-rules";
import { createStackAction, createTargetAction } from "./targets";
import { FIELD_REFUSED_TEXT, REFUSED_VALUES_TEXT } from "./result";

// The API client is mocked: these tests check what the action decides before the call and what it shows after it.
// The bodies follow the GAP-1 contract confirmed on gap/backend-followup (f551fcc).
vi.mock("../api/targets", () => ({
  postTarget: vi.fn(),
}));
vi.mock("../api/audit-and-connections", () => ({ getConnections: vi.fn() }));
vi.mock("../api/projects", () => ({ listTargets: vi.fn() }));
vi.mock("../api/stacks", () => ({ listStacks: vi.fn(), postStack: vi.fn() }));

const FAKE_ACCOUNT_ID = "1".repeat(12);

// The API's reason goes to the server log only (web security review, low item 3). The spy keeps the test output clean.
let serverLog: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  serverLog = vi.spyOn(console, "error").mockImplementation(() => {});
});
afterEach(() => {
  serverLog.mockRestore();
});

const target = {
  slug: "payments",
  key: " uat-network ",
  label: "  UAT network  ",
  awsAccountLabel: "uat-account",
  environment: "uat",
  regionLabel: "eu-west-2",
  branch: "",
};

const stack = {
  slug: "payments",
  targetKey: "uat-network",
  sourceDir: " stacks/network ",
  repositoryLabel: "",
  stateKeyRef: "",
  dependsOn: "",
};

const created = { key: "uat-network", label: "UAT network", environment: "uat", region_label: "eu-west-2", status: "active" };

beforeEach(() => {
  vi.mocked(postTarget).mockReset();
  vi.mocked(postStack).mockReset();
  vi.mocked(getConnections).mockReset();
  vi.mocked(listTargets).mockReset();
  vi.mocked(listStacks).mockReset();
  vi.mocked(getConnections).mockResolvedValue({
    ok: true,
    data: {
      aws_accounts: [{ label: "uat-account", environment: "uat", connection_status: "unverified", status: "active" }],
      repositories: [],
    },
  });
  vi.mocked(listTargets).mockResolvedValue({ ok: true, data: [] });
  vi.mocked(listStacks).mockResolvedValue({ ok: true, data: [] });
});

describe("createTargetAction (GAP-2, GAP-1 contract)", () => {
  it("refuses an invalid region before any API call", async () => {
    const result = await createTargetAction({ ...target, regionLabel: "london" });
    expect(result).toEqual({
      ok: false,
      message: "Fix the highlighted fields.",
      fields: { region_label: "Use an AWS region name, such as eu-west-2." },
    });
    expect(postTarget).not.toHaveBeenCalled();
  });

  it("refuses a missing or malformed key before any API call, and never derives it from the label", async () => {
    const missing = await createTargetAction({ ...target, key: "" });
    expect(missing).toMatchObject({ ok: false, fields: { key: expect.any(String) } });
    const upper = await createTargetAction({ ...target, key: "UAT_Network" });
    expect(upper).toMatchObject({ ok: false, fields: { key: expect.any(String) } });
    expect(postTarget).not.toHaveBeenCalled();
  });

  it("sends the key, label, account reference, environment, region and branch, and no state key", async () => {
    vi.mocked(postTarget).mockResolvedValue({ ok: true, data: created });
    expect(await createTargetAction(target)).toEqual({ ok: true });
    expect(postTarget).toHaveBeenCalledWith("payments", {
      key: "uat-network",
      label: "UAT network",
      aws_account_label: "uat-account",
      environment: "uat",
      region_label: "eu-west-2",
      branch: "main",
    });
    const body = vi.mocked(postTarget).mock.calls[0][1];
    expect(body).not.toHaveProperty("state_key_ref");
  });

  it("the state key is not a target input: an ARN-shaped value in it cannot reach the API", async () => {
    vi.mocked(postTarget).mockResolvedValue({ ok: true, data: created });
    const withState = { ...target, stateKeyRef: `arn:aws:s3:::${FAKE_ACCOUNT_ID}` } as typeof target;
    expect(await createTargetAction(withState)).toEqual({ ok: true });
    expect(vi.mocked(postTarget).mock.calls[0][1]).not.toHaveProperty("state_key_ref");
  });

  it("shows fixed copy next to the field for an unknown AWS account reference, and logs the API reason", async () => {
    const reason = "Choose an AWS account reference that exists in this project.";
    vi.mocked(postTarget).mockResolvedValue({
      ok: false,
      kind: "invalid",
      fields: { aws_account_label: "Check this value." },
      refusal: { field: "aws_account_label", reason },
    });
    expect(await createTargetAction(target)).toEqual({
      ok: false,
      message: REFUSED_VALUES_TEXT,
      fields: { aws_account_label: FIELD_REFUSED_TEXT },
    });
    expect(serverLog).toHaveBeenCalledWith(expect.stringContaining(reason));
  });

  it("shows fixed copy next to the branch field, and logs the API reason", async () => {
    const reason = "Use a plain branch name.";
    vi.mocked(postTarget).mockResolvedValue({
      ok: false,
      kind: "invalid",
      fields: { branch: "Check this value." },
      refusal: { field: "branch", reason },
    });
    expect(await createTargetAction({ ...target, branch: "feature/x" })).toEqual({
      ok: false,
      message: REFUSED_VALUES_TEXT,
      fields: { branch: FIELD_REFUSED_TEXT },
    });
    expect(serverLog).toHaveBeenCalledWith(expect.stringContaining(reason));
  });

  it("shows the form-level duplicate-key wording on a 409, with no field marked", async () => {
    vi.mocked(postTarget).mockResolvedValue({ ok: false, kind: "conflict", detail: "duplicate key" });
    expect(await createTargetAction(target)).toEqual({
      ok: false,
      message: "An environment target with this key already exists in this project. Choose another key.",
      fields: {},
    });
  });

  it("shows the role wording when the caller is not a project admin (403)", async () => {
    vi.mocked(postTarget).mockResolvedValue({ ok: false, kind: "forbidden" });
    expect(await createTargetAction(target)).toEqual({
      ok: false,
      message: "Your role in this project does not allow adding an environment target.",
      fields: {},
    });
  });

  it("shows a generic message for a 422 (unknown or invalid fields), never the raw body", async () => {
    vi.mocked(postTarget).mockResolvedValue({
      ok: false,
      kind: "invalid",
      fields: { state_key_ref: "Check this value." },
    });
    const result = await createTargetAction(target);
    expect(result).toEqual({
      ok: false,
      message: "The platform did not accept these values.",
      fields: { state_key_ref: "Check this value." },
    });
    expect(JSON.stringify(result)).not.toContain("detail");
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

  it("refuses a uat account with production on the environment field, and does not call the API", async () => {
    const result = await createTargetAction({ ...target, environment: "production" });
    expect(result).toEqual({
      ok: false,
      message: "Fix the highlighted fields.",
      fields: { environment: ENVIRONMENT_MISMATCH },
    });
    expect(postTarget).not.toHaveBeenCalled();
  });

  it("refuses a duplicate key from the current target list before any API write", async () => {
    vi.mocked(listTargets).mockResolvedValue({ ok: true, data: [created] });
    const result = await createTargetAction({ ...target, key: "uat-network" });
    expect(result).toMatchObject({ ok: false, fields: { key: expect.any(String) } });
    expect(postTarget).not.toHaveBeenCalled();
  });
});

describe("createStackAction (GAP-2, GAP-1 contract)", () => {
  beforeEach(() => {
    vi.mocked(listTargets).mockResolvedValue({ ok: true, data: [created] });
  });

  it("refuses a folder that climbs out of the source before any API call", async () => {
    const result = await createStackAction({ ...stack, sourceDir: "../outside" });
    expect(result).toMatchObject({ ok: false, fields: { source_dir: expect.any(String) } });
    expect(postStack).not.toHaveBeenCalled();
  });

  it("refuses an ARN or account ID as the repository label before any API call", async () => {
    const result = await createStackAction({ ...stack, repositoryLabel: FAKE_ACCOUNT_ID });
    expect(result).toMatchObject({ ok: false, fields: { repository_label: REFERENCE_REFUSAL } });
    expect(postStack).not.toHaveBeenCalled();
  });

  it("sends target_key, source_dir, and null for the empty optional reference names; no name field", async () => {
    vi.mocked(postStack).mockResolvedValue({
      ok: true,
      data: { target_key: "uat-network", source_dir: "stacks/network", state_key_ref: null, status: "active" },
    });
    expect(await createStackAction(stack)).toEqual({ ok: true });
    expect(postStack).toHaveBeenCalledWith("payments", {
      target_key: "uat-network",
      source_dir: "stacks/network",
      repository_label: null,
      state_key_ref: null,
      depends_on: null,
    });
    expect(vi.mocked(postStack).mock.calls[0][1]).not.toHaveProperty("name");
  });

  it("sends the chosen repository and state key reference when given", async () => {
    vi.mocked(postStack).mockResolvedValue({
      ok: true,
      data: { target_key: "uat-network", source_dir: "stacks/network", state_key_ref: "uat/network", status: "active" },
    });
    await createStackAction({ ...stack, repositoryLabel: "platform-terraform", stateKeyRef: "uat/network" });
    expect(postStack).toHaveBeenCalledWith("payments", {
      target_key: "uat-network",
      source_dir: "stacks/network",
      repository_label: "platform-terraform",
      state_key_ref: "uat/network",
      depends_on: null,
    });
  });

  it("shows fixed copy for a folder that is not a root stack, and logs the API reason", async () => {
    const reason = "The folder is not a root stack of the verified source.";
    vi.mocked(postStack).mockResolvedValue({
      ok: false,
      kind: "invalid",
      fields: { source_dir: "Check this value." },
      refusal: { field: "source_dir", reason },
    });
    expect(await createStackAction(stack)).toEqual({
      ok: false,
      message: REFUSED_VALUES_TEXT,
      fields: { source_dir: FIELD_REFUSED_TEXT },
    });
    expect(serverLog).toHaveBeenCalledWith(expect.stringContaining(reason));
  });

  it("shows fixed copy next to the state key field for an invalid reference, and logs the API reason", async () => {
    const reason = "Use a reference name, not an ID or ARN.";
    vi.mocked(postStack).mockResolvedValue({
      ok: false,
      kind: "invalid",
      fields: { state_key_ref: "Check this value." },
      refusal: { field: "state_key_ref", reason },
    });
    expect(await createStackAction({ ...stack, stateKeyRef: "uat/network" })).toEqual({
      ok: false,
      message: REFUSED_VALUES_TEXT,
      fields: { state_key_ref: FIELD_REFUSED_TEXT },
    });
    expect(serverLog).toHaveBeenCalledWith(expect.stringContaining(reason));
  });

  it("keeps the fixed wording for a refusal with no reason", async () => {
    vi.mocked(postStack).mockResolvedValue({ ok: false, kind: "invalid", fields: null });
    expect(await createStackAction(stack)).toEqual({
      ok: false,
      message: "The platform did not accept these values.",
      fields: {},
    });
  });

  it("shows the role wording when the caller is not an admin (403)", async () => {
    vi.mocked(postStack).mockResolvedValue({ ok: false, kind: "forbidden" });
    expect(await createStackAction(stack)).toEqual({
      ok: false,
      message: "Your role in this project does not allow adding a stack.",
      fields: {},
    });
  });

  it("shows the form-level duplicate wording on a 409 (target and folder, or state key)", async () => {
    vi.mocked(postStack).mockResolvedValue({ ok: false, kind: "conflict", detail: "duplicate" });
    expect(await createStackAction(stack)).toEqual({
      ok: false,
      message: "A stack for this environment target and folder, or with this state key reference, already exists in this project.",
      fields: {},
    });
  });

  it("shows a generic message for a 422, never the raw body", async () => {
    vi.mocked(postStack).mockResolvedValue({ ok: false, kind: "invalid", fields: null });
    expect(await createStackAction(stack)).toEqual({
      ok: false,
      message: "The platform did not accept these values.",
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

  it("shows fixed copy on target_key when the chosen target is unknown, and logs the API reason", async () => {
    const reason = "Choose an environment target of this project.";
    vi.mocked(postStack).mockResolvedValue({
      ok: false,
      kind: "invalid",
      fields: { target_key: "Check this value." },
      refusal: { field: "target_key", reason },
    });
    expect(await createStackAction(stack)).toEqual({
      ok: false,
      message: REFUSED_VALUES_TEXT,
      fields: { target_key: FIELD_REFUSED_TEXT },
    });
    expect(serverLog).toHaveBeenCalledWith(expect.stringContaining(reason));
  });

  it("refuses a target that is not in the project before any API write", async () => {
    vi.mocked(listTargets).mockResolvedValue({
      ok: true,
      data: [{ key: "other-target", label: "Other", environment: "uat", region_label: "eu-west-2", status: "active" }],
    });
    const result = await createStackAction(stack);
    expect(result).toEqual({
      ok: false,
      message: "Fix the highlighted fields.",
      fields: { target_key: WRONG_TARGET },
    });
    expect(postStack).not.toHaveBeenCalled();
  });

  it("refuses a cyclic dependency before any API write", async () => {
    vi.mocked(listStacks).mockResolvedValue({
      ok: true,
      data: [
        {
          target_key: "uat-network",
          source_dir: "stacks/app",
          state_key_ref: null,
          status: "active",
          depends_on: "uat-network:stacks/network",
        },
      ],
    });
    const result = await createStackAction({ ...stack, dependsOn: "uat-network:stacks/app" });
    expect(result).toMatchObject({ ok: false, fields: { depends_on: expect.any(String) } });
    expect(postStack).not.toHaveBeenCalled();
  });

  it("sends the dependency name when given", async () => {
    vi.mocked(postStack).mockResolvedValue({
      ok: true,
      data: {
        target_key: "uat-network",
        source_dir: "stacks/network",
        state_key_ref: null,
        status: "active",
        depends_on: "uat-network:stacks/app",
      },
    });
    await createStackAction({ ...stack, dependsOn: "uat-network:stacks/app" });
    expect(postStack).toHaveBeenCalledWith("payments", {
      target_key: "uat-network",
      source_dir: "stacks/network",
      repository_label: null,
      state_key_ref: null,
      depends_on: "uat-network:stacks/app",
    });
  });
});
