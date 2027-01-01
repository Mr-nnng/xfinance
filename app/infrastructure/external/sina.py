"""Sina Finance: US index daily bars and realtime snapshots."""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx
from loguru import logger

from ...domain.models import Bar, Level, Snapshot
from .base import LiveProvider, ProviderError

_QUOTE_URL = "https://hq.sinajs.cn/list={codes}"
_US_INDEX_URL = (
    "https://stock.finance.sina.com.cn/usstock/api/jsonp.php/"
    "var%20_x/US_MinKService.getDailyK?symbol={symbol}"
)
_FOREX_DAY_URL = (
    "https://vip.stock.finance.sina.com.cn/forex/api/jsonp.php/"
    "var%20_{code}=/NewForexService.getDayKLine"
)
_HEADERS = {
    "Referer": "https://finance.sina.com.cn/",
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) xfinance/0.1",
}
_US_INDEX_CODES = {"IXIC": ".IXIC"}
_REALTIME_CODES = {
    "XAUUSD": "hf_GC",
    "XAGUSD": "hf_SI",
    "WTIUSD": "hf_CL",
    "BRENTUSD": "hf_OIL",
    "COPPER": "hf_HG",
}
_COMMODITY_SCALE = {"COPPER": 0.01}
_FX_CODES = {
    "USDCNY": ("USDCNY", False),
    "USDJPY": ("USDJPY", False),
    "USDEUR": ("EURUSD", True),
    "USDGBP": ("GBPUSD", True),
    "USDCNH": ("fx_susdcnh", False),
    "USDHKD": ("fx_susdhkd", False),
    "USDCHF": ("fx_susdchf", False),
    "EURUSD": ("fx_seurusd", False),
    "GBPUSD": ("fx_sgbpusd", False),
    "CNYHKD": ("fx_scnyhkd", False),
}
_SINA_FX_HISTORY = {
    "CNYHKD": "fx_scnyhkd",
}
_GLOBAL_CODES = {
    "DJI": "gb_$dji",
    "SPX": "gb_$inx",
    "IXIC": "gb_$ixic",
    "DXY": "DINIW",
}
_HK_CODES = {"HK00883": "hk00883", "HSI": "hkHSI"}
_LINE_RE = re.compile(r'var hq_str_([A-Za-z0-9_$]+)="([^"]*)";')
_JSONP_RE = re.compile(r"^[^(]*\((.*)\)\s*;?\s*$", re.DOTALL)


