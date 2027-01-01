"""add revenue, margins, and balance sheets

Revision ID: 0003
Revises: 0002
Create Date: 2027-01-01
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("financial_reports", sa.Column("total_revenue_cum", sa.Float(), nullable=True))
    op.add_column("financial_reports", sa.Column("gross_profit_cum", sa.Float(), nullable=True))
    op.add_column("financial_reports", sa.Column("deducted_net_profit_cum", sa.Float(), nullable=True))
    op.add_column("financial_reports", sa.Column("operating_cashflow_cum", sa.Float(), nullable=True))
    op.create_table(
        "balance_sheets",
        sa.Column("symbol", sa.String(length=24), primary_key=True),
        sa.Column("report_date", sa.Date(), primary_key=True),
        sa.Column("notice_date", sa.Date(), nullable=True),
        sa.Column("total_assets", sa.Float(), nullable=False),
        sa.Column("total_liabilities", sa.Float(), nullable=False),
        sa.Column("assets_json", sa.Text(), nullable=False),
        sa.Column("liabilities_json", sa.Text(), nullable=False),
        sa.Column("cash", sa.Float(), nullable=True),
        sa.Column("short_debt", sa.Float(), nullable=True),
        sa.Column("source", sa.String(length=24), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("balance_sheets")
    op.drop_column("financial_reports", "operating_cashflow_cum")
    op.drop_column("financial_reports", "deducted_net_profit_cum")
    op.drop_column("financial_reports", "gross_profit_cum")
    op.drop_column("financial_reports", "total_revenue_cum")
