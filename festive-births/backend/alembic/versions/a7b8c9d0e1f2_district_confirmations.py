"""district confirmations (sign-off of a reporting day's data)

Revision ID: a7b8c9d0e1f2
Revises: f3a4b5c6d7e8
Create Date: 2026-12-28 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a7b8c9d0e1f2'
down_revision: Union[str, Sequence[str], None] = 'f3a4b5c6d7e8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "district_confirmations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("district", sa.String(length=100), nullable=False),
        sa.Column("report_date", sa.Date(), nullable=False),
        sa.Column("confirmed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("births", sa.Integer(), nullable=False),
        sa.Column("deliveries", sa.Integer(), nullable=False),
        sa.Column("nil_reports", sa.Integer(), nullable=False),
        sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reopened_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reopen_reason", sa.Text(), nullable=True),
    )
    op.create_index("ix_district_confirmations_district", "district_confirmations", ["district"])
    op.create_index("ix_district_confirmations_report_date", "district_confirmations", ["report_date"])


def downgrade() -> None:
    op.drop_index("ix_district_confirmations_report_date", table_name="district_confirmations")
    op.drop_index("ix_district_confirmations_district", table_name="district_confirmations")
    op.drop_table("district_confirmations")
