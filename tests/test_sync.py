from __future__ import annotations

from contextlib import nullcontext
from datetime import date

import pytest

from app.domain.models import Bar, QuotePoint
from app.infrastructure.external.base import FetchedBars, SourceUnavailable
from app.services.errors import DataUnavailable
from app.services.sync import SyncService


class FakeApp:
    def lock_for(self, _key):
        return nullcontext()


class FakeSettings:
    adjusted_bars_ttl = 3600
    bars_ttl = 60
    series_ttl = 60
    data_mode = "live"


class FakeBars:
    def __init__(self, bars):
        self._bars = bars

    def fetch(self, _symbol, _timeframe, _adjust):
        return list(self._bars)

    def upsert(self, *_args):
        return 0


class FakeSyncState:
    def __init__(self, note):
        self._note = note

    def is_fresh(self, _key, _ttl):
        return False

    def note(self, _key):
        return self._note

    def touch(self, *_args):
        return None


class FakeSources:
    source_name = "demo"

    def fx_daily(self):
        raise RuntimeError("upstream down")

    def equity_bars(self, *_args, **_kwargs):
        raise RuntimeError("upstream down")


class FakeServices:
    def __init__(self, note):
        self.app = FakeApp()
        self.settings = FakeSettings()
        self.bars = FakeBars([Bar(date(2026, 10, 22), 1.0, 1.0, 1.0, 1.0)])
        self.sync_state = FakeSyncState(note)
        self.sources = FakeSources()


def test_series_falls_back_to_cached_bars_with_source() -> None:
    service = SyncService(FakeServices("frankfurter"))
    bars, source = service.ensure_series("USDCNY")
    assert len(bars) == 1
    assert source == "frankfurter"


def test_equity_falls_back_to_cached_bars_with_source() -> None:
    service = SyncService(FakeServices("tdx"))
    bars, source = service.ensure_equity("SH600519")
    assert len(bars) == 1
    assert source == "tdx"


class RecordingSources(FakeSources):
    def __init__(self) -> None:
        self.counts: list[int] = []

    def equity_bars(self, _symbol, _timeframe, _adjust, count=1600):
        self.counts.append(count)
        return FetchedBars([Bar(date(2026, 10, 22), 1.0, 1.0, 1.0, 1.0)], "tdx")


def test_equity_asks_for_full_daily_history() -> None:
    services = FakeServices("tdx")
    services.sources = RecordingSources()
    bars, source = SyncService(services).ensure_equity("SH600519")
    assert len(bars) == 1
    assert source == "tdx"
    assert services.sources.counts == [10000]


class BenchmarkFundamentals:
    def __init__(self, points):
        self._points = points

    def benchmark(self, _index_symbol, _metric):
        return list(self._points)


class BenchmarkSettings:
    benchmark_ttl = 86400

    def __init__(self, mode):
        self.data_mode = mode


class BenchmarkSyncState:
    def __init__(self, note, fresh=True):
        self._note = note
        self._fresh = fresh

    def note(self, _key):
        return self._note

    def is_fresh(self, _key, _ttl):
        return self._fresh

    def touch(self, _key, _note):
        self._note = _note


class BrokenBenchmarkSources:
    def index_pe_history(self, _code):
        raise SourceUnavailable("timeout")


def _benchmark_services(mode, note, points, fresh=True, sources=None):
    services = FakeServices(note)
    services.settings = BenchmarkSettings(mode)
    services.fundamentals = BenchmarkFundamentals(points)
    services.sync_state = BenchmarkSyncState(note, fresh)
    services.sources = sources or BrokenBenchmarkSources()
    return services


def test_benchmark_pe_refetches_demo_cache_in_auto_mode() -> None:
    demo_points = [QuotePoint(date(2026, 10, 20), 10.86)]
    services = _benchmark_services("auto", "demo", demo_points)
    with pytest.raises(DataUnavailable):
        SyncService(services).ensure_benchmark_pe("SH000300")


def test_benchmark_pe_reuses_real_cache_when_refresh_fails() -> None:
    real_points = [QuotePoint(date(2026, 10, 20), 13.3)]
    services = _benchmark_services("auto", "csindex", real_points, fresh=False)
    points, source = SyncService(services).ensure_benchmark_pe("SH000300")
    assert points == real_points
    assert source == "csindex"


def test_sync_rejects_demo_source_in_auto_mode() -> None:
    class DemoSources(FakeSources):
        def equity_bars(self, *_args, **_kwargs):
            return FetchedBars(
                [Bar(date(2026, 10, 22), 1.0, 1.0, 1.0, 1.0)], "demo"
            )

    class CountingBars(FakeBars):
        def __init__(self):
            super().__init__([])
            self.upserts = 0

        def upsert(self, *_args):
            self.upserts += 1

    services = FakeServices("cache")
    services.settings.data_mode = "auto"
    services.sources = DemoSources()
    services.bars = CountingBars()
    with pytest.raises(DataUnavailable):
        SyncService(services).ensure_equity("SH600519")
    assert services.bars.upserts == 0
