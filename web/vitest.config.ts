import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// Unit and contract tests only. The browser tests in e2e/ run with Playwright (npm run test:e2e).
export default defineConfig({
  // The same "@/" alias as tsconfig.json paths, so a component that imports "@/..." can be rendered in a test (A02).
  resolve: {
    alias: { "@": fileURLToPath(new URL("./", import.meta.url)) },
  },
  test: {
    exclude: ["e2e/**", "node_modules/**", ".next/**"],
  },
});
