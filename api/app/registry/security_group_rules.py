"""Security-group request rules (A02). Pure functions. The server enforces them; broad ingress is refused.

Broad ingress means: every protocol, a range wider than /16, a public range wider than /24, or more than
MAX_INGRESS_PORTS ports. There is no override here.
"""

from __future__ import annotations

import re

from app.domain.cidr import CidrError, contains, parse_cidr

MAX_INGRESS_PORTS = 1024
_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{2,62}")
_PRIVATE = tuple(parse_cidr(c) for c in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def validate_security_group(
    *,
    group_name: str,
    direction: str,
    protocol: str,
    from_port: int | None,
    to_port: int | None,
    cidr: str | None,
    source_group_id: str | None,
    affected_consumers: str,
    known_group_ids: frozenset[str],
) -> dict[str, str]:
    """Field errors; an empty dict means valid. known_group_ids are the groups of the chosen VPC."""
    errors: dict[str, str] = {}
    ingress = direction == "ingress"

    if _NAME.fullmatch(group_name) is None or group_name.lower().startswith("sg-"):
        errors["group_name"] = (
            "3 to 63 letters, digits, '-' or '_'; must start with a letter or digit, and not with 'sg-'."
        )
    if direction not in ("ingress", "egress"):
        errors["direction"] = "Choose ingress or egress."
    if protocol not in ("tcp", "udp", "icmp", "all"):
        errors["protocol"] = "Choose tcp, udp, icmp or all."
    elif protocol == "all" and ingress:
        errors["protocol"] = "Ingress on every protocol is not allowed. Choose one protocol."

    if protocol in ("tcp", "udp"):
        if from_port is None or not 1 <= from_port <= 65535:
            errors["from_port"] = "Enter a port from 1 to 65535."
        if to_port is None or not 1 <= to_port <= 65535:
            errors["to_port"] = "Enter a port from 1 to 65535."
        elif from_port is not None and to_port < from_port:
            errors["to_port"] = "The last port must not be below the first port."
        elif ingress and from_port is not None and to_port - from_port >= MAX_INGRESS_PORTS:
            errors["to_port"] = f"Ingress may open at most {MAX_INGRESS_PORTS} ports in one rule."
    elif from_port is not None or to_port is not None:
        errors["from_port"] = "Ports apply to tcp and udp only."

    if bool(cidr) == bool(source_group_id):
        errors["cidr"] = "Give a CIDR range or a security group, not both."
    elif source_group_id:
        if source_group_id not in known_group_ids:
            errors["source_group_id"] = "The security group does not belong to this VPC."
    else:
        try:
            parsed = parse_cidr(cidr or "")
        except CidrError as exc:
            errors["cidr"] = str(exc)
        else:
            private = any(contains(outer, parsed) for outer in _PRIVATE)
            if ingress and parsed.prefix < 16:
                errors["cidr"] = "Broad ingress is denied. Use a range of /16 or narrower."
            elif ingress and not private and parsed.prefix < 24:
                errors["cidr"] = "Broad public ingress is denied. A public range must be /24 or narrower."

    if not 3 <= len(affected_consumers.strip()) <= 500:
        errors["affected_consumers"] = "Name the applications or resources this rule affects (3 to 500 characters)."
    return errors
