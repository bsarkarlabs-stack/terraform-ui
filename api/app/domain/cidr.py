"""IPv4 CIDR helpers. Pure functions, no I/O. Mirrors web/lib/cidr.ts."""

from __future__ import annotations

import re
from dataclasses import dataclass

_OCTET = re.compile(r"0|[1-9][0-9]{0,2}")
_FULL_ADDRESS = 0xFFFFFFFF


class CidrError(ValueError):
    """Raised when text is not a valid IPv4 CIDR. The message is safe to show to users."""


@dataclass(frozen=True)
class Cidr:
    network: int
    prefix: int

    def __str__(self) -> str:
        return f"{int_to_ip(self.network)}/{self.prefix}"


def mask_for(prefix: int) -> int:
    if prefix == 0:
        return 0
    return (_FULL_ADDRESS << (32 - prefix)) & _FULL_ADDRESS


def ip_to_int(ip: str) -> int:
    parts = ip.split(".")
    if len(parts) != 4:
        raise CidrError("IP address is not valid IPv4.")
    value = 0
    for part in parts:
        if _OCTET.fullmatch(part) is None or int(part) > 255:
            raise CidrError("IP address is not valid IPv4.")
        value = value * 256 + int(part)
    return value


def int_to_ip(value: int) -> str:
    return ".".join(str((value >> shift) & 255) for shift in (24, 16, 8, 0))


def parse_cidr(text: str) -> Cidr:
    match = re.fullmatch(r"\s*([^/]+)/(\d{1,2})\s*", text)
    if match is None:
        raise CidrError("Use the form 10.0.0.0/24.")
    ip = ip_to_int(match.group(1))
    prefix = int(match.group(2))
    if prefix > 32:
        raise CidrError("Prefix must be between 0 and 32.")
    if ip & ~mask_for(prefix) & _FULL_ADDRESS:
        network = int_to_ip(ip & mask_for(prefix))
        raise CidrError(f"Host bits must be zero. Did you mean {network}/{prefix}?")
    return Cidr(network=ip & mask_for(prefix), prefix=prefix)


def contains(outer: Cidr, inner: Cidr) -> bool:
    """True when every address of `inner` is inside `outer`."""
    return inner.prefix >= outer.prefix and (inner.network & mask_for(outer.prefix)) == outer.network


def overlaps(a: Cidr, b: Cidr) -> bool:
    return contains(a, b) or contains(b, a)
