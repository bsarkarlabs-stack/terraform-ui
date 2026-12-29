// Browser acceptance tests (Stage C.10). The default base URL is the sbe-e2e test stack (web on 127.0.0.1:13000, API on
// 127.0.0.1:18000; see docker-compose.e2e.yml). The laptop stack (docker-compose.yml, web 3000, API 8000) is not the
// default: set E2E_BASE_URL to use it. Uses the installed Microsoft Edge. Screenshots go to work/screenshots (git-ignored).
import { defineConfig } from "@playwright/test";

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
    { name: "desktop", use: { viewport: { width: 1280, height: 900 } }, grepInvert: /@mobile/ },
    // Existing mobile checks: the tests tagged @mobile.
    { name: "mobile", use: { viewport: { width: 390, height: 844 } }, grep: /@mobile/ },
    // The Stage C acceptance flows (e2e/acceptance) at the phone viewport. Desktop still runs them at 1280 px.
    { name: "mobile-acceptance", use: { viewport: { width: 390, height: 844 } }, testMatch: /acceptance\/.*\.spec\.ts$/ },
  ],
});
