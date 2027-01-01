from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["status"] == "ok"
    assert body["data"]["database"] is True


def test_numeraires_cover_hard_assets(client: TestClient) -> None:
    response = client.get("/api/meta/numeraires")
    assert response.status_code == 200
    ids = {item["id"] for item in response.json()["data"]}
    assert {"CNY", "USD", "JPY", "EUR", "GBP", "HKD", "CHF", "XAU", "XAU_CNY_G", "WTI", "BRENT", "XAG"} <= ids


def test_overview_shape(client: TestClient) -> None:
    response = client.get("/api/overview")
    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["indices"]) == 8
    assert len(data["fx"]) == 8
    assert len(data["commodities"]) == 6
    assert data["fx"][-1]["meta"]["symbol"] == "USDCHF"
    assert data["commodities"][-1]["meta"]["symbol"] == "COPPER"
    assert len(data["yields"]) == 5
    assert [card["meta"]["symbol"] for card in data["yields"]] == [
        "UST1Y",
        "UST2Y",
        "UST5Y",
        "UST10Y",
        "UST30Y",
    ]
    assert len(data["watchlist"]) >= 3
    assert data["market"]["timezone"] == "Asia/Shanghai"
    assert "demo" in data["sources"]
    assert set(data["indices"][0]["meta"]) == {"symbol", "name", "unit"}
    assert set(data["indices"][0]["snapshot"]) == {"last", "change", "change_pct"}


def test_overview_fx_uses_direct_cnyhkd(client: TestClient) -> None:
    data = client.get("/api/overview").json()["data"]
    symbols = [card["meta"]["symbol"] for card in data["fx"]]
    assert "CNYHKD" in symbols
    assert "USDCNH" not in symbols
    card = next(item for item in data["fx"] if item["meta"]["symbol"] == "CNYHKD")
    assert card["meta"]["name"] == "人民币/港币"
    assert card["snapshot"]["last"] > 0
    assert card["spark"]


def test_cnyhkd_direct_instrument_chart_and_search(client: TestClient) -> None:
    meta = client.get("/api/instruments/CNYHKD").json()["data"]
    assert meta["name"] == "人民币/港币"
    assert meta["kind"] == "fx"
    assert meta["currency"] == "HKD"
    assert meta["chart"] == "line"
    chart = client.get("/api/instruments/CNYHKD/chart", params={"range": "1y"})
    assert chart.status_code == 200
    bars = chart.json()["data"]["bars"]
    assert bars
    assert bars[-1]["close"] > 0
    search = client.get("/api/search", params={"q": "人民币/港币"}).json()["data"]
    assert any(item["symbol"] == "CNYHKD" for item in search)


def test_search_by_name_and_code(client: TestClient) -> None:
    by_name = client.get("/api/search", params={"q": "茅台"}).json()["data"]
    by_code = client.get("/api/search", params={"q": "600519"}).json()["data"]
    assert by_name[0]["symbol"] == "SH600519"
    assert any(item["symbol"] == "SH600519" for item in by_code)


def test_instrument_meta_and_snapshot(client: TestClient) -> None:
    meta = client.get("/api/instruments/sh600519").json()["data"]
    assert meta["symbol"] == "SH600519" and meta["currency"] == "CNY"
    snapshot = client.get("/api/instruments/SH600519/snapshot").json()["data"]
    assert snapshot["last"] > 0
    assert len(snapshot["bids"]) == 5 and len(snapshot["asks"]) == 5


def test_chart_in_native_and_gold(client: TestClient) -> None:
    native = client.get(
        "/api/instruments/SH600519/chart", params={"range": "1y"}
    ).json()["data"]
    assert native["meta"]["quoted"] is True
    assert native["meta"]["numeraire"]["id"] == "CNY"
    assert native["bars"][-1]["close"] == native["stats"]["native_last"]
    gold = client.get(
        "/api/instruments/SH600519/chart",
        params={"range": "1y", "numeraire": "XAU"},
    ).json()["data"]
    assert gold["meta"]["numeraire"]["id"] == "XAU"
    assert gold["stats"]["last"] < native["stats"]["last"]


