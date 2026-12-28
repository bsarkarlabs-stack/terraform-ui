import pytest

from app.domain.cidr import CidrError, contains, overlaps, parse_cidr


def test_parses_valid_subnet() -> None:
    assert str(parse_cidr("10.10.3.0/24")) == "10.10.3.0/24"


def test_host_bits_set_is_rejected_with_suggestion() -> None:
    with pytest.raises(CidrError, match=r"10\.10\.3\.0/24"):
        parse_cidr("10.10.3.5/24")


@pytest.mark.parametrize("text", ["10.0.0.0", "10.0.0.0/33", "10.010.0.0/16", "10.0.0.256/24", "10.0.0/8"])
def test_invalid_cidr_text_is_rejected(text: str) -> None:
    with pytest.raises(CidrError):
        parse_cidr(text)


def test_boundary_addresses_parse() -> None:
    assert parse_cidr("0.0.0.0/0").prefix == 0
    assert str(parse_cidr("255.255.255.255/32")) == "255.255.255.255/32"


def test_containment_and_overlap() -> None:
    vpc = parse_cidr("10.10.0.0/16")
    assert contains(vpc, parse_cidr("10.10.3.0/24"))
    assert not contains(vpc, parse_cidr("10.11.0.0/24"))
    assert not overlaps(parse_cidr("10.10.2.0/24"), parse_cidr("10.10.3.0/24"))
    assert overlaps(parse_cidr("10.10.2.0/24"), parse_cidr("10.10.2.128/25"))
