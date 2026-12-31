"""Tables added by Laptop 2 (D-034), on the same metadata as app.db.schema.

Import `metadata` from app.db.schema and define the tables here, so schema.py keeps one writer. migrations/env.py
already loads this file. It is empty until the first table is added.
"""

from __future__ import annotations

from sqlalchemy import Column, ForeignKey, ForeignKeyConstraint, String, Table, UniqueConstraint, Uuid

from app.db.schema import _id, metadata

# K02: one optional dependency per stack. The reference is stored as text so a stack can name a folder that is
# not created yet. A cycle is refused before insert. schema.py stays with Laptop 1.
stack_dependencies = Table(
    "stack_dependencies",
    metadata,
    _id(),
    Column("project_id", Uuid, ForeignKey("projects.id", name="fk_stack_dependencies_project"), nullable=False),
    Column("stack_id", Uuid, nullable=False),
    Column("depends_on_ref", String(280), nullable=False),
    UniqueConstraint("project_id", "stack_id", name="uq_stack_dependencies_project_stack"),
    UniqueConstraint("id", "project_id", name="uq_stack_dependencies_id_project"),
    ForeignKeyConstraint(
        ["stack_id", "project_id"],
        ["stacks.id", "stacks.project_id"],
        name="fk_stack_dependencies_stack",
    ),
)
