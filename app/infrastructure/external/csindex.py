"""CSI 300 index PE history from China Securities Index official API."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date
import time

import httpx
from loguru import logger

from ...domain.models import QuotePoint
from .base import LiveProvider, ProviderError

_URL = "https://www.csindex.com.cn/csindex-home/perf/index-perf"
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) xfinance/0.1",
    "Referer": "https://www.csindex.com.cn/",
    "Accept": "application/json",
}


class CsIndexProvider(LiveProvider):
    source = "csindex"

    def __init__(self, timeout: float = 10.0) -> None:
        self.client = httpx.Client(timeout=timeout, headers=_HEADERS)

    def daily_pe(
        self,
        index_code: str = "000300",
        *,
        end: date | None = None,
        start_year: int | None = None,
    ) -> list[QuotePoint]:
        last = end or date.today()
        first_year = start_year if start_year is not None else max(last.year - 9, 2005)
        years = list(range(min(first_year, last.year), last.year + 1))

        def load(year: int) -> list[QuotePoint]:
            start = f"{year}0101"
            finish = (
                last.strftime("%Y%m%d") if year == last.year else f"{year}1231"
            )
            payload = None
            last_error: Exception | None = None
            for attempt in range(3):
                try:
                    response = self.client.get(
                        _URL,
                        params={
                            "indexCode": index_code,
                            "startDate": start,
                            "endDate": finish,
                        },
                    )
                    response.raise_for_status()
                    payload = response.json()
                    last_error = None
                    break
                except Exception as error:  # pragma: no cover - network dependent
                    last_error = error
                    if attempt < 2:
                        time.sleep(0.25 * (attempt + 1))
            if last_error is not None or payload is None:  # pragma: no cover
                logger.warning(
                    "CSIndex request failed for {} {}: {}",
                    index_code,
                    year,
                    last_error,
                )
                raise ProviderError(
                    f"中证指数估值源不可用: {last_error}"
                ) from last_error
            points: list[QuotePoint] = []
            for row in payload.get("data") or []:
                raw_day = str(row.get("tradeDate") or "")
                # CSI's daily performance payload exposes the index PE in ``peg``.
                value = row.get("peg")
                try:
                    day = date(int(raw_day[:4]), int(raw_day[4:6]), int(raw_day[6:8]))
                    number = float(value)
                except (TypeError, ValueError):
                    continue
                if number > 0 and day <= last:
                    points.append(QuotePoint(day, number))
            return points

        merged: dict[date, float] = {}
        workers = max(1, min(4, len(years)))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            for points in executor.map(load, years):
                for point in points:
                    merged[point.date] = point.value
        if not merged:
            raise ProviderError("中证指数未返回沪深300市盈率历史")
        return [QuotePoint(day, merged[day]) for day in sorted(merged)]

    def close(self) -> None:
        self.client.close()
