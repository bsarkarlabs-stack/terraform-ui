import { defineConfig } from "vitest/config";

// Unit and contract tests only. The browser tests in e2e/ run with Playwright (npm run test:e2e).
export default defineConfig({
  test: {
    exclude: ["e2e/**", "node_modules/**", ".next/**"],
  },
});
