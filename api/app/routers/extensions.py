"""Routers added by Laptop 2 (D-034). app/main.py mounts every router listed here, so main.py stays with Laptop 1.

Each router needs identity and project checks like any other. A route of an unfinished feature also needs
`require_feature` (app/feature_flags.py).
"""

from __future__ import annotations

from fastapi import APIRouter

ROUTERS: tuple[APIRouter, ...] = ()
