"""Company valuation charts: PE, dividend yield, and ROE over a chart range."""

from __future__ import annotations

from datetime import date, timedelta

from loguru import logger

from ..domain.fundamentals import (
    average_parent_equity,
    build_dividend_yield_series,
    build_market_cap_series,
    build_pb_series,
    build_pe_series,
    build_ps_series,
    build_roe_series,
    compound_growth,
    latest_available_report,
    series_stats,
    summarize,
    ttm_net_profit,
    ttm_metric,
    weekly_points,
)
from ..domain.models import Bar, FinancialReport, QuotePoint
from ..domain.stats import bucket_end_indices
from .chart import RANGES, _range_start
from .errors import BadRequest, DataUnavailable

_A_SHARE_MARKETS = {"SH", "SZ", "BJ"}
_MAX_POINTS = 320

VALUATION_INDICES = (
    ("SH000300", "000300", "沪深300"),
    ("SH000016", "000016", "上证50"),
    ("SH000905", "000905", "中证500"),
    ("SH000852", "000852", "中证1000"),
    ("SH000906", "000906", "中证800"),
    ("SH000510", "000510", "中证A500"),
)
_VALUATION_WINDOW_YEARS = 8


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

    # -- market-wide index valuation ----------------------------------

    def market_valuation(self) -> dict:
        results: list[dict[str, object]] = []
        sources: set[str] = set()
        for symbol, code, name in VALUATION_INDICES:
            try:
                points, source = self.s.sync.ensure_benchmark_pe(symbol)
            except Exception as error:
                logger.warning("index valuation unavailable for {}: {}", symbol, error)
                continue
            if not points:
                continue
            last = max(point.date for point in points)
            start = last - timedelta(days=365 * _VALUATION_WINDOW_YEARS + 2)
            window = [point for point in points if start <= point.date <= last]
            weekly = weekly_points(window)
            stats = series_stats(weekly)
            if stats is None:
                continue
            sources.add(source)
            results.append(
                {
                    "symbol": symbol,
                    "code": code,
                    "name": name,
                    "as_of": last.isoformat(),
                    "source": source,
                    "stats": stats,
                    "points": _point_dicts(weekly),
                }
            )
        if not results:
            raise DataUnavailable("市场估值数据暂不可用")
        as_of = max(str(item["as_of"]) for item in results)
        return {
            "meta": {
                "window_years": _VALUATION_WINDOW_YEARS,
                "frequency": "weekly",
                "as_of": as_of,
                "source": "+".join(sorted(sources)),
            },
            "indices": results,
        }

    # -- company fundamentals dashboard -------------------------------

    def fundamentals(self, raw_symbol: str) -> dict:
        meta = self.s.market.meta(raw_symbol)
        if meta.kind != "stock" or meta.market not in _A_SHARE_MARKETS:
            raise BadRequest("公司基本面仅支持 A 股正股")
        reports, source = self.s.sync.ensure_fundamentals(meta.symbol)
        bars, bars_source = self.s.sync.ensure_equity(meta.symbol, "1d", "none")
        if not bars:
            raise DataUnavailable("没有行情数据")
        balance_sheet = None
        balance_source = None
        try:
            balance_sheet, balance_source = self.s.sync.ensure_balance_sheet(
                meta.symbol
            )
        except Exception as error:
            logger.warning("balance sheet unavailable for {}: {}", meta.symbol, error)

        last_bar = bars[-1]
        last_day = last_bar.date
        latest = latest_available_report(reports, last_day)
        if latest is None:
            raise DataUnavailable("暂无可用财务报告")
        by_date = _reports_by_date(reports)
        dividends = self.s.fundamentals.dividends(meta.symbol)

        price = last_bar.close
        shares = latest.total_shares
        market_cap = price * shares if shares else None
        equity = latest.parent_equity
        if equity is None and latest.bps is not None and shares:
            equity = latest.bps * shares

        revenue_ttm = ttm_metric(by_date, latest, "total_revenue_cum")
        gross_ttm = ttm_metric(by_date, latest, "gross_profit_cum")
        profit_ttm = ttm_metric(by_date, latest, "parent_net_profit_cum")
        deducted_ttm = ttm_metric(by_date, latest, "deducted_net_profit_cum")
        cashflow_ttm = ttm_metric(by_date, latest, "operating_cashflow_cum")

        pe_ttm = _positive_ratio(market_cap, profit_ttm)
        ps_ttm = _positive_ratio(market_cap, revenue_ttm)
        pb = _positive_ratio(market_cap, equity)
        gross_margin = _ratio_pct(gross_ttm, revenue_ttm)
        net_margin = _ratio_pct(profit_ttm, revenue_ttm)
        roe_ttm = _ratio_pct(
            profit_ttm, average_parent_equity(by_date, latest)
        )
        dividend_ttm = _trailing_dividend(dividends, last_day)
        dividend_yield = _ratio_pct(dividend_ttm * (shares or 0), market_cap)

        prior = _report_year_ago(by_date, latest)
        prior_profit = (
            ttm_metric(by_date, prior, "parent_net_profit_cum")
            if prior is not None
            else None
        )
        profit_yoy = (
            (profit_ttm / prior_profit - 1.0) * 100.0
            if profit_ttm is not None and prior_profit and prior_profit > 0
            else None
        )

        window_start = last_day - timedelta(days=365 * _VALUATION_WINDOW_YEARS + 2)
        windows = _valuation_series(bars, reports, dividends, window_start, last_day)
        pe_stats = windows["pe"].get("stats") or {}

        dividend_years = _dividend_years(dividends, reports, by_date, last_day)
        latest_payout = next(
            (
                item["payout"]
                for item in reversed(dividend_years)
                if item["payout"] is not None and item["amount"] > 0
            ),
            None,
        )
        debt_ratio = (
            _ratio_pct(balance_sheet.total_liabilities, balance_sheet.total_assets)
            if balance_sheet is not None
            else None
        )
        cash_to_debt = (
            _positive_ratio(balance_sheet.cash, balance_sheet.short_debt)
            if balance_sheet is not None
            else None
        )

        summary = {
            "price": _round(price),
            "market_cap": _round(market_cap),
            "revenue_ttm": _round(revenue_ttm),
            "gross_profit_ttm": _round(gross_ttm),
            "net_profit_ttm": _round(profit_ttm),
            "deducted_net_profit_ttm": _round(deducted_ttm),
            "operating_cashflow_ttm": _round(cashflow_ttm),
            "pe_ttm": _round(pe_ttm, 2),
            "ps_ttm": _round(ps_ttm, 2),
            "pb": _round(pb, 2),
            "dividend_yield": _round(dividend_yield, 2),
            "gross_margin": _round(gross_margin, 2),
            "net_margin": _round(net_margin, 2),
            "roe_ttm": _round(roe_ttm, 2),
            "debt_ratio": _round(debt_ratio, 2),
            "cash": _round(balance_sheet.cash) if balance_sheet else None,
            "short_debt": _round(balance_sheet.short_debt) if balance_sheet else None,
            "cash_to_short_debt": _round(cash_to_debt, 2),
            "net_profit_yoy": _round(profit_yoy, 2),
            "latest_payout": _round(latest_payout, 2),
            "pe_percentile": _round(pe_stats.get("percentile"), 1),
            "pe_stats": _round_stats(pe_stats),
        }

        cutoff = last_day - timedelta(days=365 * 8 + 2)
        revenue_bars: list[dict[str, object]] = []
        profit_bars: list[dict[str, object]] = []
        net_margins: list[dict[str, object]] = []
        gross_margins: list[dict[str, object]] = []
        for report in sorted(reports, key=lambda item: item.report_date):
            if not (cutoff <= report.report_date <= last_day):
                continue
            revenue = ttm_metric(by_date, report, "total_revenue_cum")
            gross = ttm_metric(by_date, report, "gross_profit_cum")
            profit = ttm_metric(by_date, report, "parent_net_profit_cum")
            label = _quarter_label(report.report_date)
            time_text = report.report_date.isoformat()
            if revenue is not None and revenue > 0:
                revenue_bars.append(
                    {"time": time_text, "value": _round(revenue), "label": label}
                )
            if profit is not None:
                profit_bars.append(
                    {"time": time_text, "value": _round(profit), "label": label}
                )
            if revenue and revenue > 0:
                if profit is not None:
                    net_margins.append(
                        {
                            "time": time_text,
                            "value": _round(profit / revenue * 100.0, 2),
                        }
                    )
                if gross is not None:
                    gross_margins.append(
                        {
                            "time": time_text,
                            "value": _round(gross / revenue * 100.0, 2),
                        }
                    )
        market_cap_series = build_market_cap_series(bars, reports)
        market_cap_window = weekly_points(
            [p for p in market_cap_series if window_start <= p.date <= last_day]
        )

        growth = _growth_summary(latest, by_date, reports, market_cap_series)
        dividend_payload = [
            {
                "year": item["year"],
                "amount": _round(item["amount"]),
                "payout": _round(item["payout"], 2),
                "count": item["count"],
            }
            for item in dividend_years
        ]
        balance_payload = None
        if balance_sheet is not None:
            balance_payload = {
                "report_date": balance_sheet.report_date.isoformat(),
                "notice_date": (
                    balance_sheet.notice_date.isoformat()
                    if balance_sheet.notice_date
                    else None
                ),
                "total_assets": _round(balance_sheet.total_assets),
                "total_liabilities": _round(balance_sheet.total_liabilities),
                "assets": [
                    {"label": item.label, "value": _round(item.value)}
                    for item in balance_sheet.assets
                ],
                "liabilities": [
                    {"label": item.label, "value": _round(item.value)}
                    for item in balance_sheet.liabilities
                ],
                "cash": _round(balance_sheet.cash),
                "short_debt": _round(balance_sheet.short_debt),
                "source": balance_sheet.source,
            }
        return {
            "meta": {
                "symbol": meta.symbol,
                "name": meta.name,
                "currency": meta.currency,
                "report_date": latest.report_date.isoformat(),
                "notice_date": (
                    latest.notice_date.isoformat() if latest.notice_date else None
                ),
                "period_type": latest.period_type,
                "price_date": last_day.isoformat(),
                "source": source,
                "balance_source": balance_source,
                "market_source": bars_source,
                "window_years": _VALUATION_WINDOW_YEARS,
                "trend_start": cutoff.isoformat(),
                "trend_end": last_day.isoformat(),
            },
            "summary": summary,
            "growth": growth,
            "revenue_trend": {
                "bars": revenue_bars,
                "market_cap": _point_dicts(market_cap_window),
            },
            "profit_trend": {
                "bars": profit_bars,
                "net_margin": net_margins,
                "gross_margin": gross_margins,
            },
            "dividends": dividend_payload,
            "balance": balance_payload,
            "valuation": windows,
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


def _reports_by_date(reports: list[FinancialReport]) -> dict[date, FinancialReport]:
    output: dict[date, FinancialReport] = {}
    for report in reports:
        current = output.get(report.report_date)
        if current is None or report.available_date >= current.available_date:
            output[report.report_date] = report
    return output


def _round(value: float | None, digits: int = 2) -> float | None:
    if value is None:
        return None
    if value != value:
        return None
    return round(float(value), digits)


def _round_stats(stats: dict | None) -> dict | None:
    if not stats:
        return None
    return {
        "current": _round(stats.get("current"), 4),
        "mean": _round(stats.get("mean"), 4),
        "std": _round(stats.get("std"), 4),
        "low": _round(stats.get("low"), 4),
        "high": _round(stats.get("high"), 4),
        "min": _round(stats.get("min"), 4),
        "max": _round(stats.get("max"), 4),
        "percentile": _round(stats.get("percentile"), 1),
        "samples": int(stats.get("samples") or 0),
    }


def _positive_ratio(
    numerator: float | None, denominator: float | None
) -> float | None:
    if (
        numerator is None
        or denominator is None
        or numerator <= 0
        or denominator <= 0
    ):
        return None
    return numerator / denominator


def _ratio_pct(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return numerator / denominator * 100.0


def _trailing_dividend(dividends, last_day: date) -> float:
    start = last_day - timedelta(days=365)
    return sum(
        item.cash_per_share_pretax
        for item in dividends
        if item.ex_dividend_date is not None
        and start < item.ex_dividend_date <= last_day
    )


def _report_year_ago(
    by_date: dict[date, FinancialReport], latest: FinancialReport
) -> FinancialReport | None:
    return by_date.get(
        date(
            latest.report_date.year - 1,
            latest.report_date.month,
            latest.report_date.day,
        )
    )


def _point_dicts(points: list[QuotePoint]) -> list[dict[str, object]]:
    return [
        {"time": point.date.isoformat(), "value": _round(point.value, 4)}
        for point in points
    ]


def _quarter_label(day: date) -> str:
    return f"{day.year}Q{(day.month - 1) // 3 + 1}"


def _valuation_series(
    bars: list[Bar],
    reports: list[FinancialReport],
    dividends,
    start: date,
    end: date,
) -> dict[str, dict[str, object]]:
    builders = {
        "pe": ("市盈率(TTM)", "倍", lambda: build_pe_series(bars, reports)),
        "ps": ("市销率(TTM)", "倍", lambda: build_ps_series(bars, reports)),
        "pb": ("市净率", "倍", lambda: build_pb_series(bars, reports)),
        "dividend_yield": (
            "股息率(TTM)",
            "%",
            lambda: build_dividend_yield_series(bars, dividends),
        ),
    }
    output: dict[str, dict[str, object]] = {}
    for key, (label, unit, builder) in builders.items():
        points = builder()
        window = [point for point in points if start <= point.date <= end]
        weekly = weekly_points(window)
        output[key] = {
            "label": label,
            "unit": unit,
            "status": "ok" if weekly else "no_data",
            "stats": _round_stats(series_stats(weekly)),
            "points": _point_dicts(weekly),
        }
    return output


def _shares_at(reports: list[FinancialReport], day: date) -> float | None:
    shares = None
    for report in sorted(reports, key=lambda item: item.report_date):
        if report.report_date <= day and report.total_shares:
            shares = report.total_shares
    if shares is None:
        for report in reversed(sorted(reports, key=lambda item: item.report_date)):
            if report.total_shares:
                shares = report.total_shares
                break
    return shares


def _dividend_years(
    dividends,
    reports: list[FinancialReport],
    by_date: dict[date, FinancialReport],
    last_day: date,
) -> list[dict[str, object]]:
    end_year = last_day.year
    grouped: dict[int, list] = {}
    for record in dividends:
        if record.ex_dividend_date is None or record.ex_dividend_date > last_day:
            continue
        grouped.setdefault(record.ex_dividend_date.year, []).append(record)
    output: list[dict[str, object]] = []
    for year in range(end_year - 7, end_year + 1):
        records = grouped.get(year, [])
        amount = 0.0
        for record in records:
            shares = _shares_at(reports, record.ex_dividend_date)
            if shares:
                amount += record.cash_per_share_pretax * shares
        prior_fy = by_date.get(date(year - 1, 12, 31))
        prior_profit = prior_fy.parent_net_profit_cum if prior_fy else None
        payout = (
            amount / prior_profit * 100.0
            if prior_profit and prior_profit > 0 and amount > 0
            else None
        )
        output.append(
            {
                "year": year,
                "amount": amount,
                "payout": payout,
                "count": len(records),
            }
        )
    return output


def _growth_summary(
    latest: FinancialReport,
    by_date: dict[date, FinancialReport],
    reports: list[FinancialReport],
    market_cap_series: list[QuotePoint],
) -> dict[str, object]:
    target = date(
        latest.report_date.year - 5,
        latest.report_date.month,
        latest.report_date.day,
    )
    candidates = [report for report in reports if report.report_date <= target]
    base = max(candidates, key=lambda item: item.report_date) if candidates else None
    years = (
        (latest.report_date - base.report_date).days / 365.25
        if base is not None
        else 0.0
    )
    revenue = None
    profit = None
    equity = None
    if base is not None and years > 0:
        base_by_date = _reports_by_date(reports)
        revenue = compound_growth(
            ttm_metric(base_by_date, base, "total_revenue_cum"),
            ttm_metric(by_date, latest, "total_revenue_cum"),
            years,
        )
        profit = compound_growth(
            ttm_metric(base_by_date, base, "parent_net_profit_cum"),
            ttm_metric(by_date, latest, "parent_net_profit_cum"),
            years,
        )
        equity = compound_growth(base.parent_equity, latest.parent_equity, years)

    market_cap = None
    if market_cap_series:
        last_point = market_cap_series[-1]
        target_day = last_point.date - timedelta(days=365 * 5 + 2)
        start_point = next(
            (point for point in market_cap_series if point.date >= target_day),
            market_cap_series[0],
        )
        mc_years = (last_point.date - start_point.date).days / 365.25
        if mc_years > 0:
            market_cap = compound_growth(
                start_point.value, last_point.value, mc_years
            )

    return {
        "years": 5,
        "start_date": base.report_date.isoformat() if base else None,
        "end_date": latest.report_date.isoformat(),
        "items": [
            {"key": "revenue", "label": "营收增速", "value": _round(revenue, 2)},
            {"key": "profit", "label": "利润增速", "value": _round(profit, 2)},
            {"key": "equity", "label": "净资产增速", "value": _round(equity, 2)},
            {"key": "market_cap", "label": "市值增速", "value": _round(market_cap, 2)},
        ],
    }
