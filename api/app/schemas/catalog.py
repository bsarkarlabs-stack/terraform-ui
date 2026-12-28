from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class CatalogItemOut(BaseModel):
    resource_type: str
    state: Literal["discovered", "enabled", "blocked"]
    description: str
    required: list[str]
    argument_count: int
    nested_block_count: int


class CatalogListOut(BaseModel):
    provider_version: str
    items: list[CatalogItemOut]


class FormFieldOut(BaseModel):
    name: str
    kind: Literal["text", "number", "bool"]
    required: bool
    description: str


class ResourceFormOut(BaseModel):
    resource_type: str
    provider_version: str
    fields: list[FormFieldOut]
    unsupported_required: list[str]
