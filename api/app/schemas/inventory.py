from __future__ import annotations

from pydantic import BaseModel


class TargetOut(BaseModel):
    id: str
    label: str
    environment: str
    region: str


class SubnetOut(BaseModel):
    name: str
    cidr: str


class VpcOut(BaseModel):
    id: str
    name: str
    cidr: str
    azs: list[str]
    route_tables: list[str]
    subnets: list[SubnetOut]
