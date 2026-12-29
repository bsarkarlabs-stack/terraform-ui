// Stage I (docs/design/stage-i-plan.md, T-SI-13, browser part; extends SEC-T01): a sentinel secret value placed in the
// aws_secrets_manager stub never appears in what the browser shows. The API and log parts of T-SI-13 and the revoked
// reference check (SEC-T02) are API tests, not here.
//
// test.fixme: the aws_secrets_manager provider (SI-6.1) is not on main. The pilot provider is compose_file, and it has
// no stub that places a sentinel into the browser-visible pages. The write-only entry (SI-6.2) is not built either.
import { expect, test } from "@playwright/test";
import { CONNECTED_PAGES } from "../../helpers";

// PENDING: the sentinel. A fake value that is unique per run, placed only in the stub provider. Never a real credential.
const SENTINEL = "SBE-SENTINEL-DO-NOT-SHOW-7f3a9c";

test.describe("I-stage", { tag: "@stage-i" }, () => {
  test.fixme("T-SI-13: the sentinel in the aws_secrets_manager stub is absent from every connected page the browser renders", async ({
    page,
  }) => {
    // Feature needed first: the aws_secrets_manager provider behind SecretProvider (SI-6.1) with its stub, and a
    // reference whose value is that sentinel. The secrets page shows the fingerprint and status only.
    for (const { name, path } of CONNECTED_PAGES) {
      const response = await page.goto(path);
      expect(response?.status(), `${name} must load`).toBeLessThan(500);
      const body = await page.locator("body").innerText();
      expect(body, `${name} must not show the secret value`).not.toContain(SENTINEL);
      const html = await page.content();
      expect(html, `${name} must not carry the secret value in the HTML`).not.toContain(SENTINEL);
    }
  });
});
