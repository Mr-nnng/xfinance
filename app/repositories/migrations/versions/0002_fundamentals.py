"""add financial reports, dividends, and index valuations

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-16
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "financial_reports",
        sa.Column("symbol", sa.String(length=24), primary_key=True),
        sa.Column("report_date", sa.Date(), primary_key=True),
        sa.Column("period_type", sa.String(length=4), nullable=False),
        sa.Column("notice_date", sa.Date(), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("parent_net_profit_cum", sa.Float(), nullable=True),
        sa.Column("parent_equity", sa.Float(), nullable=True),
        sa.Column("total_shares", sa.Float(), nullable=True),
        sa.Column("bps", sa.Float(), nullable=True),
        sa.Column("roe_reported", sa.Float(), nullable=True),
        sa.Column("source", sa.String(length=24), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=True),
    )
    op.create_table(
        "dividends",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("symbol", sa.String(length=24), nullable=False),
        sa.Column("report_date", sa.Date(), nullable=True),
        sa.Column("ex_dividend_date", sa.Date(), nullable=True),
        sa.Column("cash_per_share_pretax", sa.Float(), nullable=False),
        sa.Column("progress", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=24), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_dividends_symbol", "dividends", ["symbol"])
    op.create_table(
        "index_valuations",
        sa.Column("index_symbol", sa.String(length=24), primary_key=True),
        sa.Column("metric", sa.String(length=16), primary_key=True),
        sa.Column("date", sa.Date(), primary_key=True),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("source", sa.String(length=24), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("index_valuations")
    op.drop_index("ix_dividends_symbol", table_name="dividends")
    op.drop_table("dividends")
    op.drop_table("financial_reports")
