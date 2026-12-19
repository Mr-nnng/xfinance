"""Pure PE, ROE, and dividend-yield calculations over stored financial inputs."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, timedelta

from .models import Bar, DividendRecord, FinancialReport, PeriodType, QuotePoint


def period_type(report_date: date) -> PeriodType:
    if report_date.month == 3:
        return "Q1"
    if report_date.month == 6:
        return "H1"
    if report_date.month == 9:
        return "Q3"
    return "FY"


def latest_available_report(
    reports: Sequence[FinancialReport], day: date
) -> FinancialReport | None:
    available = [report for report in reports if report.available_date <= day]
    if not available:
        return None
    return max(available, key=lambda report: (report.report_date, report.available_date))


def ttm_net_profit(
    reports_by_date: Mapping[date, FinancialReport],
    latest: FinancialReport,
) -> float | None:
    if latest.parent_net_profit_cum is None:
        return None
    if latest.period_type == "FY":
        return latest.parent_net_profit_cum
    prior_year = latest.report_date.year - 1
    prior_fy = reports_by_date.get(date(prior_year, 12, 31))
    prior_same = reports_by_date.get(
        date(prior_year, latest.report_date.month, latest.report_date.day)
    )
    if (
        prior_fy is None
        or prior_same is None
        or prior_fy.parent_net_profit_cum is None
        or prior_same.parent_net_profit_cum is None
    ):
        return None
    return (
        latest.parent_net_profit_cum
        + prior_fy.parent_net_profit_cum
        - prior_same.parent_net_profit_cum
    )


def average_parent_equity(
    reports_by_date: Mapping[date, FinancialReport],
    latest: FinancialReport,
) -> float | None:
    if latest.parent_equity is None:
        return None
    prior = reports_by_date.get(
        date(latest.report_date.year - 1, latest.report_date.month, latest.report_date.day)
    )
    if prior is None or prior.parent_equity is None:
        return None
    return (prior.parent_equity + latest.parent_equity) / 2.0


def build_pe_series(
    bars: Sequence[Bar],
    reports: Sequence[FinancialReport],
) -> list[QuotePoint]:
    by_date = _reports_by_date(reports)
    ordered = sorted(reports, key=lambda report: report.available_date)
    pointer = 0
    latest: FinancialReport | None = None
    points: list[QuotePoint] = []
    for bar in bars:
        while pointer < len(ordered) and ordered[pointer].available_date <= bar.date:
            candidate = ordered[pointer]
            if latest is None or candidate.report_date >= latest.report_date:
                latest = candidate
            pointer += 1
        if latest is None or latest.total_shares is None or bar.close <= 0:
            continue
        profit = ttm_net_profit(by_date, latest)
        if profit is None or profit <= 0:
            continue
        value = bar.close * latest.total_shares / profit
        if math.isfinite(value) and value > 0:
            points.append(QuotePoint(bar.date, value))
    return points


def build_dividend_yield_series(
    bars: Sequence[Bar],
    dividends: Sequence[DividendRecord],
) -> list[QuotePoint]:
    cashflows = sorted(
        (
            (item.ex_dividend_date, item.cash_per_share_pretax)
            for item in dividends
            if item.ex_dividend_date is not None
            and item.cash_per_share_pretax > 0
        ),
        key=lambda item: item[0],
    )
    points: list[QuotePoint] = []
    for bar in bars:
        if bar.close <= 0:
            continue
        window_start = bar.date - timedelta(days=365)
        total = sum(
            cash
            for ex_date, cash in cashflows
            if window_start < ex_date <= bar.date
        )
        points.append(QuotePoint(bar.date, total / bar.close * 100.0))
    return points


def build_roe_series(
    bars: Sequence[Bar],
    reports: Sequence[FinancialReport],
) -> list[QuotePoint]:
    if not bars:
        return []
    by_date = _reports_by_date(reports)
    ordered = sorted(reports, key=lambda report: report.available_date)
    pointer = 0
    latest: FinancialReport | None = None
    points: list[QuotePoint] = []
    for bar in bars:
        while pointer < len(ordered) and ordered[pointer].available_date <= bar.date:
            candidate = ordered[pointer]
            if latest is None or candidate.report_date >= latest.report_date:
                latest = candidate
            pointer += 1
        if latest is None:
            continue
        value = _roe_value(by_date, latest)
        if value is not None:
            points.append(QuotePoint(bar.date, value))
    return points


def summarize(points: Iterable[QuotePoint]) -> dict[str, float] | None:
    values = [point.value for point in points if math.isfinite(point.value)]
    if not values:
        return None
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    std = math.sqrt(variance)
    return {
        "mean": mean,
        "std": std,
        "low": mean - std,
        "high": mean + std,
    }


def _reports_by_date(
    reports: Sequence[FinancialReport],
) -> dict[date, FinancialReport]:
    output: dict[date, FinancialReport] = {}
    for report in reports:
        current = output.get(report.report_date)
        if current is None or report.available_date >= current.available_date:
            output[report.report_date] = report
    return output


def _roe_value(
    reports_by_date: Mapping[date, FinancialReport],
    report: FinancialReport,
) -> float | None:
    profit = ttm_net_profit(reports_by_date, report)
    equity = average_parent_equity(reports_by_date, report)
    if profit is None or equity is None or equity <= 0:
        return None
    return profit / equity * 100.0
