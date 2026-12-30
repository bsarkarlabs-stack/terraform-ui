"""Owner decisions for the dynamic catalog (docs/design/dynamic-catalog.md, decisions.md).

Every value here is PROVISIONAL unless marked "owner" in docs/decisions.md. Changing a value is a
code change with a review, and the owner can change any of them.

- PROVIDER_VERSION (O-2): the pinned AWS provider. Must match the snapshot file name.
- ENABLED (O-1, O-3): resource types that get a form. Everything else in the snapshot is "discovered".
- BLOCKED_PREFIXES (design + O-4): never offered, even if someone adds them to ENABLED.
- FORM_FIELDS: optional arguments shown in the generic form. Required arguments are always shown.
"""

from __future__ import annotations

PROVIDER_VERSION = "5.100.0"

ENABLED: frozenset[str] = frozenset({"aws_subnet", "aws_instance", "aws_security_group", "aws_eks_cluster", "aws_vpc"})

BLOCKED_PREFIXES: tuple[str, ...] = (
    "aws_iam_",  # identity: design decision
    "aws_kms_",  # keys: design decision
    "aws_organizations_",  # provisional (O-4): account structure
    "aws_sts_",  # provisional (O-4): credentials
)

FORM_FIELDS: dict[str, tuple[str, ...]] = {
    # A subnet request needs its CIDR and zone; the provider marks them optional, so they are listed here.
    "aws_subnet": ("cidr_block", "availability_zone"),
    "aws_instance": ("ami", "instance_type", "subnet_id"),
    "aws_security_group": ("name", "description", "vpc_id"),
    "aws_eks_cluster": ("name", "role_arn", "version"),
    # aws_vpc has no required arguments; cidr_block is the address the generic form must still offer.
    "aws_vpc": ("cidr_block",),
}
