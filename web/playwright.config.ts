// Browser acceptance tests (Stage C.10). They run against the Docker stack on localhost (web on 3000, API on 8000),
// using the installed Microsoft Edge. Screenshots go to work/screenshots (git-ignored).
import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  workers: 1,
  fullyParallel: false,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://127.0.0.1:3000",
    channel: "msedge",
    trace: "off",
    screenshot: "off",
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 900 } }, grepInvert: /@mobile/ },
    { name: "mobile", use: { viewport: { width: 390, height: 844 } }, grep: /@mobile/ },
  ],
});
