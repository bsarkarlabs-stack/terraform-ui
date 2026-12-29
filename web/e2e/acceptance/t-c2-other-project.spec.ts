// T-C2 (browser part): a signed-in user who is not a member of a project opens that project's URLs. They get the
// not-found state, and nothing from the project (its name) is shown. The project is created by the admin, then the
// stack runs as e2e-requester, who is not a member of it. The admin identity is restored at the end, even on failure.
// Not run yet: the sbe-e2e stack is held by the senior reliability developer.
import { expect, test } from "@playwright/test";
import { API_URL, RUN, expectIdentity, stack } from "./support";

test("T-C2: a signed-in non-member gets the not-found state for another project, with nothing from it shown", async ({
  page,
  request,
}) => {
  test.setTimeout(180_000);
  await expectIdentity(request, "e2e-admin");

  const slug = `e2e-c2-${RUN}`.toLowerCase().replace(/[^a-z0-9-]/g, "").slice(0, 60);
  const name = `E2E C2 private ${RUN}`;
  const created = await request.post(`${API_URL}/api/v1/projects`, {
    data: { slug, name, description: "Only the admin who created it is a member." },
  });
  expect(created.status(), await created.text()).toBe(201);

  let switched = false;
  try {
    stack(["identity", "requester"]);
    switched = true;
    await expectIdentity(request, "e2e-requester");

    for (const path of [`/projects/${slug}`, `/projects/${slug}/settings`, `/requests?project=${slug}`, `/users?project=${slug}`]) {
      const response = await page.goto(path);
      const body = await page.locator("body").innerText();
      expect(body, `${path} must not show the project name`).not.toContain(name);
      const notFoundStatus = response?.status() === 404;
      expect(
        notFoundStatus || body.includes("Project not found"),
        `${path} must show the not-found state (404 or "Project not found")`,
      ).toBe(true);
    }
  } finally {
    if (switched) stack(["identity", "admin"]);
  }
});
