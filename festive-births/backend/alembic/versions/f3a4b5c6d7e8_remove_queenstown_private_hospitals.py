"""remove records of the two Queenstown private hospitals

Care Cure Queenstown Hospital and Life Queenstown Prv Hosp (Chris Hani DM, Enoch Mgijima LM)
were taken out of the facility list on 26 December 2026. This deletes every delivery and NIL
report captured against them (babies cascade) and notes it in the audit log. Users are not touched.

Revision ID: f3a4b5c6d7e8
Revises: e2f3a4b5c6d7
Create Date: 2026-12-26 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f3a4b5c6d7e8'
down_revision: Union[str, Sequence[str], None] = 'e2f3a4b5c6d7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REMOVED_FACILITIES = ("Care Cure Queenstown Hospital", "Life Queenstown Prv Hosp")


def upgrade() -> None:
    conn = op.get_bind()
    deliveries = sa.table("deliveries", sa.column("id"), sa.column("facility"))
    babies = sa.table("babies", sa.column("delivery_id"))
    audit = sa.table("audit_logs", sa.column("created_at"), sa.column("action"),
                     sa.column("success"), sa.column("detail"))

    ids = [r[0] for r in conn.execute(sa.select(deliveries.c.id)
                                      .where(deliveries.c.facility.in_(REMOVED_FACILITIES)))]
    if ids:
        conn.execute(babies.delete().where(babies.c.delivery_id.in_(ids)))
        conn.execute(deliveries.delete().where(deliveries.c.id.in_(ids)))
    conn.execute(audit.insert().values(
        created_at=sa.func.now(), action="remove_facilities", success=True,
        detail=f"Deleted {len(ids)} record(s) for private facilities removed from the list: "
               + ", ".join(REMOVED_FACILITIES),
    ))


def downgrade() -> None:
    # Deleted records cannot be restored.
    pass
