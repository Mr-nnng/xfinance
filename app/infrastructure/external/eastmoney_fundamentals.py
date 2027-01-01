"""EastMoney financial reports and cash dividend history for A-share stocks."""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx
from loguru import logger

from ...domain.fundamentals import period_type
from ...domain.models import (
    BalanceCategory,
    BalanceSheet,
    DividendRecord,
    FinancialReport,
)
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
            cashflow = _float(row.get("NETCASH_OPERATE_PK"))
            if cashflow is None:
                per_share_cashflow = _float(row.get("MGJYXJJE"))
                if per_share_cashflow is not None and shares is not None:
                    cashflow = per_share_cashflow * shares
            report = FinancialReport(
                symbol=symbol,
                report_date=report_date,
                period_type=period_type(report_date),
                notice_date=notice_date,
                currency=currency,
                total_revenue_cum=_float(row.get("TOTALOPERATEREVE")),
                gross_profit_cum=_float(row.get("MLR")),
                parent_net_profit_cum=_float(row.get("PARENTNETPROFIT")),
                deducted_net_profit_cum=_float(row.get("KCFJCXSYJLR")),
                operating_cashflow_cum=cashflow,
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

    def balance_sheet(self, symbol: str) -> BalanceSheet:
        code = _code6(symbol)
        rows = self._query(
            "RPT_F10_FINANCE_GBALANCE",
            f'(SECURITY_CODE="{code}")',
            "REPORT_DATE",
        )
        row = next(
            (item for item in rows if _parse_day(item.get("REPORT_DATE")) is not None),
            None,
        )
        if row is None:
            raise ProviderError(f"东方财富未返回 {symbol} 的资产负债表")
        return build_balance_sheet(symbol, row, self.source)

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


def _total(row: dict[str, Any], *keys: str) -> float:
    return sum(value for key in keys if (value := _float(row.get(key))) is not None)


def build_balance_sheet(
    symbol: str, row: dict[str, Any], source: str
) -> BalanceSheet:
    report_date = _parse_day(row.get("REPORT_DATE"))
    if report_date is None:
        raise ProviderError(f"{symbol} 的资产负债表缺少报告日期")
    total_assets = _float(row.get("TOTAL_ASSETS")) or 0.0
    total_liabilities = _float(row.get("TOTAL_LIABILITIES")) or 0.0

    receivables = (
        (_float(row.get("NOTE_ACCOUNTS_RECE")) or _float(row.get("ACCOUNTS_RECE")) or 0.0)
        + _total(row, "FINANCE_RECE", "TOTAL_OTHER_RECE")
    )
    cash = _total(
        row,
        "MONETARYFUNDS",
        "LEND_FUND",
        "BUY_RESALE_FINASSET",
        "SETTLE_EXCESS_RESERVE",
    )
    asset_items: list[tuple[str, float]] = [
        ("现金及拆放", cash),
        ("存货", _total(row, "INVENTORY")),
        ("应收款项", receivables),
        (
            "投资类",
            _total(
                row,
                "CREDITOR_INVEST",
                "OTHER_CREDITOR_INVEST",
                "OTHER_NONCURRENT_FINASSET",
                "LONG_EQUITY_INVEST",
                "INVEST_REALESTATE",
                "TRADE_FINASSET",
                "TRADE_FINASSET_NOTFVTPL",
                "OTHER_EQUITY_INVEST",
                "AVAILABLE_SALE_FINASSET",
            ),
        ),
        ("固定资产", _total(row, "FIXED_ASSET", "CIP")),
        (
            "无形资产",
            _total(row, "INTANGIBLE_ASSET", "DEVELOP_EXPENSE"),
        ),
        ("递延所得税资产", _total(row, "DEFER_TAX_ASSET")),
        ("其他流动资产", _total(row, "OTHER_CURRENT_ASSET", "PREPAYMENT")),
        (
            "其他非流动资产",
            _total(
                row,
                "OTHER_NONCURRENT_ASSET",
                "LONG_PREPAID_EXPENSE",
                "NONCURRENT_ASSET_1YEAR",
            ),
        ),
    ]
    explicit_assets = sum(value for _label, value in asset_items)
    residual_assets = total_assets - explicit_assets
    if residual_assets > max(total_assets * 0.002, 1.0):
        asset_items.append(("其他资产", residual_assets))

    deposit_liab = _total(row, "ACCEPT_DEPOSIT_INTERBANK")
    payables = _total(row, "ACCOUNTS_PAYABLE", "TOTAL_OTHER_PAYABLE")
    staff_tax = _total(row, "STAFF_SALARY_PAYABLE", "TAX_PAYABLE")
    contract_liab = _total(row, "CONTRACT_LIAB")
    borrowings = _total(row, "SHORT_LOAN", "LONG_LOAN", "BOND_PAYABLE")
    current_liab_total = _float(row.get("TOTAL_CURRENT_LIAB"))
    total_current_explicit = (
        deposit_liab
        + payables
        + staff_tax
        + contract_liab
        + _total(row, "SHORT_LOAN")
        + _total(row, "NONCURRENT_LIAB_1YEAR")
    )
    other_current_liab = 0.0
    if current_liab_total is not None:
        other_current_liab = max(current_liab_total - total_current_explicit, 0.0)
    noncurrent_explicit = _total(
        row,
        "LONG_LOAN",
        "BOND_PAYABLE",
        "LEASE_LIAB",
        "DEFER_INCOME",
        "DEFER_TAX_LIAB",
    )
    noncurrent_total = _float(row.get("TOTAL_NONCURRENT_LIAB"))
    other_noncurrent_liab = 0.0
    if noncurrent_total is not None:
        other_noncurrent_liab = max(noncurrent_total - noncurrent_explicit, 0.0)
    liability_items: list[tuple[str, float]] = [
        ("吸收存款及同业存放", deposit_liab),
        ("应付款项", payables),
        ("薪酬税费", staff_tax),
        ("合同负债", contract_liab),
        ("借款及债券", borrowings),
        ("其他流动负债", other_current_liab),
        ("其他非流动负债", other_noncurrent_liab),
    ]
    explicit_liabilities = sum(value for _label, value in liability_items)
    residual_liabilities = total_liabilities - explicit_liabilities
    if residual_liabilities > max(total_liabilities * 0.002, 1.0):
        liability_items.append(("其他负债", residual_liabilities))

    short_debt = _total(row, "SHORT_LOAN", "NONCURRENT_LIAB_1YEAR")
    return BalanceSheet(
        symbol=symbol,
        report_date=report_date,
        notice_date=_parse_day(row.get("NOTICE_DATE")),
        total_assets=total_assets,
        total_liabilities=total_liabilities,
        assets=tuple(
            BalanceCategory(label, value)
            for label, value in asset_items
            if value > 0
        ),
        liabilities=tuple(
            BalanceCategory(label, value)
            for label, value in liability_items
            if value > 0
        ),
        cash=cash,
        short_debt=short_debt,
        source=source,
    )
