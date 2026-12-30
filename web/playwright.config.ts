// Browser acceptance tests (Stage C.10). The default base URL is the sbe-e2e test stack (web on 127.0.0.1:13000, API on
// 127.0.0.1:18000; see docker-compose.e2e.yml). The laptop stack (docker-compose.yml, web 3000, API 8000) is not the
// default: set E2E_BASE_URL to use it. Uses the installed Microsoft Edge. Screenshots go to work/screenshots (git-ignored).
// Current-release mandatory browser acceptance is --project=desktop at 1280 px (D-026). Mobile projects stay optional.
import { defineConfig } from "@playwright/test";

// The stage E, F and K specs live in e2e/stages/<stage>/ (matched on the absolute path, either separator).
const STAGES = /[\\/]stages[\\/].*\.spec\.ts$/;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  workers: 1,
  fullyParallel: false,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://127.0.0.1:13000",
    channel: "msedge",
    trace: "off",
    screenshot: "off",
  },
  projects: [
    // The stage specs (e2e/stages/e, f, k) run only in the "stages" project, so they are kept out of these runs.
    { name: "desktop", use: { viewport: { width: 1280, height: 900 } }, grepInvert: /@mobile/, testIgnore: STAGES },
    // Optional, out of scope for the current desktop/laptop release (D-026). Not part of mandatory acceptance.
    { name: "mobile", use: { viewport: { width: 390, height: 844 } }, grep: /@mobile/, testIgnore: STAGES },
    // Optional phone viewport for acceptance specs. Desktop still runs those specs at 1280 px.
    { name: "mobile-acceptance", use: { viewport: { width: 390, height: 844 } }, testMatch: /acceptance\/.*\.spec\.ts$/ },
    // Stage E, F and K browser specs (e2e/stages/e, f, k). Not part of the default run. Select a stage with a tag:
    //   npx playwright test --project=stages --grep @stage-e
    { name: "stages", use: { viewport: { width: 1280, height: 900 } }, testMatch: STAGES },
  ],
});
