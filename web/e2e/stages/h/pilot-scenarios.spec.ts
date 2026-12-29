// Stage H (phase 07, M6 pilots, UAT only): the pilot screens. Browser-visible IDs: T6-03 (SG impact view), T6-04
// (shared-rule change refused without approval) and T6-05 (pilot scenarios 1 to 3 end to end, architecture 13.1).
// T6-01 (remote state, no VPC created) and T6-02 (policy scan) are Terraform and policy checks, not browser checks.
//
// Every test is test.fixme. The security-group port change form, the impact view, the shared-rule approval and the
// EC2 stack are not on main. The end-to-end scenarios also need Stage G (approval and apply) and the Cursor step,
// which runs through the simulated agent in the test stack.
import { expect, test } from "@playwright/test";
import { PROJECT } from "../../acceptance/support";

// PENDING: the security-group change route (Stage H, T-6.3). Not on main.
const sgChangePath = `/requests/new?project=${PROJECT}&resource_type=aws_security_group_rule`;

test.describe("H-stage", { tag: "@stage-h" }, () => {
  test.fixme("T6-03: the security-group port change form lists every resource attached to the shared group before submit", async ({
    page,
  }) => {
    // Feature needed first: the SG port change form with the impact view (T-6.3). The fixture group has known attachments.
    await page.goto(sgChangePath);
    await page.getByLabel("Security group").fill("sg-g-shared-fixture");
    await page.getByLabel("Port").fill("8443");
    const impact = page.getByRole("region", { name: "Impact" });
    await expect(impact.getByRole("listitem")).toHaveCount(3);
    for (const resource of ["aws_instance.app_a", "aws_instance.app_b", "aws_lb.internal"]) {
      await expect(impact.getByText(resource)).toBeVisible();
    }
    await expect(page.getByRole("button", { name: "Submit request" })).toBeEnabled();
  });

  test.fixme("T6-04: a change to a shared rule cannot be applied without an explicit owner approval, even in UAT", async ({
    page,
  }) => {
    // Feature needed first: the shared-rule approval (T-6.4) on top of the Stage G approval gate. The plan is a UAT plan.
    await page.goto(`/requests/req-h-shared-rule?project=${PROJECT}`);
    await expect(page.getByRole("alert").filter({ hasText: "Shared rule: owner approval required" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Apply" })).toBeDisabled();
  });

  test.fixme("T6-05 pilot scenario 1: a private subnet in an existing UAT VPC, with CIDR, AZ and route table, applies with no collateral replacement", async ({
    page,
  }) => {
    // Feature needed first: Stage G approval and apply, the request flow from preview to verification, and the
    // simulated Cursor agent. Architecture 13.1 item 1. Run against the UAT target only.
    await page.goto(`/requests/new?project=${PROJECT}&resource_type=aws_subnet`);
    await page.getByLabel("VPC").selectOption("vpc-mock-01");
    await page.getByLabel("CIDR block").fill("10.240.240.0/24");
    await page.getByLabel("Availability zone").selectOption("mock-az-a");
    await page.getByRole("button", { name: "Submit request" }).click();
    await expect(page.getByText("Plan: 1 to add, 0 to change, 0 to destroy")).toBeVisible();
    await expect(page.getByText("Collateral replacement: none")).toBeVisible();
    await expect(page.getByText("Verified: subnet exists with CIDR, AZ and route table")).toBeVisible();
  });

  test.fixme("T6-05 pilot scenario 2: a dedicated EC2 stack with its own unique backend, dependency outputs read through remote state", async ({
    page,
  }) => {
    // Feature needed first: the EC2 root stack (T-6.1) and the Stage G apply. Architecture 13.1 item 2. Remote state is
    // read; no VPC is created (T6-01 is checked by the Terraform check, not here).
    await page.goto(`/requests/new?project=${PROJECT}&resource_type=aws_instance`);
    await page.getByLabel("Stack").selectOption("ec2");
    await page.getByRole("button", { name: "Submit request" }).click();
    await expect(page.getByText("Account verified")).toBeVisible();
    await expect(page.getByText("Dependency outputs: read from remote state")).toBeVisible();
    await expect(page.getByText("Backend key: unique to this stack")).toBeVisible();
    await expect(page.getByRole("button", { name: "Approve" })).toBeVisible();
  });

  test.fixme("T6-05 pilot scenario 3: a security-group port change shows the full shared-group impact and needs explicit approval", async ({
    page,
  }) => {
    // Feature needed first: the SG port change form (T-6.3), the shared-rule approval (T-6.4) and the Stage G apply.
    // Architecture 13.1 item 3.
    await page.goto(sgChangePath);
    await page.getByLabel("Security group").fill("sg-g-shared-fixture");
    await page.getByLabel("Port").fill("8443");
    await page.getByRole("button", { name: "Submit request" }).click();
    await expect(page.getByRole("region", { name: "Impact" })).toBeVisible();
    await expect(page.getByRole("alert").filter({ hasText: "Shared rule: owner approval required" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Apply" })).toBeDisabled();
  });
});
