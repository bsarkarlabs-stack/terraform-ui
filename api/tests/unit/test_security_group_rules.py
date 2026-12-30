import pytest

from app.registry.security_group_rules import validate_security_group

GOOD = {
    "group_name": "app-web",
    "direction": "ingress",
    "protocol": "tcp",
    "from_port": 443,
    "to_port": 443,
    "cidr": "10.0.0.0/16",
    "source_group_id": None,
    "affected_consumers": "web service",
    "known_group_ids": frozenset({"sg-1"}),
}


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"cidr": None, "source_group_id": "sg-1"},
        {"cidr": "203.0.113.7/32"},
        {"direction": "egress", "protocol": "all", "from_port": None, "to_port": None, "cidr": "0.0.0.0/0"},
    ],
)
def test_accepted_rules(changes: dict) -> None:
    assert validate_security_group(**(GOOD | changes)) == {}


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"cidr": "0.0.0.0/0"}, "cidr"),
        ({"cidr": "10.0.0.0/8"}, "cidr"),
        ({"cidr": "203.0.0.0/16"}, "cidr"),
        ({"protocol": "all", "from_port": None, "to_port": None}, "protocol"),
        ({"from_port": 1, "to_port": 65535}, "to_port"),
        ({"from_port": None}, "from_port"),
        ({"protocol": "icmp"}, "from_port"),
        ({"to_port": 80}, "to_port"),
        ({"source_group_id": "sg-1"}, "cidr"),
        ({"cidr": None, "source_group_id": "sg-9"}, "source_group_id"),
        ({"affected_consumers": " "}, "affected_consumers"),
        ({"group_name": "sg-abc"}, "group_name"),
    ],
)
def test_refused_rules(changes: dict, field: str) -> None:
    assert field in validate_security_group(**(GOOD | changes))
