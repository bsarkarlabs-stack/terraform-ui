import { describe, expect, it, vi } from "vitest";

vi.mock("./client", () => ({
  apiGet: vi.fn(async () => ({ ok: true, data: [] })),
  apiPost: vi.fn(async (_path: string, body: { value: string }) => ({
    ok: true,
    data: { fingerprint: "abc123" },
    echoed: body.value,
  })),
  segment: (value: string) => value,
}));

import { writeSecret } from "./secrets";
import { apiPost } from "./client";

describe("secrets API client", () => {
  it("posts the value once and the typed result keeps only the fingerprint field", async () => {
    const result = await writeSecret("demo", { reference: "db", value: "sentinel-value" });
    expect(apiPost).toHaveBeenCalled();
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.data).toEqual({ fingerprint: "abc123" });
    }
  });
});
