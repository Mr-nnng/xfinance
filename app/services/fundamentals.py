"""Company valuation charts: PE, dividend yield, and ROE over a chart range."""

from __future__ import annotations

from datetime import date

from loguru import logger

from ..domain.fundamentals import (
    build_dividend_yield_series,
    build_pe_series,
    build_roe_series,
    latest_available_report,
    summarize,
    ttm_net_profit,
)
from ..domain.models import QuotePoint
from ..domain.stats import bucket_end_indices
from .chart import RANGES, _range_start
from .errors import BadRequest, DataUnavailable

_A_SHARE_MARKETS = {"SH", "SZ", "BJ"}
_MAX_POINTS = 320


class FundamentalsService:
    def __init__(self, services) -> None:
        self.s = services

    def ratios(self, raw_symbol: str, *, range_key: str = "1y") -> dict:
        if range_key not in RANGES:
            raise BadRequest("range 不合法")
        meta = self.s.market.meta(raw_symbol)
        if meta.kind != "stock" or meta.market not in _A_SHARE_MARKETS:
            raise BadRequest("公司估值仅支持 A 股正股")
        reports, source = self.s.sync.ensure_fundamentals(meta.symbol)
        bars, bars_source = self.s.sync.ensure_equity(meta.symbol, "1d", "none")
        start = _range_start(bars, range_key)
        window = bars[start:]
        if not window:
            raise DataUnavailable("所选区间没有行情数据")
        dividends = self.s.fundamentals.dividends(meta.symbol)
        last_day = window[-1].date
        latest = latest_available_report(reports, last_day)
        pe_points = build_pe_series(window, reports)
        dividend_points = build_dividend_yield_series(window, dividends)
        roe_points = build_roe_series(window, reports)
        pe_status = _pe_status(reports, latest)
        sample_indices = bucket_end_indices(len(window), _MAX_POINTS)
        sampled_times = [window[index].date for index in sample_indices]
        benchmark = self._benchmark(window[0].date, last_day, sampled_times)
        return {
            "meta": {
                "symbol": meta.symbol,
                "name": meta.name,
                "currency": meta.currency,
                "range": range_key,
                "price_date": last_day.isoformat(),
                "report_date": latest.report_date.isoformat() if latest else None,
                "notice_date": (
                    latest.notice_date.isoformat()
                    if latest and latest.notice_date
                    else None
                ),
                "period_type": latest.period_type if latest else None,
                "source": source,
                "market_source": bars_source,
            },
            "times": [day.isoformat() for day in sampled_times],
            "pe": {
                "status": pe_status,
                "unit": "倍",
                "points": _sample_points(pe_points, sampled_times),
                "stats": summarize(pe_points),
                "benchmark": benchmark,
            },
            "dividend_yield": {
                "status": "ok",
                "unit": "%",
                "points": _sample_points(dividend_points, sampled_times),
                "stats": summarize(dividend_points),
            },
            "roe": {
                "status": "ok" if roe_points else "no_data",
                "unit": "%",
                "points": _sample_points(roe_points, sampled_times),
            },
        }

    def _benchmark(
        self,
        start_day: date,
        end_day: date,
        sampled_times: list[date],
    ) -> dict[str, object] | None:
        try:
            points, source = self.s.sync.ensure_benchmark_pe()
        except Exception as error:
            logger.warning("benchmark PE unavailable: {}", error)
            return None
        window = [
            point for point in points if start_day <= point.date <= end_day
        ]
        if not window:
            return None
        return {
            "symbol": "SH000300",
            "name": "沪深300",
            "source": source,
            "points": _sample_points(window, sampled_times),
        }


def _pe_status(reports, latest) -> str:
    if latest is None:
        return "no_data"
    by_date = {report.report_date: report for report in reports}
    profit = ttm_net_profit(by_date, latest)
    if profit is None:
        return "incomplete"
    if profit <= 0:
        return "loss"
    if latest.total_shares is None or latest.total_shares <= 0:
        return "no_data"
    return "ok"


def _sample_points(
    points: list[QuotePoint], sampled_times: list[date]
) -> list[dict[str, object]]:
    values = {point.date: point.value for point in points}
    return [
        {"time": day.isoformat(), "value": round(values[day], 4)}
        for day in sampled_times
        if day in values
    ]
