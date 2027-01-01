from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import func, select

from app.domain.models import Bar
from app.repositories import models
from app.repositories.bars import BarsRepository
from app.repositories.db import Base, make_engine, make_session_factory
from app.services.maintenance import purge_demo_cache


def _bar(symbol: str, day: date) -> models.BarRow:
    return models.BarRow(
        symbol=symbol,
        timeframe="1d",
        adjust="none",
        date=day,
        open=1.0,
        high=1.0,
        low=1.0,
        close=1.0,
    )


def test_purge_demo_cache_removes_only_demo_rows(tmp_path) -> None:
    db_path = tmp_path / "cleanup.db"
    engine = make_engine(f"sqlite+pysqlite:///{db_path}")
    Base.metadata.create_all(engine)
    session_factory = make_session_factory(engine)
    now = datetime(2025, 1, 2)
    with session_factory() as session:
        session.add_all(
            [
                _bar("SH600519", date(2025, 1, 2)),
                _bar("SH600036", date(2025, 1, 2)),
                _bar("USDCNY", date(2025, 1, 2)),
                models.SyncStateRow(
                    key="bars:SH600519:1d:none", fetched_at=now, note="demo"
                ),
                models.SyncStateRow(
                    key="bars:SH600036:1d:none", fetched_at=now, note="tdx"
                ),
                models.SyncStateRow(key="series:fx", fetched_at=now, note="demo"),
                models.SyncStateRow(
                    key="index_valuation:SH000300:pe_ttm",
                    fetched_at=now,
                    note="demo",
                ),
                models.SyncStateRow(
                    key="index_valuation:SH000016:pe_ttm",
                    fetched_at=now,
                    note="csindex",
                ),
                models.IndexValuationRow(
                    index_symbol="SH000300",
                    metric="pe_ttm",
                    date=date(2025, 1, 2),
                    value=10.86,
                    source="demo",
                ),
                models.IndexValuationRow(
                    index_symbol="SH000016",
                    metric="pe_ttm",
                    date=date(2025, 1, 2),
                    value=12.2,
                    source="csindex",
                ),
                models.FinancialReportRow(
                    symbol="SH600519",
                    report_date=date(2025, 9, 30),
                    period_type="Q3",
                    currency="CNY",
                    source="demo",
                ),
                models.FinancialReportRow(
                    symbol="SH600036",
                    report_date=date(2025, 9, 30),
                    period_type="Q3",
                    currency="CNY",
                    source="eastmoney",
                ),
                models.DividendRow(
                    symbol="SH600519",
                    cash_per_share_pretax=1.0,
                    source="demo",
                ),
                models.DividendRow(
                    symbol="SH600036",
                    cash_per_share_pretax=2.0,
                    source="eastmoney",
                ),
                models.BalanceSheetRow(
                    symbol="SH600519",
                    report_date=date(2025, 9, 30),
                    total_assets=1.0,
                    total_liabilities=1.0,
                    assets_json="[]",
                    liabilities_json="[]",
                    source="demo",
                ),
                models.BalanceSheetRow(
                    symbol="SH600036",
                    report_date=date(2025, 9, 30),
                    total_assets=2.0,
                    total_liabilities=2.0,
                    assets_json="[]",
                    liabilities_json="[]",
                    source="eastmoney",
                ),
            ]
        )
        session.commit()

    removed = purge_demo_cache(session_factory)
    assert removed["bars"] == 2
    assert removed["index_valuations"] == 1
    assert removed["financial_reports"] == 1
    assert removed["dividends"] == 1
    assert removed["balance_sheets"] == 1
    assert removed["sync_state"] == 3

    with session_factory() as session:
        bars = session.scalars(select(models.BarRow.symbol)).all()
        assert bars == ["SH600036"]
        states = session.scalars(select(models.SyncStateRow.key)).all()
        assert states == ["bars:SH600036:1d:none", "index_valuation:SH000016:pe_ttm"]
        assert (
            session.scalar(
                select(func.count()).select_from(models.IndexValuationRow)
            )
            == 1
        )
        assert session.scalar(select(models.IndexValuationRow.index_symbol)) == "SH000016"
        assert session.scalar(select(models.FinancialReportRow.symbol)) == "SH600036"
        assert session.scalar(select(models.DividendRow.symbol)) == "SH600036"
        assert session.scalar(select(models.BalanceSheetRow.symbol)) == "SH600036"

    assert not any(purge_demo_cache(session_factory).values())


def test_purge_demo_cache_handles_versioned_series_keys(tmp_path) -> None:
    db_path = tmp_path / "versioned.db"
    engine = make_engine(f"sqlite+pysqlite:///{db_path}")
    Base.metadata.create_all(engine)
    session_factory = make_session_factory(engine)
    now = datetime(2025, 1, 2)
    with session_factory() as session:
        session.add_all(
            [
                _bar("USDJPY", date(2025, 1, 2)),
                models.SyncStateRow(
                    key="series:v2:fx", fetched_at=now, note="demo"
                ),
            ]
        )
        session.commit()
    removed = purge_demo_cache(session_factory)
    assert removed["bars"] == 1
    assert removed["sync_state"] == 1


def test_bars_replace_removes_dates_missing_from_new_data(tmp_path) -> None:
    db_path = tmp_path / "bars.db"
    engine = make_engine(f"sqlite+pysqlite:///{db_path}")
    Base.metadata.create_all(engine)
    session_factory = make_session_factory(engine)
    with session_factory() as session:
        repo = BarsRepository(session)
        repo.upsert(
            "USDCNY",
            "1d",
            "none",
            [_bar_model(date(2021, 4, 1), 6.57), _bar_model(date(2021, 4, 2), 4.84)],
        )
        repo.replace("USDCNY", "1d", "none", [_bar_model(date(2021, 4, 1), 6.57)])
        dates = [bar.date for bar in repo.fetch("USDCNY", "1d", "none")]
        assert dates == [date(2021, 4, 1)]


def _bar_model(day: date, close: float) -> Bar:
    return Bar(date=day, open=close, high=close, low=close, close=close)
