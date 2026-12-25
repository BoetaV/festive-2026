"""remove records of facilities that do not render delivery services

These nine facilities were taken out of the facility list on 25 December 2026. This deletes
every delivery and NIL report captured against them (their babies go with them through the
ON DELETE CASCADE) and notes the clean-up in the audit log. User accounts are not touched.

Revision ID: d1e2f3a4b5c6
Revises: c0d9630d5923
Create Date: 2026-12-25 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd1e2f3a4b5c6'
down_revision: Union[str, Sequence[str], None] = 'c0d9630d5923'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REMOVED_FACILITIES = (
    "Rosedale CHC",
    "Central CHC (Sandford)",
    "Gqebera CHC",
    "Livingstone Hospital",
    "New Brighton CHC",
    "Port Elizabeth Provincial Hospital",
    "Westways Hosp",
    "Graaff-Reinet Day Hospital",
    "Settlers Day Hospital CHC",
)


def upgrade() -> None:
    conn = op.get_bind()
    deliveries = sa.table("deliveries", sa.column("id"), sa.column("facility"))
    babies = sa.table("babies", sa.column("delivery_id"))
    audit = sa.table("audit_logs", sa.column("created_at"), sa.column("action"),
                     sa.column("success"), sa.column("detail"))

    ids = [r[0] for r in conn.execute(sa.select(deliveries.c.id)
                                      .where(deliveries.c.facility.in_(REMOVED_FACILITIES)))]
    if ids:
        # Explicit so SQLite (tests, local) behaves like PostgreSQL's ON DELETE CASCADE.
        conn.execute(babies.delete().where(babies.c.delivery_id.in_(ids)))
        conn.execute(deliveries.delete().where(deliveries.c.id.in_(ids)))
    conn.execute(audit.insert().values(
        created_at=sa.func.now(), action="remove_facilities", success=True,
        detail=f"Deleted {len(ids)} record(s) for facilities without delivery services: "
               + ", ".join(REMOVED_FACILITIES),
    ))


def downgrade() -> None:
    # Deleted records cannot be restored.
    pass
