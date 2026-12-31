import { describe, expect, it } from "vitest";
import { DEFAULT_EC2_PILOT_FORM, SYNTHETIC_ACCOUNT, buildEligibilityBody, errorLines } from "./ec2-pilot";

describe("H02 eligibility body", () => {
  it("is synthetic: evidence and facts never come from the page", () => {
    const body = buildEligibilityBody(DEFAULT_EC2_PILOT_FORM);
    expect(body.evidence_source).toBe("synthetic");
    expect(body.account_ref).toBe(SYNTHETIC_ACCOUNT);
    expect(body.vpc.vpc_id).toBe("vpc-synthetic0001");
    expect(body.security_groups[0]?.open_to_world).toBe(false);
  });

  it("maps the checkboxes and trims the typed values", () => {
    const body = buildEligibilityBody({
      ...DEFAULT_EC2_PILOT_FORM,
      stackSourceDir: "  17-ec2-pilot ",
      rootEncrypted: false,
      sharedGroup: true,
      wildcardIam: true,
      stateKey: " uat/17-ec2-pilot/terraform.tfstate ",
    });
    expect(body.stack_source_dir).toBe("17-ec2-pilot");
    expect(body.volumes[0]?.encrypted).toBe(false);
    expect(body.security_groups[0]?.shared).toBe(true);
    expect(body.profile.wildcard_actions).toBe(true);
    expect(body.state_key).toBe("uat/17-ec2-pilot/terraform.tfstate");
  });

  it("names each refused field with a plain label and keeps unknown fields as they are", () => {
    expect(errorLines({ state_key: "taken", other_field: "x" })).toEqual([
      { label: "Backend state key", message: "taken" },
      { label: "other_field", message: "x" },
    ]);
  });
});
