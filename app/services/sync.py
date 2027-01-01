"""On-demand synchronization from external sources into SQLite."""

from __future__ import annotations

from loguru import logger

from ..domain.catalog import (
    CNBC_SERIES,
    COMMODITY_SERIES,
    DEFAULT_WATCHLIST,
    DIRECT_FX_SERIES,
    FX_SERIES,
    INVERSE_FX_SERIES,
    YIELD_TENORS,
    series_meta,
)
from ..domain.models import Bar, SeriesMeta, Timeframe
from ..infrastructure.external.base import FetchedSeries
from .errors import DataUnavailable


class SyncService:
    def __init__(self, services) -> None:
        self.s = services

    def _demo_mode(self) -> bool:
        return self.s.settings.data_mode == "demo"

    def _usable_note(self, note: str | None) -> bool:
        return self._demo_mode() or note != "demo"

    def _guard_source(self, source: str) -> str:
        if not self._demo_mode() and source == "demo":
            raise DataUnavailable("演示数据不能写入真实模式缓存")
        return source

    def _read_bars(
        self, symbol: str, timeframe: str, adjust: str, tail: int | None
    ) -> list[Bar]:
        if tail is None:
            return self.s.bars.fetch(symbol, timeframe, adjust)
        return self.s.bars.tail(symbol, timeframe, adjust, tail)

    def ensure_equity(
        self,
        symbol: str,
        timeframe: Timeframe = "1d",
        adjust: str = "none",
        *,
        count: int = 10000,
        tail: int | None = None,
    ) -> tuple[list[Bar], str]:
        key = f"bars:{symbol}:{timeframe}:{adjust}"
        ttl = (
            self.s.settings.adjusted_bars_ttl
            if adjust != "none"
            else self.s.settings.bars_ttl
        )
        lock = self.s.app.lock_for(key)
        with lock:
            cached = self._read_bars(symbol, timeframe, adjust, tail)
            cached_note = self.s.sync_state.note(key) or "cache"
            usable_cached = bool(cached) and self._usable_note(cached_note)
            if usable_cached and self.s.sync_state.is_fresh(key, ttl):
                return cached, cached_note
            try:
                fetched = self.s.sources.equity_bars(symbol, timeframe, adjust, count)
                self._guard_source(fetched.source)
                self.s.bars.replace(symbol, timeframe, adjust, fetched.bars)
                self.s.sync_state.touch(key, fetched.source)
                return self._read_bars(symbol, timeframe, adjust, tail), fetched.source
            except Exception as error:
                if usable_cached:
                    logger.warning(
                        "using cached bars for {} {} {}: {}",
                        symbol,
                        timeframe,
                        adjust,
                        error,
                    )
                    return cached, cached_note
                raise DataUnavailable(str(error)) from error

    def is_fresh_equity(
        self, symbol: str, timeframe: Timeframe = "1d", adjust: str = "none"
    ) -> bool:
        key = f"bars:{symbol}:{timeframe}:{adjust}"
        ttl = (
            self.s.settings.adjusted_bars_ttl
            if adjust != "none"
            else self.s.settings.bars_ttl
        )
        if not self._usable_note(self.s.sync_state.note(key)):
            return False
        return bool(self.s.bars.last_date(symbol, timeframe, adjust)) and (
            self.s.sync_state.is_fresh(key, ttl)
        )

    def ensure_series(
        self,
        symbol: str,
        *,
        timeframe: Timeframe = "1d",
        tail: int | None = None,
    ) -> tuple[list[Bar], str]:
        meta = series_meta(symbol)
        if meta is None:
            raise DataUnavailable(f"{symbol} 不是可用的行情序列")
        if timeframe == "1d":
            return self._ensure_daily_series(symbol, meta, tail=tail)
        bars, source = self._ensure_daily_series(symbol, meta)
        from ..domain.series import resample_bars

        resampled = resample_bars(bars, timeframe)
        if tail is not None:
            resampled = resampled[-tail:]
        return resampled, source

    def _ensure_daily_series(
        self, symbol: str, meta: SeriesMeta, *, tail: int | None = None
    ) -> tuple[list[Bar], str]:
        group_key, loader = self._series_plan(symbol)
        lock = self.s.app.lock_for(group_key)
        with lock:
            cached = self._read_bars(symbol, "1d", "none", tail)
            cached_note = self.s.sync_state.note(group_key) or "cache"
            usable_cached = bool(cached) and self._usable_note(cached_note)
            if usable_cached and self.s.sync_state.is_fresh(
                group_key, self.s.settings.series_ttl
            ):
                return cached, cached_note
            try:
                fetched: FetchedSeries = loader()
                self._guard_source(fetched.source)
                for item_symbol, bars in fetched.series.items():
                    self.s.bars.replace(item_symbol, "1d", "none", bars)
                self.s.sync_state.touch(group_key, fetched.source)
                loaded = self._read_bars(symbol, "1d", "none", tail)
                if not loaded:
                    raise DataUnavailable(f"数据源未返回 {symbol}")
                return loaded, fetched.source
            except Exception as error:
                if usable_cached:
                    logger.warning("using cached series for {}: {}", symbol, error)
                    return cached, cached_note
                raise DataUnavailable(str(error)) from error

    def _series_plan(self, symbol: str):
        if symbol in CNBC_SERIES:
            return (
                f"series:v2:cnbc:{symbol}",
                lambda: _single(self.s.sources.global_daily(symbol), symbol),
            )
        if symbol in FX_SERIES or symbol in INVERSE_FX_SERIES:
            return "series:v2:fx", lambda: self.s.sources.fx_daily()
        if symbol in DIRECT_FX_SERIES:
            return (
                f"series:v2:fx:{symbol}",
                lambda: _single(self.s.sources.direct_fx_daily(symbol), symbol),
            )
        if any(code == symbol for _column, code, _name in YIELD_TENORS):
            return "series:v2:yields", lambda: self.s.sources.yields_daily()
        if symbol in COMMODITY_SERIES:
            return (
                f"series:v2:commodity:{symbol}",
                lambda: _single(self.s.sources.commodity_daily(symbol), symbol),
            )
        raise DataUnavailable(f"没有 {symbol} 的历史序列")

    def sync_key(self, kind: str, symbol: str) -> str:
        if kind == "equity":
            return f"bars:{symbol}:1d:none"
        return self._series_plan(symbol)[0]

    def ensure_securities(self) -> int:
        key = "securities:v2"
        lock = self.s.app.lock_for(key)
        with lock:
            count = self.s.securities.count()
            cached_note = self.s.sync_state.note(key) or "cache"
            usable_cached = bool(count) and self._usable_note(cached_note)
            if usable_cached and self.s.sync_state.is_fresh(
                key, self.s.settings.securities_ttl
            ):
                return count
            try:
                rows = self.s.sources.securities()
                if rows:
                    source = "demo" if self._demo_mode() else "tdx"
                    self._guard_source(source)
                    count = self.s.securities.replace_all(rows)
                    self.s.sync_state.touch(key, source)
                return count if usable_cached or rows else 0
            except Exception as error:
                logger.warning("security table unavailable: {}", error)
                return count if usable_cached else 0

    def is_fresh_series(self, symbol: str) -> bool:
        meta = series_meta(symbol)
        if meta is None:
            return False
        group_key, _loader = self._series_plan(symbol)
        if not self._usable_note(self.s.sync_state.note(group_key)):
            return False
        return bool(self.s.bars.last_date(symbol, "1d", "none")) and (
            self.s.sync_state.is_fresh(group_key, self.s.settings.series_ttl)
        )

    def ensure_fundamentals(self, symbol: str) -> tuple[list, str]:
        key = f"fundamentals:v2:{symbol}"
        lock = self.s.app.lock_for(key)
        with lock:
            cached = self.s.fundamentals.reports(symbol)
            cached_note = self.s.sync_state.note(key) or "cache"
            usable_cached = bool(cached) and self._usable_note(cached_note)
            if usable_cached and self.s.sync_state.is_fresh(
                key, self.s.settings.fundamentals_ttl
            ):
                return cached, cached_note
            try:
                reports, source = self.s.sources.financial_reports(symbol)
                dividends, dividend_source = self.s.sources.dividends(symbol)
                self._guard_source(source)
                self._guard_source(dividend_source)
                self.s.fundamentals.replace_reports(symbol, reports)
                self.s.fundamentals.replace_dividends(symbol, dividends)
                note = (
                    source
                    if source == dividend_source
                    else f"{source}+{dividend_source}"
                )
                self.s.sync_state.touch(key, note)
                return self.s.fundamentals.reports(symbol), note
            except Exception as error:
                if usable_cached:
                    logger.warning(
                        "using cached fundamentals for {}: {}", symbol, error
                    )
                    return cached, cached_note
                raise DataUnavailable(str(error)) from error

    def ensure_balance_sheet(self, symbol: str):
        key = f"balance_sheet:{symbol}"
        lock = self.s.app.lock_for(key)
        with lock:
            cached = self.s.fundamentals.balance_sheet(symbol)
            cached_note = self.s.sync_state.note(key) or "cache"
            usable_cached = cached is not None and self._usable_note(cached_note)
            if usable_cached and self.s.sync_state.is_fresh(
                key, self.s.settings.fundamentals_ttl
            ):
                return cached, cached_note
            try:
                sheet, source = self.s.sources.balance_sheet(symbol)
                self._guard_source(source)
                self.s.fundamentals.replace_balance_sheet(sheet)
                self.s.sync_state.touch(key, source)
                return self.s.fundamentals.balance_sheet(symbol), source
            except Exception as error:
                if usable_cached:
                    logger.warning(
                        "using cached balance sheet for {}: {}", symbol, error
                    )
                    return cached, cached_note
                raise DataUnavailable(str(error)) from error

    def ensure_benchmark_pe(
        self, index_symbol: str = "SH000300", metric: str = "pe_ttm"
    ) -> tuple[list, str]:
        key = f"index_valuation:{index_symbol}:{metric}"
        lock = self.s.app.lock_for(key)
        with lock:
            cached = self.s.fundamentals.benchmark(index_symbol, metric)
            cached_note = self.s.sync_state.note(key) or "cache"
            usable_cached = bool(cached) and self._usable_note(cached_note)
            if usable_cached and self.s.sync_state.is_fresh(
                key, self.s.settings.benchmark_ttl
            ):
                return cached, cached_note
            try:
                code = index_symbol[-6:] if len(index_symbol) >= 6 else index_symbol
                points, source = self.s.sources.index_pe_history(code)
                self._guard_source(source)
                self.s.fundamentals.replace_benchmark(
                    index_symbol, metric, points, source
                )
                self.s.sync_state.touch(key, source)
                return self.s.fundamentals.benchmark(index_symbol, metric), source
            except Exception as error:
                if usable_cached:
                    logger.warning("using cached benchmark PE: {}", error)
                    return cached, cached_note
                raise DataUnavailable(str(error)) from error

    def seed_watchlist(self) -> None:
        key = "watchlist:seeded:v2"
        if self.s.sync_state.fetched_at(key) is not None:
            return
        for symbol in DEFAULT_WATCHLIST:
            self.s.watchlist.add(symbol)
        self.s.sync_state.touch(key, "defaults")


def _single(fetched, symbol: str) -> FetchedSeries:
    return FetchedSeries({symbol: fetched.bars}, fetched.source)
