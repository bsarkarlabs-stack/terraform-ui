"""Hands a submitted request to validation with the stack that its workspace was bound to at claim (E03, F04)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from app.services.validation import ValidationInput
from app.services.workspace import Workspaces


def bound_validation(
    pipeline: Callable[[ValidationInput], object], workspaces: Workspaces
) -> Callable[[ValidationInput], object]:
    def validate(request: ValidationInput) -> object:
        bound = workspaces.binding(request.request_id)
        if bound is not None:
            request = replace(request, stack_dir=str(bound["stack_dir"]))
        return pipeline(request)

    return validate
