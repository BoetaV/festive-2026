"""file Canzibe and Isilimela hospitals under one sub-district each

Canzibe Hospital was listed under both Nyandeni LM and King Sabata Dalindyebo LM, and Isilimela
Hospital under both Port St Johns LM and Mhlontlo LM. The duplicates (KSD and Mhlontlo) were
removed on 26 December 2026; this moves any delivery or user account filed under a removed
listing to the remaining one. Nothing is deleted.

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-12-26 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e2f3a4b5c6d7'
down_revision: Union[str, Sequence[str], None] = 'd1e2f3a4b5c6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# facility: (removed sub-district, remaining sub-district)
MOVES = {
    "Canzibe Hospital": ("King Sabata Dalindyebo LM", "Nyandeni LM"),
    "Isilimela Hospital": ("Mhlontlo LM", "Port St Johns LM"),
}


def upgrade() -> None:
    conn = op.get_bind()
    moved = []
    for name in ("deliveries", "users"):
        t = sa.table(name, sa.column("facility"), sa.column("local_municipality"))
        for facility, (old, new) in MOVES.items():
            n = conn.execute(t.update()
                             .where(t.c.facility == facility, t.c.local_municipality == old)
                             .values(local_municipality=new)).rowcount
            if n:
                moved.append(f"{n} {name} at {facility}: {old} -> {new}")
    audit = sa.table("audit_logs", sa.column("created_at"), sa.column("action"),
                     sa.column("success"), sa.column("detail"))
    conn.execute(audit.insert().values(
        created_at=sa.func.now(), action="dedupe_facilities", success=True,
        detail="Removed duplicate listings of Canzibe Hospital (KSD LM) and Isilimela Hospital (Mhlontlo LM). "
               + ("Moved " + "; ".join(moved) if moved else "No records needed moving."),
    ))


def downgrade() -> None:
    pass
