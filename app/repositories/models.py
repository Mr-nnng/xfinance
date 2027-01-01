"""ORM tables. Shapes mirror the domain, not the transport."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import Date, DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class BarRow(Base):
    __tablename__ = "bars"

    symbol: Mapped[str] = mapped_column(String(24), primary_key=True)
    timeframe: Mapped[str] = mapped_column(String(4), primary_key=True)
    adjust: Mapped[str] = mapped_column(String(6), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    open: Mapped[float] = mapped_column(Float, nullable=False)
    high: Mapped[float] = mapped_column(Float, nullable=False)
    low: Mapped[float] = mapped_column(Float, nullable=False)
    close: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[float] = mapped_column(Float, default=0.0)
    amount: Mapped[float] = mapped_column(Float, default=0.0)


class SecurityRow(Base):
    __tablename__ = "securities"

    symbol: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    market: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    board: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow
    )


class WatchRow(Base):
    __tablename__ = "watchlist"

    symbol: Mapped[str] = mapped_column(String(24), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class CustomIndexRow(Base):
    __tablename__ = "custom_indices"
    __table_args__ = (UniqueConstraint("name", name="uq_custom_indices_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    expression: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow
    )


class SyncStateRow(Base):
    __tablename__ = "sync_state"

    key: Mapped[str] = mapped_column(String(96), primary_key=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    note: Mapped[str] = mapped_column(String(128), nullable=False, default="")


class FinancialReportRow(Base):
    __tablename__ = "financial_reports"

    symbol: Mapped[str] = mapped_column(String(24), primary_key=True)
    report_date: Mapped[date] = mapped_column(Date, primary_key=True)
    period_type: Mapped[str] = mapped_column(String(4), nullable=False)
    notice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="CNY")
    total_revenue_cum: Mapped[float | None] = mapped_column(Float, nullable=True)
    gross_profit_cum: Mapped[float | None] = mapped_column(Float, nullable=True)
    parent_net_profit_cum: Mapped[float | None] = mapped_column(Float, nullable=True)
    deducted_net_profit_cum: Mapped[float | None] = mapped_column(Float, nullable=True)
    operating_cashflow_cum: Mapped[float | None] = mapped_column(Float, nullable=True)
    parent_equity: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_shares: Mapped[float | None] = mapped_column(Float, nullable=True)
    bps: Mapped[float | None] = mapped_column(Float, nullable=True)
    roe_reported: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="eastmoney")
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class BalanceSheetRow(Base):
    __tablename__ = "balance_sheets"

    symbol: Mapped[str] = mapped_column(String(24), primary_key=True)
    report_date: Mapped[date] = mapped_column(Date, primary_key=True)
    notice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    total_assets: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_liabilities: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    assets_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    liabilities_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    cash: Mapped[float | None] = mapped_column(Float, nullable=True)
    short_debt: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="eastmoney")
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DividendRow(Base):
    __tablename__ = "dividends"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    report_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    ex_dividend_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    cash_per_share_pretax: Mapped[float] = mapped_column(Float, nullable=False)
    progress: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="eastmoney")
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class IndexValuationRow(Base):
    __tablename__ = "index_valuations"

    index_symbol: Mapped[str] = mapped_column(String(24), primary_key=True)
    metric: Mapped[str] = mapped_column(String(16), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="csindex")
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