class SinaProvider(LiveProvider):
    source = "sina"

    def __init__(self, timeout: float = 8.0) -> None:
        self.client = httpx.Client(timeout=timeout, headers=_HEADERS)

    def us_index_daily(self, symbol: str) -> list[Bar]:
        code = _US_INDEX_CODES.get(symbol)
        if code is None:
            raise ProviderError(f"新浪不提供 {symbol} 日线")
        try:
            response = self.client.get(_US_INDEX_URL.format(symbol=code))
            response.raise_for_status()
            match = _JSONP_RE.match(response.text.strip())
            payload = json.loads(match.group(1) if match else response.text)
        except Exception as error:  # pragma: no cover - network dependent
            logger.warning("Sina US index request failed for {}: {}", symbol, error)
            raise ProviderError(f"新浪美股指数源不可用: {error}") from error
        bars: list[Bar] = []
        for row in payload:
            try:
                day = date.fromisoformat(row["d"])
                open_ = float(row["o"])
                high = float(row["h"])
                low = float(row["l"])
                close = float(row["c"])
                volume = float(row.get("v") or 0.0)
                amount = float(row.get("a") or 0.0)
            except (KeyError, TypeError, ValueError):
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
        if not bars:
            raise ProviderError(f"新浪未返回 {symbol} 日线")
        return bars

    def fx_daily(self, symbol: str) -> list[Bar]:
        code = _SINA_FX_HISTORY.get(symbol)
        if code is None:
            raise ProviderError(f"新浪不提供 {symbol} 汇率历史")
        try:
            response = self.client.get(
                _FOREX_DAY_URL.format(code=code),
                params={"symbol": code},
            )
            response.raise_for_status()
            text = response.text.strip()
            match = _JSONP_RE.match(text)
            body = json.loads(match.group(1) if match else text)
        except Exception as error:  # pragma: no cover - network dependent
            logger.warning("Sina FX history request failed for {}: {}", symbol, error)
            raise ProviderError(f"新浪汇率历史源不可用: {error}") from error
        bars: list[Bar] = []
        for chunk in str(body).split("|"):
            parts = chunk.strip().split(",")
            if len(parts) < 5:
                continue
            try:
                day = date.fromisoformat(parts[0])
                open_ = float(parts[1])
                low = float(parts[2])
                high = float(parts[3])
                close = float(parts[4])
            except (TypeError, ValueError):
                continue
            if close <= 0:
                continue
            bars.append(
                Bar(
                    date=day,
                    open=open_,
                    high=max(high, open_, close),
                    low=min(low, open_, close),
                    close=close,
                )
            )
        bars.sort(key=lambda bar: bar.date)
        if not bars:
            raise ProviderError(f"新浪未返回 {symbol} 汇率历史")
        return bars

    def snapshots(self, symbols: list[str]) -> dict[str, Snapshot]:
        codes: list[str] = []
        for symbol in symbols:
            if symbol in _REALTIME_CODES:
                codes.append(_REALTIME_CODES[symbol])
            elif symbol in _FX_CODES:
                codes.append(_FX_CODES[symbol][0])
            elif symbol == "AU9999":
                codes.append("SGE_AU9999")
            elif symbol in _GLOBAL_CODES:
                codes.append(_GLOBAL_CODES[symbol])
            elif symbol in _HK_CODES:
                codes.append(_HK_CODES[symbol])
        if not codes:
            return {}
        try:
            response = self.client.get(_QUOTE_URL.format(codes=",".join(codes)))
            response.raise_for_status()
            text = response.content.decode("gb18030", errors="replace")
        except Exception as error:  # pragma: no cover - network dependent
            logger.warning("Sina quote request failed: {}", error)
            raise ProviderError(f"新浪快照源不可用: {error}") from error
        raw = {name: value for name, value in _LINE_RE.findall(text)}
        output: dict[str, Snapshot] = {}
        for symbol in symbols:
            if symbol in _REALTIME_CODES:
                snapshot = _parse_commodity(
                    symbol,
                    raw.get(_REALTIME_CODES[symbol]),
                    _COMMODITY_SCALE.get(symbol, 1.0),
                )
            elif symbol in _FX_CODES:
                code, invert = _FX_CODES[symbol]
                snapshot = _parse_fx(symbol, raw.get(code), invert)
            elif symbol == "AU9999":
                snapshot = _parse_sge(raw.get("SGE_AU9999"))
            elif symbol in _GLOBAL_CODES:
                code = _GLOBAL_CODES[symbol]
                if symbol == "DXY":
                    snapshot = _parse_dxy(raw.get(code))
                else:
                    snapshot = _parse_global_index(symbol, raw.get(code))
            elif symbol in _HK_CODES:
                snapshot = _parse_hk(symbol, raw.get(_HK_CODES[symbol]))
            else:
                snapshot = None
            if snapshot is not None:
                output[symbol] = snapshot
        return output

    def close(self) -> None:
        self.client.close()


def _parse_commodity(
    symbol: str, value: str | None, scale: float = 1.0
) -> Snapshot | None:
    if not value:
        return None
    parts = value.split(",")
    if len(parts) < 14:
        return None
    last = _float(parts, 0)
    previous = _float(parts, 7) or last
    if last is None or last <= 0:
        return None
    last *= scale
    if previous is not None:
        previous *= scale
    open_ = _float(parts, 8)
    high = _float(parts, 4)
    low = _float(parts, 5)
    step = last * 0.001
    return Snapshot(
        symbol=symbol,
        name=parts[13] or symbol,
        last=last,
        prev_close=previous,
        open=open_ * scale if open_ is not None else last,
        high=high * scale if high is not None else last,
        low=low * scale if low is not None else last,
        volume=_float(parts, 9) or 0.0,
        amount=0.0,
        ts=_timestamp(parts[12] if len(parts) > 12 else "", parts[6] if len(parts) > 6 else ""),
        bids=tuple(Level(last - step * index, 0.0) for index in range(1, 6)),
        asks=tuple(Level(last + step * index, 0.0) for index in range(1, 6)),
        source="sina",
    )


