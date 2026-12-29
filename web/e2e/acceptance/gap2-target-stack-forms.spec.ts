// GAP-2 (web part): the environment target and stack forms on the Environments page.
// The TEST-ONLY mock of the platform API (gap2-mock-api.ts) was removed. Every test in this file drove that mock
// through `mock.scenario`, so none of them can run now. The test bodies are still in git history at commit ad38d8d
// (origin/dev) under this same path. Re-enable them against the e2e stack or a new mock owned by the team.
import { test } from "@playwright/test";

test.skip(
  "GAP-2 target and stack forms: skipped, the gap2 mock API was removed (bodies in git history at ad38d8d)",
  () => {
    // Intentionally empty: see the header.
  },
);
