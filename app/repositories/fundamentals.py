"""Persistence for financial reports, dividends, and index valuation history."""

from __future__ import annotations

from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..domain.models import DividendRecord, FinancialReport, QuotePoint
from .models import (
    DividendRow,
    FinancialReportRow,
    IndexValuationRow,
    utcnow,
)


class FundamentalsRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def reports(self, symbol: str) -> list[FinancialReport]:
        rows = self.session.scalars(
            select(FinancialReportRow)
            .where(FinancialReportRow.symbol == symbol)
            .order_by(FinancialReportRow.report_date)
        )
        return [
            FinancialReport(
                symbol=row.symbol,
                report_date=row.report_date,
                period_type=row.period_type,  # type: ignore[arg-type]
                notice_date=row.notice_date,
                currency=row.currency,
                parent_net_profit_cum=row.parent_net_profit_cum,
                parent_equity=row.parent_equity,
                total_shares=row.total_shares,
                bps=row.bps,
                roe_reported=row.roe_reported,
                source=row.source,
            )
            for row in rows
        ]

    def replace_reports(self, symbol: str, reports: list[FinancialReport]) -> int:
        self.session.execute(
            delete(FinancialReportRow).where(FinancialReportRow.symbol == symbol)
        )
        now = utcnow()
        if reports:
            self.session.bulk_insert_mappings(
                FinancialReportRow,
                [
                    {
                        "symbol": report.symbol,
                        "report_date": report.report_date,
                        "period_type": report.period_type,
                        "notice_date": report.notice_date,
                        "currency": report.currency,
                        "parent_net_profit_cum": report.parent_net_profit_cum,
                        "parent_equity": report.parent_equity,
                        "total_shares": report.total_shares,
                        "bps": report.bps,
                        "roe_reported": report.roe_reported,
                        "source": report.source,
                        "fetched_at": now,
                    }
                    for report in reports
                ],
            )
        self.session.commit()
        return len(reports)

    def dividends(self, symbol: str) -> list[DividendRecord]:
        rows = self.session.scalars(
            select(DividendRow)
            .where(DividendRow.symbol == symbol)
            .order_by(DividendRow.ex_dividend_date, DividendRow.report_date)
        )
        return [
            DividendRecord(
                symbol=row.symbol,
                report_date=row.report_date,
                ex_dividend_date=row.ex_dividend_date,
                cash_per_share_pretax=row.cash_per_share_pretax,
                progress=row.progress,
                source=row.source,
            )
            for row in rows
        ]

    def replace_dividends(self, symbol: str, records: list[DividendRecord]) -> int:
        self.session.execute(delete(DividendRow).where(DividendRow.symbol == symbol))
        now = utcnow()
        if records:
            self.session.bulk_insert_mappings(
                DividendRow,
                [
                    {
                        "symbol": record.symbol,
                        "report_date": record.report_date,
                        "ex_dividend_date": record.ex_dividend_date,
                        "cash_per_share_pretax": record.cash_per_share_pretax,
                        "progress": record.progress,
                        "source": record.source,
                        "fetched_at": now,
                    }
                    for record in records
                ],
            )
        self.session.commit()
        return len(records)

    def benchmark(
        self, index_symbol: str, metric: str
    ) -> list[QuotePoint]:
        rows = self.session.scalars(
            select(IndexValuationRow)
            .where(
                IndexValuationRow.index_symbol == index_symbol,
                IndexValuationRow.metric == metric,
            )
            .order_by(IndexValuationRow.date)
        )
        return [QuotePoint(date=row.date, value=row.value) for row in rows]

    def replace_benchmark(
        self,
        index_symbol: str,
        metric: str,
        points: list[QuotePoint],
        source: str,
    ) -> int:
        self.session.execute(
            delete(IndexValuationRow).where(
                IndexValuationRow.index_symbol == index_symbol,
                IndexValuationRow.metric == metric,
            )
        )
        now = utcnow()
        if points:
            self.session.bulk_insert_mappings(
                IndexValuationRow,
                [
                    {
                        "index_symbol": index_symbol,
                        "metric": metric,
                        "date": point.date,
                        "value": point.value,
                        "source": source,
                        "fetched_at": now,
                    }
                    for point in points
                ],
            )
        self.session.commit()
        return len(points)
