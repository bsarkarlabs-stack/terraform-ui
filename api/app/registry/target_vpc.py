"""The VPC shape that the network forms and rules read (D03, GAP-27).

It holds no fixture data. Facts come from the target's inventory through app.registry.network_facts, and only that
adapter may fall back to the fixture module (mock_data) outside production.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.subnet_validation import VpcFacts


@dataclass(frozen=True)
class TargetVpc:
    facts: VpcFacts
    target_id: str
    name: str
