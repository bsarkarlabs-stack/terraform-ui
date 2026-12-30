import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, expect, test, vi } from "vitest";
import { featureEnabled } from "./features";

afterEach(() => vi.unstubAllGlobals());

function answer(status: number, body: unknown) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status })));
}

test("a feature is on only when the API says true", async () => {
  answer(200, { project_activation: true, connection_tests: false });
  expect(await featureEnabled("project_activation")).toBe(true);
  answer(200, { project_activation: true, connection_tests: false });
  expect(await featureEnabled("connection_tests")).toBe(false);
  answer(200, { project_activation: true });
  expect(await featureEnabled("simulated_apply")).toBe(false);
});

test("a feature is off when the API refuses or cannot be reached", async () => {
  answer(401, { detail: "no" });
  expect(await featureEnabled("project_activation")).toBe(false);
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("down")));
  expect(await featureEnabled("project_activation")).toBe(false);
});

test("the web names match the API names", () => {
  const names = (path: string, pattern: RegExp) =>
    [...readFileSync(join(process.cwd(), path), "utf8").matchAll(pattern)].map((match) => match[1]).sort();
  const api = names("../api/app/feature_flags.py", /^ {4}"([a-z_]+)": Feature\(/gm);
  expect(api.length).toBeGreaterThan(0);
  expect(names("lib/features.ts", /^ {2}\| "([a-z_]+)"/gm)).toEqual(api);
});
