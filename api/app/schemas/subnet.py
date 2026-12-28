from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class SubnetValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_key: str = Field(min_length=1, max_length=64)  # the project target's key, checked against the project
    vpc_id: str = Field(min_length=1, max_length=64)
    subnet_name: str = Field(min_length=1, max_length=63)
    cidr: str = Field(min_length=1, max_length=18)
    az: str = Field(min_length=1, max_length=64)
    route_table_id: str = Field(min_length=1, max_length=64)


class SubnetValidateResponse(BaseModel):
    valid: bool
    errors: dict[str, str]
