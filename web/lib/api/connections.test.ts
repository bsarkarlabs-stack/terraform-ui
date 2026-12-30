import { describe, expect, it, vi } from "vitest";

vi.mock("./client", () => ({
  apiGet: vi.fn(async () => ({ ok: true, data: [] })),
  apiPost: vi.fn(async () => ({ ok: true, data: { kind: "git", label: "repo", reference: "platform-repo" } })),
  segment: (value: string) => value,
}));

import { listConnections, retryConnection, saveConnection, testConnection } from "./connections";
import { apiGet, apiPost } from "./client";

describe("connections API client", () => {
  it("reads and writes only the connection-refs paths", async () => {
    await listConnections("demo");
    await saveConnection("demo", { kind: "git", label: "repo", reference: "platform-repo" });
    await testConnection("demo", { kind: "git", label: "repo" });
    await retryConnection("demo", { kind: "git", label: "repo" });
    expect(apiGet).toHaveBeenCalledWith("/api/v1/projects/demo/connection-refs");
    expect(apiPost).toHaveBeenCalledWith("/api/v1/projects/demo/connection-refs", {
      kind: "git",
      label: "repo",
      reference: "platform-repo",
    });
    expect(apiPost).toHaveBeenCalledWith("/api/v1/projects/demo/connection-refs/test", { kind: "git", label: "repo" });
    expect(apiPost).toHaveBeenCalledWith("/api/v1/projects/demo/connection-refs/retry", { kind: "git", label: "repo" });
  });
});
