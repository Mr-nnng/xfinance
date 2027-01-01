"""Offline parser tests for the external market data providers."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest

from app.infrastructure.external.eastmoney import EastMoneyProvider
from app.infrastructure.external.eastmoney_fundamentals import (
    EastMoneyFundamentalsProvider,
)
from app.infrastructure.external.csindex import CsIndexProvider
from app.infrastructure.external.frankfurter import FrankfurterProvider
from app.infrastructure.external.sina import SinaProvider
from app.infrastructure.external.treasury import TreasuryProvider


class FakeResponse:
    def __init__(
        self,
        *,
        payload: Any = None,
        text: str = "",
        content: bytes = b"",
    ) -> None:
        self._payload = payload
        self.text = text
        self.content = content

    def raise_for_status(self) -> None:
        pass

    def json(self) -> Any:
        return self._payload


class FakeClient:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.calls: list[str] = []

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append(url)
        return self.response


def test_frankfurter_builds_usd_cross_bars() -> None:
    payload = {
        "rates": {
            "2024-01-02": {"CNY": 7.1, "JPY": 140.0, "EUR": 0.91, "GBP": 0.79, "HKD": 7.80, "CHF": 0.87},
            "2024-01-03": {"CNY": 7.2, "JPY": 141.0, "EUR": 0.92, "GBP": 0.80, "HKD": 7.81, "CHF": 0.88},
        }
    }
    provider = FrankfurterProvider()
    provider.client = FakeClient(FakeResponse(payload=payload))

    series = provider.daily(end=date(2024, 1, 3), years=1)

    assert set(series) == {
        "USDCNY",
        "USDJPY",
        "USDEUR",
        "USDGBP",
        "USDHKD",
        "USDCHF",
    }
    assert [bar.close for bar in series["USDCHF"]] == pytest.approx([0.87, 0.88])
    cny = series["USDCNY"]
    assert [bar.date for bar in cny] == [date(2024, 1, 2), date(2024, 1, 3)]
    assert [bar.close for bar in cny] == pytest.approx([7.1, 7.2])
    assert all(bar.open == bar.high == bar.low == bar.close for bar in cny)


def test_eastmoney_daily_parses_klines_and_skips_invalid_rows() -> None:
    payload = {
        "data": {
            "klines": [
                "2024-01-02,2030.0,2040.0,2045.0,2025.0,123,456.5",
                "2024-01-03,2040.0,2050.0,2055.0,2035.0,321",
                "bad-row",
                "2024-01-04,not-a-number,1,1,1,1,1",
            ]
        }
    }
    provider = EastMoneyProvider()
    provider.client = FakeClient(FakeResponse(payload=payload))

    bars = provider.daily("SPX")

    assert [bar.date for bar in bars] == [date(2024, 1, 2), date(2024, 1, 3)]
    assert [
        (bar.open, bar.high, bar.low, bar.close, bar.volume, bar.amount)
        for bar in bars
    ] == [
        (2030.0, 2045.0, 2025.0, 2040.0, 123.0, 456.5),
        (2040.0, 2055.0, 2035.0, 2050.0, 321.0, 0.0),
    ]


def test_eastmoney_fundamentals_parses_reports_and_dividends() -> None:
    provider = EastMoneyFundamentalsProvider()
    reports_payload = {
        "success": True,
        "result": {
            "pages": 1,
            "data": [
                {
                    "REPORT_DATE": "2025-09-30 00:00:00",
                    "NOTICE_DATE": "2025-10-31 00:00:00",
                    "CURRENCY": "CNY",
                    "PARENTNETPROFIT": 100.0,
                    "BPS": 20.0,
                    "TOTAL_SHARE": 50.0,
                    "ROEJQ": 12.5,
                },
                {
                    "REPORT_DATE": "2025-06-30 00:00:00",
                    "NOTICE_DATE": "2025-08-30 00:00:00",
                    "CURRENCY": "CNY",
                    "PARENTNETPROFIT": 60.0,
                    "BPS": 19.0,
                    "TOTAL_SHARE": 50.0,
                    "ROEJQ": 8.0,
                },
            ],
        },
    }
    provider.client = FakeClient(FakeResponse(payload=reports_payload))
    reports = provider.financial_reports("SH600519")
    assert [item.report_date for item in reports] == [
        date(2025, 6, 30),
        date(2025, 9, 30),
    ]
    september = reports[-1]
    assert september.period_type == "Q3"
    assert september.notice_date == date(2025, 10, 31)
    assert september.parent_net_profit_cum == pytest.approx(100.0)
    assert september.parent_equity == pytest.approx(1000.0)
    assert september.total_shares == pytest.approx(50.0)

    dividends_payload = {
        "success": True,
        "result": {
            "pages": 1,
            "data": [
                {
                    "REPORT_DATE": "2024-12-31 00:00:00",
                    "EX_DIVIDEND_DATE": "2025-06-20 00:00:00",
                    "PRETAX_BONUS_RMB": 25.6,
                    "ASSIGN_PROGRESS": "实施分配",
                },
                {
                    "REPORT_DATE": "2025-06-30 00:00:00",
                    "EX_DIVIDEND_DATE": None,
                    "PRETAX_BONUS_RMB": 10.0,
                },
            ],
        },
    }
    provider.client = FakeClient(FakeResponse(payload=dividends_payload))
    dividends = provider.dividends("SH600519")
    assert len(dividends) == 1
    assert dividends[0].ex_dividend_date == date(2025, 6, 20)
    assert dividends[0].cash_per_share_pretax == pytest.approx(2.56)


def test_csindex_parses_daily_pe_history() -> None:
    payload = {
        "data": [
            {"tradeDate": "20050104", "peg": 14.2},
            {"tradeDate": "20050105", "peg": "bad"},
            {"tradeDate": "20050106", "peg": 13.8},
        ]
    }
    provider = CsIndexProvider()
    provider.client = FakeClient(FakeResponse(payload=payload))
    points = provider.daily_pe("000300", end=date(2005, 12, 31))
    assert [point.date for point in points] == [date(2005, 1, 4), date(2005, 1, 6)]
    assert [point.value for point in points] == pytest.approx([14.2, 13.8])


def test_index_valuation_does_not_fall_back_to_demo_in_auto_mode() -> None:
    from app.config import Settings
    from app.infrastructure.external.base import SourceUnavailable
    from app.infrastructure.sources import ExternalSources

    class BrokenProvider:
        def daily_pe(self, _code: str):
            raise RuntimeError("timeout")

    sources = ExternalSources(Settings(data_mode="auto"))
    sources._live["csindex"] = BrokenProvider()
    with pytest.raises(SourceUnavailable):
        sources.index_pe_history("000300")


def test_auto_mode_never_falls_back_to_demo_for_any_source() -> None:
    from app.config import Settings
    from app.domain.catalog import infer_meta
    from app.infrastructure.external.base import SourceUnavailable
    from app.infrastructure.sources import ExternalSources

    class BrokenProvider:
        def __getattr__(self, _name):
            def fail(*_args, **_kwargs):
                raise RuntimeError("upstream down")

            return fail

    sources = ExternalSources(Settings(data_mode="auto"))
    for name in (
        "tdx",
        "eastmoney_fundamentals",
        "csindex",
        "frankfurter",
        "sina",
        "eastmoney",
        "treasury",
    ):
        sources._live[name] = BrokenProvider()
    assert sources.demo is None
    meta = infer_meta("SH600519", "贵州茅台")
    calls = [
        lambda: sources.equity_bars("SH600519", "1d", "none"),
        lambda: sources.equity_snapshots([meta]),
        lambda: sources.securities(),
        lambda: sources.financial_reports("SH600519"),
        lambda: sources.dividends("SH600519"),
        lambda: sources.balance_sheet("SH600519"),
        lambda: sources.index_pe_history("000300"),
        lambda: sources.fx_daily(),
        lambda: sources.direct_fx_daily("CNYHKD"),
        lambda: sources.global_daily("SPX"),
        lambda: sources.commodity_daily("XAUUSD"),
        lambda: sources.yields_daily(),
        lambda: sources.series_snapshots(["SPX"]),
    ]
    for call in calls:
        with pytest.raises(SourceUnavailable):
            call()


def test_sina_us_index_daily_parses_jsonp() -> None:
    payload = [
        {
            "d": "2024-01-02",
            "o": "15000.0",
            "h": "15100.0",
            "l": "14950.0",
            "c": "15050.0",
            "v": "123",
            "a": "456",
        },
        {
            "d": "2024-01-03",
            "o": "15050.0",
            "h": "15200.0",
            "l": "15000.0",
            "c": "15150.0",
            "v": "321",
            "a": "654",
        },
        {"d": "bad-date"},
    ]
    body = (
        "/*<script>location.href='//sina.com';</script>*/ "
        f"var _x({json.dumps(payload)});"
    )
    provider = SinaProvider()
    provider.client = FakeClient(FakeResponse(text=body))

    bars = provider.us_index_daily("IXIC")

    assert [bar.date for bar in bars] == [date(2024, 1, 2), date(2024, 1, 3)]
    assert [
        (bar.open, bar.high, bar.low, bar.close, bar.volume, bar.amount)
        for bar in bars
    ] == [
        (15000.0, 15100.0, 14950.0, 15050.0, 123.0, 456.0),
        (15050.0, 15200.0, 15000.0, 15150.0, 321.0, 654.0),
    ]


def _quote(code: str, fields: list[str]) -> str:
    return f'var hq_str_{code}="{",".join(fields)}";'


def test_sina_snapshots_maps_commodity_sge_and_fx_layouts() -> None:
    gc = [
        "2000.5",
        "0",
        "0",
        "0",
        "2010.0",
        "1990.0",
        "15:30:00",
        "1980.0",
        "1995.0",
        "12345",
        "0",
        "0",
        "2026-10-22",
        "COMEX黄金",
    ]
    au9999 = [
        "Au99.99",
        "",
        "",
        "950.5",
        "",
        "",
        "",
        "960.0",
        "940.0",
        "945.0",
        "",
        "",
        "",
        "",
        "1000",
        "2000000",
        "2026-10-22 15:30:00",
    ]
    usdcny = [
        "2026-10-22",
        "0",
        "0",
        "7.2000",
        "0",
        "7.1500",
        "7.2500",
        "7.1000",
        "7.2100",
        "美元人民币",
        "15:30:00",
    ]
    eurusd = [
        "2026-10-22",
        "0",
        "0",
        "1.2000",
        "0",
        "1.1800",
        "1.2600",
        "1.1700",
        "1.2500",
        "欧元美元",
        "15:30:00",
    ]
    text = "\n".join(
        _quote(code, fields)
        for code, fields in (
            ("hf_GC", gc),
            ("SGE_AU9999", au9999),
            ("USDCNY", usdcny),
            ("EURUSD", eurusd),
        )
    )
    provider = SinaProvider()
    provider.client = FakeClient(FakeResponse(content=text.encode("gb18030")))

    snapshots = provider.snapshots(["XAUUSD", "AU9999", "USDCNY", "USDEUR"])

    assert set(snapshots) == {"XAUUSD", "AU9999", "USDCNY", "USDEUR"}
    assert all(snapshot.source == "sina" for snapshot in snapshots.values())

    gold = snapshots["XAUUSD"]
    assert gold.last == pytest.approx(2000.5)
    assert gold.prev_close == pytest.approx(1980.0)

    sge = snapshots["AU9999"]
    assert sge.last == pytest.approx(950.5)
    assert sge.prev_close == pytest.approx(945.0)
    assert sge.change > 0

    cny = snapshots["USDCNY"]
    assert cny.last == pytest.approx(7.21)
    assert cny.prev_close == pytest.approx(7.2)

    eur = snapshots["USDEUR"]
    assert eur.last == pytest.approx(1.0 / 1.25)
    assert eur.prev_close == pytest.approx(1.0 / 1.2)
    assert eur.high == pytest.approx(1.0 / 1.17)
    assert eur.low == pytest.approx(1.0 / 1.26)
    assert eur.low <= eur.last <= eur.high


def test_sina_new_global_hk_and_cnh_snapshots() -> None:
    spx = [
        "标普500指数", "7653.9", "-0.12", "2026-10-24 00:08:37", "-9.49",
        "7637.1", "7660.1", "7612.0", "0", "0", "100", "200", "0", "0",
    ]
    dxy = [
        "00:09:03", "101.77", "101.77", "101.62", "3674", "101.62",
        "101.85", "101.48", "101.77", "美元指数", "2026-10-24",
    ]
    hk = [
        "CNOOC", "中国海洋石油", "23.500", "23.360", "23.520", "23.060",
        "23.120", "-0.240", "-1.027", "23.120", "23.140", "2158946936",
        "93120199", "0.000", "0.000", "29.210", "18.612", "2026/10/23", "16:08",
    ]
    cnh = [
        "00:08:56", "6.6699", "6.6700", "6.6726", "59", "6.6716", "6.6737",
        "6.6678", "6.6699", "离岸人民币（香港）", "2026-10-24",
    ]
    text = "\n".join(
        [
            f'var hq_str_gb_$inx="{",".join(spx)}";',
            f'var hq_str_DINIW="{",".join(dxy)}";',
            f'var hq_str_hk00883="{",".join(hk)}";',
            f'var hq_str_fx_susdcnh="{",".join(cnh)}";',
        ]
    )
    provider = SinaProvider()
    provider.client = FakeClient(FakeResponse(content=text.encode("gb18030")))

    snapshots = provider.snapshots(["SPX", "DXY", "HK00883", "USDCNH"])

    assert set(snapshots) == {"SPX", "DXY", "HK00883", "USDCNH"}
    assert snapshots["SPX"].last == pytest.approx(7653.9)
    assert snapshots["SPX"].prev_close == pytest.approx(7663.39)
    assert snapshots["DXY"].prev_close == pytest.approx(101.62)
    assert snapshots["HK00883"].last == pytest.approx(23.12)
    assert snapshots["USDCNH"].last == pytest.approx(6.6699)


def test_sina_fx_daily_parses_cnyhkd_history() -> None:
    payload = (
        "/*<script>location.href='//sina.com';</script>*/\n"
        'var _fx_scnyhkd=("2024-01-02,1.17000,1.16000,1.18000,1.17500,|'
        '2024-01-03,1.17500,1.17000,1.18500,1.18000,");'
    )
    provider = SinaProvider()
    provider.client = FakeClient(FakeResponse(text=payload))
    bars = provider.fx_daily("CNYHKD")
    assert [bar.date for bar in bars] == [date(2024, 1, 2), date(2024, 1, 3)]
    assert [bar.close for bar in bars] == pytest.approx([1.175, 1.18])
    assert bars[0].open == pytest.approx(1.17)
    assert bars[0].high == pytest.approx(1.18)
    assert bars[0].low == pytest.approx(1.16)


def test_sina_copper_and_usdchf_snapshots() -> None:
    copper = [
        "546.281", "", "546.650", "546.700", "550.850", "542.550",
        "05:59:45", "548.100", "548.300", "0", "2", "1", "2026-12-19", "美铜", "0",
    ]
    chf = [
        "06:00:00", "0.869100", "0.869400", "0.869100", "56", "0.866900",
        "0.870200", "0.864600", "0.869100", "美元兑瑞士法郎即期汇率",
    ]
    text = "\n".join(
        [
            f'var hq_str_hf_HG="{",".join(copper)}";',
            f'var hq_str_fx_susdchf="{",".join(chf)}";',
        ]
    )
    provider = SinaProvider()
    provider.client = FakeClient(FakeResponse(content=text.encode("gb18030")))
    snapshots = provider.snapshots(["COPPER", "USDCHF"])
    assert snapshots["COPPER"].last == pytest.approx(5.46281)
    assert snapshots["COPPER"].prev_close == pytest.approx(5.481)
    assert snapshots["COPPER"].high == pytest.approx(5.5085)
    assert snapshots["COPPER"].low == pytest.approx(5.4255)
    assert snapshots["USDCHF"].last == pytest.approx(0.8691)
    assert snapshots["USDCHF"].high == pytest.approx(0.8702)
    assert snapshots["USDCHF"].low == pytest.approx(0.8646)


def test_treasury_yields_merge_years_and_sort_dates() -> None:
    csv_text = (
        'Date,"1 Yr","2 Yr","3 Yr","5 Yr","7 Yr","10 Yr","20 Yr","30 Yr"\n'
        '10/22/2024,"4.10","4.20","4.25","4.30","4.35","4.40","4.50","4.55"\n'
        '10/21/2024,"4.00","4.10","4.15","4.20","4.25","4.30","4.40","4.45"\n'
    )
    provider = TreasuryProvider()
    provider.client = FakeClient(FakeResponse(text=csv_text))

    series = provider.yields(end=date(2024, 12, 31), years=2)

    assert len(provider.client.calls) == 2
    assert {"UST1Y", "UST10Y", "UST30Y"} <= set(series)
    expected_closes = {
        "UST1Y": [4.00, 4.10],
        "UST10Y": [4.30, 4.40],
        "UST30Y": [4.45, 4.55],
    }
    for code, closes in expected_closes.items():
        bars = series[code]
        assert [bar.date for bar in bars] == [date(2024, 10, 21), date(2024, 10, 22)]
        assert [bar.close for bar in bars] == pytest.approx(closes)
    assert all(
        [bar.date for bar in bars] == sorted(bar.date for bar in bars)
        for bars in series.values()
    )