def test_chart_normalize_and_indicators(client: TestClient) -> None:
    payload = client.get(
        "/api/instruments/SH600519/chart",
        params={
            "range": "1y",
            "normalize": "true",
            "numeraire": "XAU_CNY_G",
            "indicators": "ma:20,ma:60,boll:20,macd,rsi:14,kdj",
        },
    ).json()["data"]
    assert payload["stats"]["first"] == 1.0
    assert payload["meta"]["normalized"] is True
    length = len(payload["bars"])
    assert len(payload["indicators"]["ma"]) == 2
    assert len(payload["indicators"]["ma"][0]["values"]) == length
    assert len(payload["indicators"]["macd"]["dif"]) == length
    assert len(payload["indicators"]["rsi"]["values"]) == length
    assert len(payload["indicators"]["kdj"]["k"]) == length
    assert payload["bars"][0]["open"] > 0


def test_chart_downsampled_about_320(client: TestClient) -> None:
    payload = client.get(
        "/api/instruments/SH600519/chart", params={"range": "max"}
    ).json()["data"]
    assert len(payload["bars"]) <= 320
    assert payload["stats"]["points"] > len(payload["bars"])


def test_company_ratios_support_long_ranges(client: TestClient) -> None:
    response = client.get(
        "/api/instruments/SH600519/ratios", params={"range": "1y"}
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["meta"]["symbol"] == "SH600519"
    assert data["meta"]["report_date"]
    assert data["pe"]["points"]
    assert data["pe"]["stats"]["low"] < data["pe"]["stats"]["mean"]
    assert data["pe"]["stats"]["mean"] < data["pe"]["stats"]["high"]
    assert data["pe"]["benchmark"]["symbol"] == "SH000300"
    assert data["pe"]["benchmark"]["points"]
    assert data["dividend_yield"]["points"]
    assert data["roe"]["points"]
    chart = client.get(
        "/api/instruments/SH600519/chart", params={"range": "5y"}
    ).json()["data"]
    ratios = client.get(
        "/api/instruments/SH600519/ratios", params={"range": "5y"}
    ).json()["data"]
    chart_times = [bar["time"] for bar in chart["bars"]]
    assert ratios["times"] == chart_times
    assert [point["time"] for point in ratios["pe"]["points"]] == chart_times
    assert [point["time"] for point in ratios["dividend_yield"]["points"]] == chart_times
    assert [point["time"] for point in ratios["roe"]["points"]] == chart_times
    assert [
        point["time"] for point in ratios["pe"]["benchmark"]["points"]
    ] == chart_times
    for range_key in ("3y", "5y", "8y", "10y", "20y", "max"):
        assert (
            client.get(
                "/api/instruments/SH600519/ratios",
                params={"range": range_key},
            ).status_code
            == 200
        )
    for old_key in ("1m", "3m", "6m"):
        assert (
            client.get(
                "/api/instruments/SH600519/ratios",
                params={"range": old_key},
            ).status_code
            == 400
        )


def test_market_valuations_shape(client: TestClient) -> None:
    response = client.get("/api/valuations")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["meta"]["window_years"] == 8
    assert data["meta"]["frequency"] == "weekly"
    names = {item["name"] for item in data["indices"]}
    assert {"沪深300", "上证50", "中证500", "中证1000"} <= names
    for item in data["indices"]:
        stats = item["stats"]
        assert stats["low"] < stats["mean"] < stats["high"]
        assert 0 <= stats["percentile"] <= 100
        assert stats["samples"] > 100
        assert len(item["points"]) == stats["samples"]


def test_company_fundamentals_shape(client: TestClient) -> None:
    response = client.get("/api/instruments/SH600519/fundamentals")
    assert response.status_code == 200
    data = response.json()["data"]
    summary = data["summary"]
    assert summary["market_cap"] > 0
    assert summary["revenue_ttm"] > 0
    assert summary["net_profit_ttm"] > 0
    assert 0 < summary["net_margin"] < 100
    assert 0 < summary["gross_margin"] < 100
    assert summary["gross_margin"] >= summary["net_margin"]
    assert summary["pe_ttm"] > 1
    assert 0 <= summary["pe_percentile"] <= 100
    growth = data["growth"]
    assert [item["key"] for item in growth["items"]] == [
        "revenue",
        "profit",
        "equity",
        "market_cap",
    ]
    revenue = data["revenue_trend"]
    assert len(revenue["bars"]) >= 20
    assert len(revenue["market_cap"]) > 100
    profit = data["profit_trend"]
    assert len(profit["bars"]) == len(revenue["bars"])
    assert len(profit["net_margin"]) == len(revenue["bars"])
    assert len(profit["gross_margin"]) == len(revenue["bars"])
    assert len(data["dividends"]) == 8
    balance = data["balance"]
    assets_total = sum(item["value"] for item in balance["assets"])
    liabilities_total = sum(item["value"] for item in balance["liabilities"])
    assert assets_total == pytest.approx(balance["total_assets"], rel=0.01)
    assert liabilities_total == pytest.approx(
        balance["total_liabilities"], rel=0.01
    )
    valuation = data["valuation"]
    assert set(valuation) == {"pe", "ps", "pb", "dividend_yield"}
    for metric in valuation.values():
        assert metric["stats"]["low"] < metric["stats"]["mean"] < metric["stats"]["high"]
        assert len(metric["points"]) > 100


def test_fundamentals_rejects_non_stock(client: TestClient) -> None:
    response = client.get("/api/instruments/SH000300/fundamentals")
    assert response.status_code == 400


def test_company_ratios_reject_non_stock(client: TestClient) -> None:
    assert (
        client.get("/api/instruments/SH510300/ratios").status_code == 400
    )


def test_yield_chart_is_not_converted(client: TestClient) -> None:
    payload = client.get(
        "/api/instruments/UST10Y/chart", params={"numeraire": "XAU"}
    ).json()["data"]
    assert payload["meta"]["quotable"] is False
    assert payload["meta"]["quoted"] is False
    assert 0 < payload["stats"]["last"] < 20


def test_watchlist_add_and_remove(client: TestClient) -> None:
    added = client.post("/api/watchlist/SH601318")
    assert added.status_code == 201
    symbols = client.get("/api/watchlist").json()["data"]["symbols"]
    assert "SH601318" in symbols
    removed = client.delete("/api/watchlist/SH601318")
    assert removed.status_code == 204
    symbols = client.get("/api/watchlist").json()["data"]["symbols"]
    assert "SH601318" not in symbols


def test_custom_index_lifecycle(client: TestClient) -> None:
    unique = f"测试金油比{uuid4().hex[:8]}"
    check = client.post(
        "/api/custom-indices/validate", json={"expression": "XAUUSD / WTIUSD"}
    )
    assert check.status_code == 200
    assert check.json()["data"]["basis"] == "native"
    created = client.post(
        "/api/custom-indices",
        json={"name": unique, "expression": "XAUUSD / WTIUSD"},
    )
    assert created.status_code == 201
    index_id = created.json()["data"]["id"]
    chart = client.get(f"/api/custom-indices/{index_id}/chart")
    assert chart.status_code == 200
    data = chart.json()["data"]
    assert data["meta"]["chart"] == "line"
    assert len(data["bars"]) == len(data["percentile"])
    assert 0 <= data["stats"]["percentile"] <= 100
    duplicate = client.post(
        "/api/custom-indices",
        json={"name": unique, "expression": "XAUUSD / WTIUSD"},
    )
    assert duplicate.status_code == 400
    deleted = client.delete(f"/api/custom-indices/{index_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/custom-indices/{index_id}").status_code == 404


def test_custom_index_rejects_bad_expressions(client: TestClient) -> None:
    for expression in ("XAUUSD /", "@不存在的指数", "XAUUSD + UST10Y", "42", "sum(XAUUSD)"):
        response = client.post(
            "/api/custom-indices/validate", json={"expression": expression}
        )
        assert response.status_code == 400, expression


def test_custom_index_rejects_bad_name(client: TestClient) -> None:
    response = client.post(
        "/api/custom-indices",
        json={"name": "有 空格", "expression": "XAUUSD / WTIUSD"},
    )
    assert response.status_code == 400


def test_dca_backtest(client: TestClient) -> None:
    response = client.get(
        "/api/tools/dca",
        params={
            "symbol": "SH600519",
            "start": "2024-01-01",
            "amount": "1000",
            "day": "5",
            "numeraire": "CNY",
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["metrics"]["invested"] > 0
    assert data["metrics"]["purchases"] > 10
    assert data["metrics"]["final_value"] > 0
    assert data["purchases"][0]["time"].startswith("2024-01")


def test_dca_rejects_yield(client: TestClient) -> None:
    response = client.get(
        "/api/tools/dca", params={"symbol": "UST10Y", "amount": "1000"}
    )
    assert response.status_code == 400


def test_correlation_matrix(client: TestClient) -> None:
    response = client.get(
        "/api/tools/correlation",
        params={"symbols": "SH600519,SZ300750,XAUUSD", "window": "120"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["symbols"]) == 3
    assert data["matrix"]["SH600519"]["SH600519"] == 1.0
    assert data["matrix"]["SH600519"]["SZ300750"] == data["matrix"]["SZ300750"]["SH600519"]
    assert data["window"] == 120


def test_correlation_needs_two_symbols(client: TestClient) -> None:
    response = client.get("/api/tools/correlation", params={"symbols": "XAUUSD"})
    assert response.status_code == 400


def test_compound(client: TestClient) -> None:
    response = client.post(
        "/api/tools/compound",
        json={
            "principal": 100000,
            "monthly": 2000,
            "annual_rate_pct": 8,
            "years": 10,
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["final_value"] > data["contributions"] > 0
    assert len(data["points"]) == 10


def test_unknown_api_route_returns_json_error(client: TestClient) -> None:
    response = client.get("/api/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_snapshot_timestamp_carries_offset(client: TestClient) -> None:
    snapshot = client.get("/api/instruments/SH600519/snapshot").json()["data"]
    assert snapshot["ts"].endswith("+08:00")


def test_unknown_symbol_is_rejected(client: TestClient) -> None:
    response = client.get("/api/instruments/BTC")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_bare_api_path_returns_json(client: TestClient) -> None:
    response = client.get("/api")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_overview_reflects_new_custom_index(client: TestClient) -> None:
    created = client.post(
        "/api/custom-indices",
        json={"name": "测试金银比", "expression": "XAUUSD / XAGUSD"},
    )
    assert created.status_code == 201
    index_id = created.json()["data"]["id"]
    overview = client.get("/api/overview").json()["data"]
    assert any(card["id"] == index_id for card in overview["custom_indices"])
    client.delete(f"/api/custom-indices/{index_id}")


def test_custom_index_uses_native_prices(client: TestClient) -> None:
    native = client.get(
        "/api/instruments/SH600519/chart", params={"range": "1y"}
    ).json()["data"]["stats"]["last"]
    created = client.post(
        "/api/custom-indices",
        json={"name": f"原币价格{uuid4().hex[:8]}", "expression": "SH600519 / 1"},
    )
    assert created.status_code == 201
    index_id = created.json()["data"]["id"]
    data = client.get(f"/api/custom-indices/{index_id}/chart").json()["data"]
    assert data["meta"]["basis"] == "native"
    assert data["stats"]["last"] == pytest.approx(native)
    client.delete(f"/api/custom-indices/{index_id}")


def test_nested_custom_index(client: TestClient) -> None:
    suffix = uuid4().hex[:8]
    base = client.post(
        "/api/custom-indices",
        json={"name": f"基础金油{suffix}", "expression": "XAUUSD / WTIUSD"},
    )
    assert base.status_code == 201
    base_id = base.json()["data"]["id"]
    nested = client.post(
        "/api/custom-indices",
        json={"name": f"嵌套金油{suffix}", "expression": f"@{'基础金油' + suffix} / XAUUSD"},
    )
    assert nested.status_code == 201
    nested_id = nested.json()["data"]["id"]
    chart = client.get(f"/api/custom-indices/{nested_id}/chart")
    assert chart.status_code == 200
    assert chart.json()["data"]["references"][0]["kind"] == "custom"
    client.delete(f"/api/custom-indices/{nested_id}")
    client.delete(f"/api/custom-indices/{base_id}")


def test_yield_spread_expression(client: TestClient) -> None:
    check = client.post(
        "/api/custom-indices/validate", json={"expression": "UST10Y - UST2Y"}
    )
    assert check.status_code == 200
    data = check.json()["data"]
    assert data["basis"] == "%"
    assert 0 < data["last"] < 10


def test_au9999_chart_in_cny_is_not_flat(client: TestClient) -> None:
    payload = client.get(
        "/api/instruments/AU9999/chart", params={"range": "1y", "numeraire": "CNY"}
    ).json()["data"]
    assert payload["stats"]["high"] > payload["stats"]["low"]


def test_same_asset_numeraire_closes_at_one(client: TestClient) -> None:
    payload = client.get(
        "/api/instruments/AU9999/chart",
        params={"range": "1y", "numeraire": "XAU_CNY_G"},
    ).json()["data"]
    assert all(bar["close"] == pytest.approx(1.0) for bar in payload["bars"])


def test_custom_index_percentile_matches_last_series_value(client: TestClient) -> None:
    created = client.post(
        "/api/custom-indices",
        json={"name": f"分位一致性{uuid4().hex[:8]}", "expression": "XAUUSD / WTIUSD"},
    )
    index_id = created.json()["data"]["id"]
    payload = client.get(
        f"/api/custom-indices/{index_id}/chart", params={"range": "1y", "window": 60}
    ).json()["data"]
    values = [value for value in payload["percentile"] if value is not None]
    assert values
    stats = payload["stats"]
    assert stats["percentile"] == pytest.approx(values[-1])
    assert stats["window_low"] in (True, False)
    assert stats["window_high"] in (True, False)
    assert 0 <= stats["history_percentile"] <= 100
    client.delete(f"/api/custom-indices/{index_id}")


def test_gbp_pair_can_be_quoted_in_gbp(client: TestClient) -> None:
    payload = client.get(
        "/api/instruments/USDGBP/chart", params={"range": "1y", "numeraire": "GBP"}
    ).json()["data"]
    assert payload["meta"]["numeraire"]["id"] == "GBP"
    assert payload["meta"]["quoted"] is True
    assert 0.5 < payload["stats"]["last"] < 1.5


def test_overview_sparklines_use_bounded_tail(client: TestClient) -> None:
    payload = client.get("/api/overview").json()["data"]
    for section in ("indices", "watchlist", "fx", "commodities", "yields"):
        for card in payload[section]:
            assert 0 <= len(card["spark"]) <= 45


def test_default_watchlist_and_new_markets(client: TestClient) -> None:
    overview = client.get("/api/overview").json()["data"]
    assert len(overview["watchlist"]) == 22
    expected = {
        "SPX": ("标普500", "index", "US", "USD"),
        "IXIC": ("纳斯达克", "index", "US", "USD"),
        "DJI": ("道琼斯", "index", "US", "USD"),
        "DXY": ("美元指数", "index", "GLOBAL", "USD"),
        "USDCNH": ("美元兑离岸人民币", "fx", "FX", "CNY"),
        "HK00883": ("中国海洋石油", "stock", "HK", "HKD"),
        "HSI": ("恒生指数", "index", "HK", "HKD"),
        "EURUSD": ("欧元/美元", "fx", "FX", "USD"),
        "GBPUSD": ("英镑/美元", "fx", "FX", "USD"),
        "SZ160723": ("嘉实原油LOF", "lof", "SZ", "CNY"),
        "SH600900": ("长江电力", "stock", "SH", "CNY"),
        "SH600938": ("中国海油", "stock", "SH", "CNY"),
        "COPPER": ("COMEX 铜", "commodity", "GLOBAL", "USD"),
        "USDCHF": ("美元/瑞郎", "fx", "FX", "CHF"),
    }
    for symbol, (name, kind, market, currency) in expected.items():
        meta = client.get(f"/api/instruments/{symbol}").json()["data"]
        assert (meta["name"], meta["kind"], meta["market"], meta["currency"]) == (
            name,
            kind,
            market,
            currency,
        )
        chart = client.get(f"/api/instruments/{symbol}/chart?range=1y")
        assert chart.status_code == 200
        assert chart.json()["data"]["bars"]

    search = client.get("/api/search", params={"q": "嘉实原油"}).json()["data"]
    assert any(item["symbol"] == "SZ160723" for item in search)


def test_chart_type_matches_available_ohlc(client: TestClient) -> None:
    candlesticks = [
        "SH000001",
        "SPX",
        "DJI",
        "HSI",
        "DXY",
        "USDCNH",
        "XAUUSD",
        "AU9999",
        "COPPER",
        "SZ160723",
    ]
    for symbol in candlesticks:
        meta = client.get(f"/api/instruments/{symbol}").json()["data"]
        assert meta["chart"] == "candlestick", symbol

    lines = ["USDCNY", "EURUSD", "USDCHF", "UST10Y"]
    for symbol in lines:
        meta = client.get(f"/api/instruments/{symbol}").json()["data"]
        assert meta["chart"] == "line", symbol


def test_usdchf_can_use_chf_as_native_numeraire(client: TestClient) -> None:
    payload = client.get(
        "/api/instruments/USDCHF/chart", params={"range": "1y", "numeraire": "CHF"}
    ).json()["data"]
    assert payload["meta"]["numeraire"]["id"] == "CHF"
    assert payload["meta"]["quoted"] is True
    assert payload["bars"][-1]["close"] < 2
