"""Startup maintenance: remove demo rows from live caches."""

from __future__ import annotations

from sqlalchemy import delete, select

from ..domain.catalog import (
    FX_SERIES,
    INVERSE_FX_SERIES,
    YIELD_TENORS,
)
from ..repositories.models import (
    BalanceSheetRow,
    BarRow,
    DividendRow,
    FinancialReportRow,
    IndexValuationRow,
    SecurityRow,
    SyncStateRow,
)


def purge_demo_cache(session_factory) -> dict[str, int]:
    """Delete rows written by the demo provider from a non-demo database.

    Older builds allowed auto mode to fall back to the demo provider and store
    that data under the same cache keys as real data. This removes every such
    row so it cannot be served as real data again. Safe to call repeatedly.
    """
    removed = {
        "bars": 0,
        "securities": 0,
        "financial_reports": 0,
        "dividends": 0,
        "balance_sheets": 0,
        "index_valuations": 0,
        "sync_state": 0,
    }
    with session_factory() as session:
        states = session.scalars(
            select(SyncStateRow).where(SyncStateRow.note == "demo")
        ).all()
        bar_targets: set[tuple[str, str, str]] = set()
        clear_securities = False
        for state in states:
            key = state.key
            if key.startswith("bars:"):
                parts = key.split(":")
                if len(parts) >= 4:
                    bar_targets.add((parts[1], parts[2], parts[3]))
                continue
            rest = key.removeprefix("series:")
            version, sep, remainder = rest.partition(":")
            if sep and version.startswith("v") and version[1:].isdigit():
                rest = remainder
            if rest == "fx":
                for symbol in set(FX_SERIES) | set(INVERSE_FX_SERIES):
                    bar_targets.add((symbol, "1d", "none"))
            elif rest == "yields":
                for _column, code, _name in YIELD_TENORS:
                    bar_targets.add((code, "1d", "none"))
            elif rest.startswith(("fx:", "commodity:", "cnbc:")):
                bar_targets.add((rest.split(":", 1)[1], "1d", "none"))
            elif key.startswith("securities:"):
                clear_securities = True
        for symbol, timeframe, adjust in bar_targets:
            result = session.execute(
                delete(BarRow).where(
                    BarRow.symbol == symbol,
                    BarRow.timeframe == timeframe,
                    BarRow.adjust == adjust,
                )
            )
            removed["bars"] += result.rowcount or 0
        if clear_securities:
            result = session.execute(delete(SecurityRow))
            removed["securities"] += result.rowcount or 0
        for name, model in (
            ("financial_reports", FinancialReportRow),
            ("dividends", DividendRow),
            ("balance_sheets", BalanceSheetRow),
            ("index_valuations", IndexValuationRow),
        ):
            result = session.execute(delete(model).where(model.source == "demo"))
            removed[name] += result.rowcount or 0
        if states:
            result = session.execute(
                delete(SyncStateRow).where(SyncStateRow.note == "demo")
            )
            removed["sync_state"] += result.rowcount or 0
        session.commit()
    return removed
