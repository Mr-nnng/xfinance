from __future__ import annotations

from datetime import date

import pytest

from app.domain.fundamentals import (
    build_dividend_yield_series,
    build_pb_series,
    build_pe_series,
    build_ps_series,
    build_roe_series,
    compound_growth,
    series_stats,
    summarize,
    ttm_amount,
    ttm_net_profit,
    weekly_points,
)
from app.domain.models import Bar, DividendRecord, FinancialReport, QuotePoint


def _report(
    report_date: date,
    period: str,
    profit: float,
    equity: float,
    *,
    notice_date: date | None = None,
    shares: float = 10.0,
) -> FinancialReport:
    return FinancialReport(
        symbol="SH600519",
        report_date=report_date,
        period_type=period,  # type: ignore[arg-type]
        notice_date=notice_date,
        parent_net_profit_cum=profit,
        parent_equity=equity,
        total_shares=shares,
    )


def _bar(day: date, close: float = 22.0) -> Bar:
    return Bar(date=day, open=close, high=close, low=close, close=close)


def test_ttm_profit_rolls_quarters_and_uses_notice_date() -> None:
    reports = [
        _report(date(2024, 3, 31), "Q1", 20.0, 900.0, notice_date=date(2024, 4, 30)),
        _report(date(2024, 12, 31), "FY", 100.0, 1000.0, notice_date=date(2025, 4, 1)),
        _report(date(2025, 3, 31), "Q1", 30.0, 1020.0, notice_date=date(2025, 4, 30)),
    ]
    by_date = {report.report_date: report for report in reports}
    assert ttm_net_profit(by_date, reports[2]) == pytest.approx(110.0)

    before_notice = build_pe_series([_bar(date(2025, 4, 15))], reports)
    after_notice = build_pe_series([_bar(date(2025, 5, 1))], reports)
    assert before_notice[0].value == pytest.approx(22.0 * 10.0 / 100.0)
    assert after_notice[0].value == pytest.approx(22.0 * 10.0 / 110.0)


def test_pe_skips_loss_making_periods() -> None:
    reports = [
        _report(date(2024, 12, 31), "FY", -10.0, 100.0),
    ]
    assert build_pe_series([_bar(date(2025, 1, 2))], reports) == []


def test_dividend_yield_rolls_trailing_twelve_months() -> None:
    dividends = [
        DividendRecord(
            symbol="SH600519",
            report_date=date(2024, 3, 31),
            ex_dividend_date=date(2024, 6, 20),
            cash_per_share_pretax=1.0,
        ),
        DividendRecord(
            symbol="SH600519",
            report_date=date(2024, 12, 31),
            ex_dividend_date=date(2025, 6, 20),
            cash_per_share_pretax=0.5,
        ),
    ]
    points = build_dividend_yield_series(
        [_bar(date(2025, 6, 19), 10.0), _bar(date(2025, 6, 21), 10.0)],
        dividends,
    )
    assert [point.value for point in points] == pytest.approx([10.0, 5.0])


def test_roe_uses_ttm_profit_and_average_parent_equity() -> None:
    reports = [
        _report(date(2024, 3, 31), "Q1", 20.0, 900.0, notice_date=date(2024, 4, 30)),
        _report(date(2024, 12, 31), "FY", 100.0, 1000.0, notice_date=date(2025, 4, 1)),
        _report(date(2025, 3, 31), "Q1", 30.0, 1020.0, notice_date=date(2025, 4, 30)),
    ]
    bars = [_bar(date(2025, 4, 15)), _bar(date(2025, 5, 1))]
    points = build_roe_series(bars, reports)
    assert [point.date for point in points] == [date(2025, 5, 1)]
    assert points[-1].value == pytest.approx(110.0 / 960.0 * 100.0)


def test_summarize_computes_mean_and_one_std_band() -> None:
    from app.domain.models import QuotePoint

    stats = summarize(
        [
            QuotePoint(date(2026, 1, 1), 1.0),
            QuotePoint(date(2026, 1, 2), 2.0),
            QuotePoint(date(2026, 1, 3), 3.0),
        ]
    )
    assert stats is not None
    assert stats["mean"] == pytest.approx(2.0)
    assert stats["low"] == pytest.approx(2.0 - (2.0 / 3.0) ** 0.5)
    assert stats["high"] == pytest.approx(2.0 + (2.0 / 3.0) ** 0.5)


def test_ttm_amount_rolls_revenue() -> None:
    reports = [
        FinancialReport(
            symbol="SH600519",
            report_date=date(2023, 3, 31),
            period_type="Q1",
            total_revenue_cum=10.0,
        ),
        FinancialReport(
            symbol="SH600519",
            report_date=date(2023, 12, 31),
            period_type="FY",
            total_revenue_cum=80.0,
        ),
        FinancialReport(
            symbol="SH600519",
            report_date=date(2024, 3, 31),
            period_type="Q1",
            total_revenue_cum=20.0,
        ),
        FinancialReport(
            symbol="SH600519",
            report_date=date(2024, 12, 31),
            period_type="FY",
            total_revenue_cum=100.0,
        ),
        FinancialReport(
            symbol="SH600519",
            report_date=date(2025, 3, 31),
            period_type="Q1",
            total_revenue_cum=30.0,
        ),
    ]
    by_date = {report.report_date: report for report in reports}
    assert ttm_amount(by_date, reports[1], "total_revenue_cum") == pytest.approx(80.0)
    assert ttm_amount(by_date, reports[2], "total_revenue_cum") == pytest.approx(90.0)
    assert ttm_amount(by_date, reports[-1], "total_revenue_cum") == pytest.approx(110.0)


def test_ps_and_pb_series_use_ttm_revenue_and_equity() -> None:
    reports = [
        FinancialReport(
            symbol="SH600519",
            report_date=date(2024, 12, 31),
            period_type="FY",
            total_revenue_cum=100.0,
            parent_equity=50.0,
            total_shares=10.0,
            notice_date=date(2024, 12, 31),
        )
    ]
    bars = [_bar(date(2025, 1, 2), 22.0), _bar(date(2025, 4, 1), 44.0)]
    ps = build_ps_series(bars, reports)
    assert [point.value for point in ps] == pytest.approx([2.2, 4.4])
    pb = build_pb_series(bars, reports)
    assert [point.value for point in pb] == pytest.approx([4.4, 8.8])


def test_weekly_points_keeps_last_day_per_week() -> None:
    points = [
        QuotePoint(date(2025, 1, 6), 1.0),
        QuotePoint(date(2025, 1, 10), 2.0),
        QuotePoint(date(2025, 1, 13), 3.0),
    ]
    weekly = weekly_points(points)
    assert [point.date for point in weekly] == [date(2025, 1, 10), date(2025, 1, 13)]
    assert [point.value for point in weekly] == [2.0, 3.0]


def test_series_stats_reports_percentile_and_band() -> None:
    points = [QuotePoint(date(2025, 1, day), float(day)) for day in range(1, 6)]
    stats = series_stats(points)
    assert stats["samples"] == 5
    assert stats["current"] == 5.0
    assert stats["percentile"] == pytest.approx(100.0)
    assert stats["min"] == 1.0 and stats["max"] == 5.0
    assert stats["low"] < stats["mean"] < stats["high"]


def test_compound_growth_handles_missing_and_negative_inputs() -> None:
    assert compound_growth(100.0, 161.051, 5) == pytest.approx(10.0, abs=1e-6)
    assert compound_growth(None, 100.0, 5) is None
    assert compound_growth(0.0, 100.0, 5) is None
    assert compound_growth(-10.0, 100.0, 5) is None
