"""EastMoney chart history for global indices, Hong Kong, offshore CNY and commodities."""

from __future__ import annotations

from datetime import date

import httpx
from loguru import logger

from ...domain.models import Bar
from .base import LiveProvider, ProviderError

_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
_HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) xfinance/0.1"}
_SYMBOLS = {
    "SPX": "100.SPX",
    "DJI": "100.DJIA",
    "HSI": "100.HSI",
    "HK00883": "116.00883",
    "DXY": "100.UDI",
    "USDCNH": "133.USDCNH",
    "XAUUSD": "101.GC00Y",
    "XAGUSD": "101.SI00Y",
    "WTIUSD": "102.CL00Y",
    "BRENTUSD": "112.B00Y",
    "AU9999": "118.AU9999",
    "COPPER": "101.HG00Y",
}


class EastMoneyProvider(LiveProvider):
    source = "eastmoney"

    def __init__(self, timeout: float = 8.0) -> None:
        self.client = httpx.Client(timeout=timeout, headers=_HEADERS)

    def daily(self, symbol: str) -> list[Bar]:
        secid = _SYMBOLS.get(symbol)
        if secid is None:
            raise ProviderError(f"东方财富不提供 {symbol} 日线")
        try:
            response = self.client.get(
                _URL,
                params={
                    "secid": secid,
                    "klt": "101",
                    "fqt": "0",
                    "beg": "0",
                    "end": "20500101",
                    "fields1": "f1,f2,f3,f4,f5,f6",
                    "fields2": "f51,f52,f53,f54,f55,f56,f57",
                    "lmt": "100000",
                },
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as error:  # pragma: no cover - network dependent
            logger.warning("EastMoney request failed for {}: {}", symbol, error)
            raise ProviderError(f"东方财富数据源不可用: {error}") from error
        rows = (payload.get("data") or {}).get("klines") or []
        bars: list[Bar] = []
        for raw in rows:
            parts = str(raw).split(",")
            if len(parts) < 6:
                continue
            try:
                day = date.fromisoformat(parts[0])
                open_ = float(parts[1])
                close = float(parts[2])
                high = float(parts[3])
                low = float(parts[4])
                volume = float(parts[5] or 0.0)
                amount = float(parts[6] or 0.0) if len(parts) > 6 else 0.0
            except (TypeError, ValueError):
                continue
            bars.append(
                Bar(
                    date=day,
                    open=open_,
                    high=high,
                    low=low,
                    close=close,
                    volume=volume,
                    amount=amount,
                )
            )
        bars.sort(key=lambda bar: bar.date)
        if not bars:
            raise ProviderError(f"东方财富未返回 {symbol} 日线")
        return bars

    def close(self) -> None:
        self.client.close()
