"""Track-record endpoints over a real database, with market data stubbed."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.db import AsyncSessionLocal
from app.market_data.schemas import HistoricalBar, HistoricalDataResponse
from app.market_data.service import MarketDataService, set_market_data
from app.models import RecommendationLogModel
from fastapi.testclient import TestClient
from sqlalchemy import delete

TODAY = date.today()


def _history(symbol: str, period: str, interval: str) -> HistoricalDataResponse:
    """Daily bars for 300 days: the stock climbs 0.1% a day, the Nifty is flat."""
    start = TODAY - timedelta(days=300)
    bars = []
    for i in range(301):
        close = 20000.0 if symbol == "^NSEI" else 100.0 * (1.001 ** i)
        bars.append(HistoricalBar(date=start + timedelta(days=i), open=close, high=close, low=close, close=close, volume=1))
    return HistoricalDataResponse(
        ticker=symbol, range=period, interval=interval, bars=bars, adjusted=True,
        provider="stub", fetched_at=datetime.now(timezone.utc),
    )


@pytest.fixture()
def logged(client: TestClient):
    provider = MagicMock()
    provider.get_historical.side_effect = _history
    set_market_data(MarketDataService(provider, use_db_cache=False, min_interval_s=0))
    run_id = f"test-run-{uuid4()}"
    ticker = f"ZZ{uuid4().hex[:6].upper()}.NS"
    rows = [
        RecommendationLogModel(run_id=run_id, ticker=ticker, recommendation="buy", confidence_score=72,
                               recommended_on=TODAY - timedelta(days=100)),
        RecommendationLogModel(run_id=run_id, ticker=ticker, recommendation="hold", confidence_score=55,
                               recommended_on=TODAY - timedelta(days=5)),
    ]

    async def setup() -> None:
        async with AsyncSessionLocal() as session, session.begin():
            session.add_all(rows)

    async def teardown() -> None:
        async with AsyncSessionLocal() as session, session.begin():
            await session.execute(delete(RecommendationLogModel).where(RecommendationLogModel.run_id == run_id))

    asyncio.run(setup())
    yield ticker
    asyncio.run(teardown())


def test_ticker_track_record(client: TestClient, logged: str):
    resp = client.get(f"/api/v1/research/track-record/{logged.removesuffix('.NS')}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ticker"] == logged
    assert body["benchmark"] == "^NSEI"
    buy, hold = sorted(body["verdicts"], key=lambda v: v["recommendation"])
    # 100 days old: 1m and 3m have elapsed, 6m has not.
    assert [o["months"] for o in buy["outcomes"]] == [1, 3]
    one = buy["outcomes"][0]
    assert one["benchmark_return_pct"] == 0.0
    assert one["excess_return_pct"] == one["stock_return_pct"] > 0
    assert one["correct"] is True
    # Five days old: nothing to score yet.
    assert hold["outcomes"] == [] and hold["note"] is None
    stats = {(s["recommendation"], s["months"]): s for s in body["by_verdict"]}
    assert stats[("buy", 1)]["hit_rate"] == 1.0


def test_summary_includes_logged_ticker(client: TestClient, logged: str):
    resp = client.get("/api/v1/research/track-record")
    assert resp.status_code == 200
    body = resp.json()
    assert body["horizons"] == [1, 3, 6]
    assert any(t["ticker"] == logged and t["verdicts"] == 2 for t in body["tickers"])
    assert {r["months"] for r in body["overall"]} == {1, 3, 6}
    assert len(body["calibration"]) == 15


def test_unknown_ticker_is_404(client: TestClient):
    assert client.get("/api/v1/research/track-record/NOSUCHTICKER").status_code == 404
