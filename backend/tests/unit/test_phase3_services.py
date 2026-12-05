from __future__ import annotations

import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from app.chat.commands import match_command
from app.market_data.schemas import HistoricalBar, HistoricalDataResponse, MarketQuote
from app.market_data.service import MarketDataService, set_market_data
from app.quant.tools import compute_metrics_tool


def _quote(ticker: str = "INFY.NS") -> MarketQuote:
    now = datetime.now(timezone.utc)
    return MarketQuote(
        ticker=ticker, exchange="NSE", price=100.0, day_change=1.0, day_change_pct=1.0,
        volume=1, week52_high=120.0, week52_low=80.0, provider="yfinance", fetched_at=now,
        fresh_until=now + timedelta(seconds=90), is_stale=False,
    )


def _hist(n: int = 260) -> HistoricalDataResponse:
    start = date(2025, 1, 1)
    bars = [
        HistoricalBar(date=start + timedelta(days=i), open=100 + i, high=101 + i, low=99 + i, close=100 + i, volume=10)
        for i in range(n)
    ]
    return HistoricalDataResponse(
        ticker="INFY.NS", range="1y", interval="1d", bars=bars,
        adjusted=True, provider="yfinance", fetched_at=datetime.now(timezone.utc),
    )


def test_service_caches_in_memory_and_dedupes_concurrent_calls():
    provider = MagicMock()
    provider.get_quote.side_effect = lambda t: _quote(t)
    svc = MarketDataService(provider, use_db_cache=False, min_interval_s=0)

    async def run():
        await asyncio.gather(*(svc.get_quote("infy") for _ in range(5)))
        return await svc.get_quote("INFY.NS")

    quote = asyncio.run(run())
    assert quote.ticker == "INFY.NS"
    provider.get_quote.assert_called_once_with("INFY.NS")  # bare "infy" normalised to the Yahoo symbol


def test_service_does_not_cache_failures():
    provider = MagicMock()
    provider.get_quote.side_effect = [RuntimeError("down"), _quote()]
    svc = MarketDataService(provider, use_db_cache=False, min_interval_s=0)
    with pytest.raises(RuntimeError):
        asyncio.run(svc.get_quote("INFY.NS"))
    assert asyncio.run(svc.get_quote("INFY.NS")).price == 100.0


def test_compute_metrics_tool_returns_metrics_and_indicators():
    provider = MagicMock()
    provider.get_historical.return_value = _hist()
    set_market_data(MarketDataService(provider, use_db_cache=False, min_interval_s=0))
    try:
        out = json.loads(asyncio.run(compute_metrics_tool.ainvoke({"ticker": "INFY.NS"})))
    finally:
        set_market_data(None)
    assert out["total_return"] > 0
    assert {i["name"] for i in out["indicators"]} == {"SMA_50", "EMA_20", "RSI_14"}
    assert all(i["latest_value"] is not None for i in out["indicators"])


def test_compute_metrics_tool_explains_short_series():
    provider = MagicMock()
    provider.get_historical.return_value = _hist(10)
    set_market_data(MarketDataService(provider, use_db_cache=False, min_interval_s=0))
    try:
        out = json.loads(asyncio.run(compute_metrics_tool.ainvoke({"ticker": "INFY.NS", "period": "1mo"})))
    finally:
        set_market_data(None)
    sma = next(i for i in out["indicators"] if i["name"] == "SMA_50")
    assert sma["latest_value"] is None and "longer period" in sma["reason"]


@pytest.mark.parametrize(
    ("message", "prefix"),
    [("/compare INFY vs TCS", "/compare"), ("/recommend", "/recommend"), ("/comparex", None), ("hi /compare", None)],
)
def test_match_command(message, prefix):
    command = match_command(message)
    assert (command.prefix if command else None) == prefix
