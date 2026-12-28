import { describe, expect, it } from "vitest";
import { cidrContains, cidrOverlaps, formatCidr, isCidr, ipToInt, parseCidr } from "./cidr";

function mustParse(text: string) {
  const parsed = parseCidr(text);
  if (!isCidr(parsed)) throw new Error(`expected valid CIDR: ${text} (${parsed.error})`);
  return parsed;
}

describe("ipToInt", () => {
  it("rejects leading zeros and out-of-range octets", () => {
    expect(ipToInt("10.010.0.1")).toBeNull();
    expect(ipToInt("10.0.0.256")).toBeNull();
    expect(ipToInt("10.0.0")).toBeNull();
  });

  it("accepts the boundary addresses", () => {
    expect(ipToInt("0.0.0.0")).toBe(0);
    expect(ipToInt("255.255.255.255")).toBe(0xffffffff);
  });
});

describe("parseCidr", () => {
  it("parses a valid subnet", () => {
    expect(formatCidr(mustParse("10.10.3.0/24"))).toBe("10.10.3.0/24");
  });

  it("reports host bits that are not zero and suggests the network", () => {
    const result = parseCidr("10.10.3.5/24");
    expect(isCidr(result)).toBe(false);
    if (!isCidr(result)) expect(result.error).toContain("10.10.3.0/24");
  });

  it("rejects prefixes outside 0 to 32", () => {
    const result = parseCidr("10.0.0.0/33");
    expect(isCidr(result)).toBe(false);
  });

  it("rejects text without a slash", () => {
    expect(isCidr(parseCidr("10.0.0.0"))).toBe(false);
  });
});

describe("containment and overlap", () => {
  it("a /24 inside a /16 is contained", () => {
    expect(cidrContains(mustParse("10.10.0.0/16"), mustParse("10.10.3.0/24"))).toBe(true);
  });

  it("a /24 outside the /16 is not contained", () => {
    expect(cidrContains(mustParse("10.10.0.0/16"), mustParse("10.11.0.0/24"))).toBe(false);
  });

  it("adjacent /24 blocks do not overlap", () => {
    expect(cidrOverlaps(mustParse("10.10.2.0/24"), mustParse("10.10.3.0/24"))).toBe(false);
  });

  it("a /25 inside an existing /24 overlaps it", () => {
    expect(cidrOverlaps(mustParse("10.10.2.0/24"), mustParse("10.10.2.128/25"))).toBe(true);
  });

  it("a /0 contains everything", () => {
    expect(cidrContains(mustParse("0.0.0.0/0"), mustParse("192.168.1.0/24"))).toBe(true);
  });
});
