"""Explicit live/demo routing for every external series.

Services talk to this facade, never to a provider directly. The demo provider
is only used when `data_mode == "demo"`; live and auto modes never substitute
demo data for real results or cache it.
"""

from __future__ import annotations

from collections.abc import Callable

from loguru import logger

from ..config import Settings
from ..domain.catalog import (
    COMMODITY_SERIES,
    DIRECT_FX_SERIES,
    FX_SERIES,
    INVERSE_FX_SERIES,
    YIELD_TENORS,
)
from ..domain.models import Bar, SeriesMeta, Snapshot, Timeframe
from .external.base import (
    FetchedBars,
    FetchedSeries,
    FetchedSnapshots,
    ProviderError,
    SourceUnavailable,
)
from .external.demo import DemoProvider
from .external.csindex import CsIndexProvider
from .external.eastmoney import EastMoneyProvider
from .external.eastmoney_fundamentals import EastMoneyFundamentalsProvider
from .external.frankfurter import FrankfurterProvider
from .external.sina import SinaProvider
from .external.tdx import TdxProvider
from .external.treasury import TreasuryProvider


class ExternalSources:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.mode = settings.data_mode
        self.demo = DemoProvider(as_of=settings.demo_as_of) if self.mode == "demo" else None
        self._live: dict[str, object] = {}

    def _provider(self, name: str, factory: Callable[[], object]):
        provider = self._live.get(name)
        if provider is None:
            provider = factory()
            self._live[name] = provider
        return provider

    def _demo(self) -> DemoProvider:
        if self.demo is None:  # pragma: no cover - guarded by mode checks
            raise SourceUnavailable("演示数据仅在 data_mode=demo 时可用")
        return self.demo

    # -- equities -----------------------------------------------------

    def equity_bars(
        self, symbol: str, timeframe: Timeframe, adjust: str, count: int = 10000
    ) -> FetchedBars:
        if self.mode == "demo":
            return FetchedBars(self._demo().bars(symbol, timeframe, adjust, count), "demo")
        provider = self._provider("tdx", lambda: TdxProvider(self.settings.upstream_timeout))
        try:
            bars = provider.bars(symbol, timeframe, adjust, count)
            if not bars:
                raise ProviderError(f"{symbol} 没有 K 线")
            return FetchedBars(bars, provider.source)
        except Exception as error:
            logger.warning("TDX bars failed for {}: {}", symbol, error)
            raise SourceUnavailable(str(error)) from error

    def equity_snapshots(self, metas: list[SeriesMeta]) -> FetchedSnapshots:
        if not metas:
            return FetchedSnapshots({}, "unavailable")
        if self.mode == "demo":
            return FetchedSnapshots(
                {meta.symbol: self._demo().snapshot(meta) for meta in metas}, "demo"
            )
        provider = self._provider("tdx", lambda: TdxProvider(self.settings.upstream_timeout))
        try:
            snapshots = provider.snapshots(metas)
            if not snapshots:
                raise ProviderError("快照为空")
            return FetchedSnapshots(snapshots, provider.source)
        except Exception as error:
            logger.warning("TDX snapshots failed: {}", error)
            raise SourceUnavailable(str(error)) from error

    def securities(self) -> list[tuple[str, str, str, str, str]]:
        if self.mode == "demo":
            return self._demo().securities()
        provider = self._provider("tdx", lambda: TdxProvider(self.settings.upstream_timeout))
        try:
            return provider.securities()
        except Exception as error:
            logger.warning("TDX code table failed: {}", error)
            raise SourceUnavailable(str(error)) from error

    def financial_reports(self, symbol: str) -> tuple[list, str]:
        if self.mode == "demo":
            return self._demo().financial_reports(symbol), "demo"
        provider = self._provider(
            "eastmoney_fundamentals",
            lambda: EastMoneyFundamentalsProvider(self.settings.upstream_timeout),
        )
        try:
            return provider.financial_reports(symbol), provider.source
        except Exception as error:
            logger.warning("EastMoney fundamentals failed for {}: {}", symbol, error)
            raise SourceUnavailable(str(error)) from error

    def dividends(self, symbol: str) -> tuple[list, str]:
        if self.mode == "demo":
            return self._demo().dividends(symbol), "demo"
        provider = self._provider(
            "eastmoney_fundamentals",
            lambda: EastMoneyFundamentalsProvider(self.settings.upstream_timeout),
        )
        try:
            return provider.dividends(symbol), provider.source
        except Exception as error:
            logger.warning("EastMoney dividends failed for {}: {}", symbol, error)
            raise SourceUnavailable(str(error)) from error

    def balance_sheet(self, symbol: str):
        if self.mode == "demo":
            return self._demo().balance_sheet(symbol), "demo"
        provider = self._provider(
            "eastmoney_fundamentals",
            lambda: EastMoneyFundamentalsProvider(self.settings.upstream_timeout),
        )
        try:
            return provider.balance_sheet(symbol), provider.source
        except Exception as error:
            logger.warning("EastMoney balance sheet failed for {}: {}", symbol, error)
            raise SourceUnavailable(str(error)) from error

    def index_pe_history(self, index_code: str = "000300") -> tuple[list, str]:
        if self.mode == "demo":
            return self._demo().index_pe_history(index_code), "demo"
        provider = self._provider(
            "csindex", lambda: CsIndexProvider(self.settings.upstream_timeout)
        )
        try:
            return provider.daily_pe(index_code), provider.source
        except Exception as error:
            logger.warning("CSIndex PE history failed for {}: {}", index_code, error)
            raise SourceUnavailable(str(error)) from error

    # -- fx / commodities / yields -----------------------------------

    def fx_daily(self, *, years: int = 30) -> FetchedSeries:
        if self.mode == "demo":
            series = {symbol: self._demo().daily(symbol) for symbol in FX_SERIES}
            for symbol, (_name, base, _currency) in INVERSE_FX_SERIES.items():
                series[symbol] = _invert_bars(series[base])
            return FetchedSeries(series, "demo")
        provider = self._provider(
            "frankfurter", lambda: FrankfurterProvider(self.settings.upstream_timeout)
        )
        try:
            series = provider.daily(years=years)
            missing = [symbol for symbol in FX_SERIES if symbol not in series]
            if missing:
                raise ProviderError(f"缺少汇率: {', '.join(missing)}")
            for symbol, (_name, base, _currency) in INVERSE_FX_SERIES.items():
                series[symbol] = _invert_bars(series[base])
            return FetchedSeries(series, provider.source)
        except Exception as error:
            logger.warning("Frankfurter unavailable: {}", error)
            raise SourceUnavailable(str(error)) from error

    def direct_fx_daily(self, symbol: str) -> FetchedBars:
        if symbol not in DIRECT_FX_SERIES:
            raise SourceUnavailable(f"没有 {symbol} 的直连汇率数据源")
        if self.mode == "demo":
            return FetchedBars(self._demo().daily(symbol), "demo")
        provider = self._provider(
            "sina", lambda: SinaProvider(self.settings.upstream_timeout)
        )
        try:
            bars = provider.fx_daily(symbol)
            if not bars:
                raise ProviderError(f"{symbol} 没有汇率历史数据")
            return FetchedBars(bars, provider.source)
        except Exception as error:
            logger.warning("Sina direct FX failed for {}: {}", symbol, error)
            raise SourceUnavailable(str(error)) from error

    def global_daily(self, symbol: str) -> FetchedBars:
        if self.mode == "demo":
            return FetchedBars(self._demo().daily(symbol), "demo")
        if symbol == "IXIC":
            provider = self._provider(
                "sina", lambda: SinaProvider(self.settings.upstream_timeout)
            )
            try:
                return FetchedBars(provider.us_index_daily(symbol), provider.source)
            except Exception as error:
                logger.warning("Sina US index unavailable for {}: {}", symbol, error)
                raise SourceUnavailable(str(error)) from error
        provider = self._provider(
            "eastmoney", lambda: EastMoneyProvider(self.settings.upstream_timeout)
        )
        try:
            return FetchedBars(provider.daily(symbol), provider.source)
        except Exception as error:
            logger.warning("EastMoney unavailable for {}: {}", symbol, error)
            raise SourceUnavailable(str(error)) from error

    def commodity_daily(self, symbol: str) -> FetchedBars:
        if self.mode == "demo":
            return FetchedBars(self._demo().daily(symbol), "demo")
        if symbol not in COMMODITY_SERIES:
            raise SourceUnavailable(f"没有 {symbol} 的商品数据源")
        provider = self._provider(
            "eastmoney", lambda: EastMoneyProvider(self.settings.upstream_timeout)
        )
        try:
            bars = provider.daily(symbol)
            return FetchedBars(bars, provider.source)
        except Exception as error:
            logger.warning("EastMoney commodity source failed for {}: {}", symbol, error)
            raise SourceUnavailable(str(error)) from error

    def yields_daily(self, *, years: int = 37) -> FetchedSeries:
        if self.mode == "demo":
            series = {
                code: self._demo().daily(code)
                for _column, code, _name in YIELD_TENORS
            }
            return FetchedSeries(series, "demo")
        provider = self._provider(
            "treasury", lambda: TreasuryProvider(self.settings.upstream_timeout)
        )
        try:
            series = provider.yields(years=years)
            return FetchedSeries(series, provider.source)
        except Exception as error:
            logger.warning("Treasury unavailable: {}", error)
            raise SourceUnavailable(str(error)) from error

    def series_snapshots(self, symbols: list[str]) -> FetchedSnapshots:
        if self.mode == "demo":
            return FetchedSnapshots(
                {
                    symbol: self._demo().snapshot(_meta_for(symbol))
                    for symbol in symbols
                },
                "demo",
            )
        provider = self._provider("sina", lambda: SinaProvider(self.settings.upstream_timeout))
        try:
            snapshots = provider.snapshots(symbols)
            if not snapshots:
                raise ProviderError("快照为空")
            return FetchedSnapshots(snapshots, provider.source)
        except Exception as error:
            logger.warning("Sina snapshots failed: {}", error)
            raise SourceUnavailable(str(error)) from error

    def close(self) -> None:
        for provider in self._live.values():
            try:
                provider.close()
            except Exception:  # pragma: no cover
                pass
        self._live.clear()


def _invert_bars(bars: list[Bar]) -> list[Bar]:
    output: list[Bar] = []
    for bar in bars:
        if bar.close <= 0 or bar.open <= 0 or bar.high <= 0 or bar.low <= 0:
            continue
        output.append(
            Bar(
                date=bar.date,
                open=1.0 / bar.open,
                high=1.0 / bar.low,
                low=1.0 / bar.high,
                close=1.0 / bar.close,
                volume=bar.volume,
                amount=bar.amount,
            )
        )
    return output


def _meta_for(symbol: str) -> SeriesMeta:
    from ..domain.catalog import infer_meta, series_meta

    return series_meta(symbol) or infer_meta(symbol, symbol)
