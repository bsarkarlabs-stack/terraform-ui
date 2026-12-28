// Small IPv4 CIDR helpers used by the subnet form. IPv4 only, unsigned 32-bit math.

export type Cidr = { network: number; prefix: number };

const OCTET = /^(0|[1-9]\d{0,2})$/;

export function ipToInt(ip: string): number | null {
  const parts = ip.split(".");
  if (parts.length !== 4) return null;
  let value = 0;
  for (const part of parts) {
    if (!OCTET.test(part)) return null;
    const n = Number(part);
    if (n > 255) return null;
    value = value * 256 + n;
  }
  return value >>> 0;
}

export function intToIp(value: number): string {
  return [24, 16, 8, 0].map((shift) => (value >>> shift) & 255).join(".");
}

export function maskFor(prefix: number): number {
  return prefix === 0 ? 0 : (0xffffffff << (32 - prefix)) >>> 0;
}

// Parses "a.b.c.d/n". Returns an error string instead of throwing so the form can show it.
export function parseCidr(text: string): Cidr | { error: string } {
  const match = /^([^/]+)\/(\d{1,2})$/.exec(text.trim());
  if (!match) return { error: "Use the form 10.0.0.0/24." };
  const ip = ipToInt(match[1]);
  if (ip === null) return { error: "IP address is not valid IPv4." };
  const prefix = Number(match[2]);
  if (prefix < 0 || prefix > 32) return { error: "Prefix must be between 0 and 32." };
  if ((ip & ~maskFor(prefix)) >>> 0 !== 0) {
    return { error: `Host bits must be zero. Did you mean ${intToIp((ip & maskFor(prefix)) >>> 0)}/${prefix}?` };
  }
  return { network: (ip & maskFor(prefix)) >>> 0, prefix };
}

export function isCidr(value: Cidr | { error: string }): value is Cidr {
  return "network" in value;
}

// True when `inner` is entirely inside `outer`.
export function cidrContains(outer: Cidr, inner: Cidr): boolean {
  return inner.prefix >= outer.prefix && (inner.network & maskFor(outer.prefix)) >>> 0 === outer.network;
}

export function cidrOverlaps(a: Cidr, b: Cidr): boolean {
  return cidrContains(a, b) || cidrContains(b, a);
}

export function formatCidr(c: Cidr): string {
  return `${intToIp(c.network)}/${c.prefix}`;
}
