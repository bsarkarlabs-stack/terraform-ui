import { describe, expect, it } from "vitest";
import { offboardFieldError, provisionFieldErrors } from "./client-lifecycle";

const GOOD = { slug: "acme-uat", name: "Acme UAT", adminLogin: "acme.admin" };

describe("provisionFieldErrors", () => {
  it("accepts a valid slug, name and admin login", () => {
    expect(provisionFieldErrors(GOOD)).toEqual({});
  });

  it("refuses a slug the API would refuse: upper case, leading hyphen, too short", () => {
    expect(provisionFieldErrors({ ...GOOD, slug: "Acme" })).toHaveProperty("slug");
    expect(provisionFieldErrors({ ...GOOD, slug: "-acme" })).toHaveProperty("slug");
    expect(provisionFieldErrors({ ...GOOD, slug: "ab" })).toHaveProperty("slug");
  });

  it("refuses an empty or over-long name, and a name with an account number or ARN", () => {
    expect(provisionFieldErrors({ ...GOOD, name: "   " })).toHaveProperty("name");
    expect(provisionFieldErrors({ ...GOOD, name: "x".repeat(121) })).toHaveProperty("name");
    expect(provisionFieldErrors({ ...GOOD, name: "Acme 123456789012" })).toHaveProperty("name");
    expect(provisionFieldErrors({ ...GOOD, name: "arn:aws:iam::1" })).toHaveProperty("name");
  });

  it("refuses an admin login with spaces or other characters", () => {
    expect(provisionFieldErrors({ ...GOOD, adminLogin: "acme admin" })).toHaveProperty("adminLogin");
    expect(provisionFieldErrors({ ...GOOD, adminLogin: "" })).toHaveProperty("adminLogin");
  });
});

describe("offboardFieldError", () => {
  it("returns null only when the confirmation matches the slug exactly", () => {
    expect(offboardFieldError("acme-uat", "acme-uat")).toBeNull();
    expect(offboardFieldError("acme-uat", "acme-ua")).not.toBeNull();
    expect(offboardFieldError("acme-uat", "ACME-UAT")).not.toBeNull();
  });

  it("refuses a slug that is not well formed", () => {
    expect(offboardFieldError("Not Valid", "Not Valid")).not.toBeNull();
  });
});
