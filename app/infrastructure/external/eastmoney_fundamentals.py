"""EastMoney financial reports and cash dividend history for A-share stocks."""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx
from loguru import logger

from ...domain.fundamentals import period_type
from ...domain.models import DividendRecord, FinancialReport
from .base import LiveProvider, ProviderError

_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
_HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) xfinance/0.1"}


class EastMoneyFundamentalsProvider(LiveProvider):
    source = "eastmoney"

    def __init__(self, timeout: float = 8.0) -> None:
        self.client = httpx.Client(timeout=timeout, headers=_HEADERS)

    def financial_reports(self, symbol: str) -> list[FinancialReport]:
        code = _code6(symbol)
        rows = self._query(
            "RPT_F10_FINANCE_MAINFINADATA",
            f'(SECURITY_CODE="{code}")',
            "REPORT_DATE",
        )
        reports: dict[date, FinancialReport] = {}
        for row in rows:
            report_date = _parse_day(row.get("REPORT_DATE"))
            if report_date is None:
                continue
            notice_date = _parse_day(row.get("NOTICE_DATE"))
            currency = str(row.get("CURRENCY") or "CNY")
            shares = _float(row.get("TOTAL_SHARE"))
            bps = _float(row.get("BPS"))
            equity = bps * shares if bps is not None and shares is not None else None
            report = FinancialReport(
                symbol=symbol,
                report_date=report_date,
                period_type=period_type(report_date),
                notice_date=notice_date,
                currency=currency,
                parent_net_profit_cum=_float(row.get("PARENTNETPROFIT")),
                parent_equity=equity,
                total_shares=shares,
                bps=bps,
                roe_reported=_float(row.get("ROEJQ")),
                source=self.source,
            )
            current = reports.get(report_date)
            if current is None or report.available_date >= current.available_date:
                reports[report_date] = report
        if not reports:
            raise ProviderError(f"东方财富未返回 {symbol} 的财务数据")
        return [reports[day] for day in sorted(reports)]

    def dividends(self, symbol: str) -> list[DividendRecord]:
        code = _code6(symbol)
        rows = self._query(
            "RPT_SHAREBONUS_DET",
            f'(SECURITY_CODE="{code}")',
            "EX_DIVIDEND_DATE",
        )
        records: dict[tuple[date | None, date | None], DividendRecord] = {}
        for row in rows:
            ex_date = _parse_day(row.get("EX_DIVIDEND_DATE"))
            if ex_date is None:
                continue
            pretax_per_ten = _float(row.get("PRETAX_BONUS_RMB"))
            if pretax_per_ten is None or pretax_per_ten <= 0:
                continue
            report_date = _parse_day(row.get("REPORT_DATE"))
            record = DividendRecord(
                symbol=symbol,
                report_date=report_date,
                ex_dividend_date=ex_date,
                cash_per_share_pretax=pretax_per_ten / 10.0,
                progress=str(row.get("ASSIGN_PROGRESS") or ""),
                source=self.source,
            )
            records[(report_date, ex_date)] = record
        return sorted(
            records.values(),
            key=lambda item: (item.ex_dividend_date or date.min, item.report_date or date.min),
        )

    def _query(
        self, report_name: str, filter_expr: str, sort_column: str
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        page = 1
        while True:
            try:
                response = self.client.get(
                    _URL,
                    params={
                        "reportName": report_name,
                        "columns": "ALL",
                        "filter": filter_expr,
                        "pageNumber": page,
                        "pageSize": 50,
                        "sortColumns": sort_column,
                        "sortTypes": -1,
                    },
                )
                response.raise_for_status()
                payload = response.json()
            except Exception as error:  # pragma: no cover - network dependent
                logger.warning("EastMoney fundamentals request failed: {}", error)
                raise ProviderError(f"东方财富财务数据源不可用: {error}") from error
            if not payload.get("success"):
                raise ProviderError(
                    f"东方财富财务数据源返回错误: {payload.get('message') or '未知错误'}"
                )
            result = payload.get("result") or {}
            batch = result.get("data") or []
            rows.extend(batch)
            pages = int(result.get("pages") or 1)
            if page >= pages or not batch:
                break
            page += 1
        return rows

    def close(self) -> None:
        self.client.close()


def _code6(symbol: str) -> str:
    value = symbol.strip().upper()
    if len(value) == 8 and value[:2] in {"SH", "SZ", "BJ"} and value[2:].isdigit():
        return value[2:]
    if len(value) == 6 and value.isdigit():
        return value
    raise ProviderError(f"不是一个 A 股代码: {symbol}")


def _parse_day(value: Any) -> date | None:
    if not value:
        return None
    text = str(value).strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None
