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


def ttm_amount(
    reports_by_date: Mapping[date, FinancialReport],
    latest: FinancialReport,
    field: str,
) -> float | None:
    current = getattr(latest, field, None)
    if current is None:
        return None
    if latest.period_type == "FY":
        return current
    prior_year = latest.report_date.year - 1
    prior_fy = reports_by_date.get(date(prior_year, 12, 31))
    prior_same = reports_by_date.get(
        date(prior_year, latest.report_date.month, latest.report_date.day)
    )
    if prior_fy is None or prior_same is None:
        return None
    prior_fy_value = getattr(prior_fy, field, None)
    prior_same_value = getattr(prior_same, field, None)
    if prior_fy_value is None or prior_same_value is None:
        return None
    return current + prior_fy_value - prior_same_value


def ttm_net_profit(
    reports_by_date: Mapping[date, FinancialReport],
    latest: FinancialReport,
) -> float | None:
    return ttm_amount(reports_by_date, latest, "parent_net_profit_cum")


def ttm_metric(
    reports_by_date: Mapping[date, FinancialReport],
    latest: FinancialReport,
    field: str,
) -> float | None:
    return ttm_amount(reports_by_date, latest, field)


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


def build_ps_series(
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
        revenue = ttm_amount(by_date, latest, "total_revenue_cum")
        if revenue is None or revenue <= 0:
            continue
        value = bar.close * latest.total_shares / revenue
        if math.isfinite(value) and value > 0:
            points.append(QuotePoint(bar.date, value))
    return points


def build_pb_series(
    bars: Sequence[Bar],
    reports: Sequence[FinancialReport],
) -> list[QuotePoint]:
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
        equity = latest.parent_equity
        if equity is None and latest.bps is not None and latest.total_shares:
            equity = latest.bps * latest.total_shares
        if equity is None or equity <= 0:
            continue
        value = bar.close * latest.total_shares / equity
        if math.isfinite(value) and value > 0:
            points.append(QuotePoint(bar.date, value))
    return points


def build_market_cap_series(
    bars: Sequence[Bar],
    reports: Sequence[FinancialReport],
) -> list[QuotePoint]:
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
        value = bar.close * latest.total_shares
        if math.isfinite(value) and value > 0:
            points.append(QuotePoint(bar.date, value))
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


def weekly_points(points: Sequence[QuotePoint]) -> list[QuotePoint]:
    """Keep the last observation of each ISO week (Friday or last trading day)."""
    buckets: dict[tuple[int, int], QuotePoint] = {}
    for point in points:
        if not math.isfinite(point.value):
            continue
        iso = point.date.isocalendar()
        key = (iso[0], iso[1])
        current = buckets.get(key)
        if current is None or point.date >= current.date:
            buckets[key] = point
    return [buckets[key] for key in sorted(buckets)]


def series_stats(points: Sequence[QuotePoint]) -> dict[str, float | int] | None:
    values = [point.value for point in points if math.isfinite(point.value)]
    if not values:
        return None
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    std = math.sqrt(variance)
    current = values[-1]
    percentile = sum(1 for value in values if value <= current) / len(values) * 100.0
    return {
        "current": current,
        "mean": mean,
        "std": std,
        "low": mean - std,
        "high": mean + std,
        "min": min(values),
        "max": max(values),
        "percentile": percentile,
        "samples": len(values),
    }


def compound_growth(start: float | None, end: float | None, years: float) -> float | None:
    if start is None or end is None or start <= 0 or end <= 0 or years <= 0:
        return None
    value = ((end / start) ** (1.0 / years) - 1.0) * 100.0
    return value if math.isfinite(value) else None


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