def _parse_fx(symbol: str, value: str | None, invert: bool) -> Snapshot | None:
    if not value:
        return None
    parts = value.split(",")
    if len(parts) < 9:
        return None
    last = _float(parts, 8)
    previous = _float(parts, 3)
    if last is None or last <= 0:
        return None
    source_open = _float(parts, 5)
    source_high = _float(parts, 6)
    source_low = _float(parts, 7)
    if invert:
        last = 1.0 / last
        previous = 1.0 / previous if previous else last
        open_ = _inverse(source_open, last)
        high = _inverse(source_low, last)
        low = _inverse(source_high, last)
    else:
        open_ = source_open or last
        high = source_high or last
        low = source_low or last
    high = max(high, open_, last)
    low = min(low, open_, last)
    return Snapshot(
        symbol=symbol,
        name=parts[9] if len(parts) > 9 else symbol,
        last=last,
        prev_close=previous or last,
        open=open_,
        high=high,
        low=low,
        volume=0.0,
        amount=0.0,
        ts=_timestamp(parts[10] if len(parts) > 10 else "", parts[0]),
        source="sina",
    )


def _parse_global_index(symbol: str, value: str | None) -> Snapshot | None:
    if not value:
        return None
    parts = value.split(",")
    if len(parts) < 12:
        return None
    last = _float(parts, 1)
    change = _float(parts, 4)
    if last is None or last <= 0:
        return None
    previous = last - change if change is not None else last
    return Snapshot(
        symbol=symbol,
        name=parts[0] or symbol,
        last=last,
        prev_close=previous,
        open=_float(parts, 5) or last,
        high=_float(parts, 6) or last,
        low=_float(parts, 7) or last,
        volume=_float(parts, 10) or 0.0,
        amount=_float(parts, 11) or 0.0,
        ts=_timestamp(parts[3][:10], parts[3][11:19] if len(parts[3]) > 10 else ""),
        source="sina",
    )


def _parse_dxy(value: str | None) -> Snapshot | None:
    if not value:
        return None
    parts = value.split(",")
    if len(parts) < 11:
        return None
    last = _float(parts, 1)
    if last is None or last <= 0:
        return None
    return Snapshot(
        symbol="DXY",
        name=parts[9] or "美元指数",
        last=last,
        prev_close=_float(parts, 3) or last,
        open=_float(parts, 5) or last,
        high=_float(parts, 6) or last,
        low=_float(parts, 7) or last,
        volume=0.0,
        amount=0.0,
        ts=_timestamp(parts[10], parts[0]),
        source="sina",
    )


def _parse_hk(symbol: str, value: str | None) -> Snapshot | None:
    if not value:
        return None
    parts = value.split(",")
    if len(parts) < 19:
        return None
    last = _float(parts, 6)
    if last is None or last <= 0:
        return None
    day = parts[17].replace("/", "-")
    return Snapshot(
        symbol=symbol,
        name=parts[1] or symbol,
        last=last,
        prev_close=_float(parts, 3) or last,
        open=_float(parts, 2) or last,
        high=_float(parts, 4) or last,
        low=_float(parts, 5) or last,
        volume=_float(parts, 11) or 0.0,
        amount=_float(parts, 12) or 0.0,
        ts=_timestamp(day, parts[18]),
        source="sina",
    )


def _parse_sge(value: str | None) -> Snapshot | None:
    if not value:
        return None
    parts = value.split(",")
    if len(parts) < 17:
        return None
    last = _float(parts, 3)
    previous = _float(parts, 9) or last
    if last is None or last <= 0:
        return None
    return Snapshot(
        symbol="AU9999",
        name="上金所 Au99.99",
        last=last,
        prev_close=previous,
        open=last,
        high=_float(parts, 7) or last,
        low=_float(parts, 8) or last,
        volume=_float(parts, 14) or 0.0,
        amount=_float(parts, 15) or 0.0,
        ts=_timestamp(parts[16][:10] if len(parts) > 16 else "", parts[16][11:19] if len(parts) > 16 else ""),
        source="sina",
    )


def _inverse(value: float | None, fallback: float) -> float:
    if value is None or value <= 0:
        return fallback
    return 1.0 / value


def _float(parts: list[str], index: int) -> float | None:
    if index >= len(parts):
        return None
    try:
        return float(parts[index])
    except (TypeError, ValueError):
        return None


def _timestamp(day: str, clock: str) -> datetime:
    try:
        return datetime.fromisoformat(f"{day}T{clock[:8]}")
    except ValueError:
        return datetime.now(ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)
