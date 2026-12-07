"""Phase 5a: every ticker verdict is logged with its date and price."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.market_data.schemas import MarketQuote
from app.market_data.service import MarketDataService, set_market_data
from app.research.track_record import build_log_rows, fetch_prices


def _quote(ticker: str) -> MarketQuote:
    now = datetime.now(timezone.utc)
    return MarketQuote(
        ticker=ticker, exchange="NSE", price=1234.5, day_change=1.0, day_change_pct=0.1,
        volume=1, week52_high=1500.0, week52_low=900.0, provider="yfinance", fetched_at=now,
        fresh_until=now + timedelta(seconds=90), is_stale=False,
    )


def test_build_log_rows_records_verdict_price_and_date():
    synth = {
        "TCS.NS": SimpleNamespace(recommendation="hold", confidence_score=62, target_price=4100.0),
        "INFY.NS": SimpleNamespace(recommendation="buy", confidence_score=70, target_price=None),
    }
    prices = {"TCS.NS": (Decimal("3900.5"), "INR"), "INFY.NS": (None, None)}
    rows = {r.ticker: r for r in build_log_rows("run_x", synth, prices, on=date(2026, 12, 6))}

    assert rows["TCS.NS"].recommendation == "hold"
    assert rows["TCS.NS"].price_at_recommendation == Decimal("3900.5")
    # A model-written target price is never logged; the column stays null.
    assert rows["TCS.NS"].target_price is None
    assert rows["TCS.NS"].recommended_on == date(2026, 12, 6)
    # A missing quote still logs the verdict, with a null price.
    assert rows["INFY.NS"].price_at_recommendation is None
    assert rows["INFY.NS"].target_price is None


def test_fetch_prices_tolerates_a_failing_quote():
    provider = MagicMock()

    def quote(t: str) -> MarketQuote:
        if t == "BAD.NS":
            raise RuntimeError("no data")
        return _quote(t)

    provider.get_quote.side_effect = quote
    set_market_data(MarketDataService(provider, use_db_cache=False, min_interval_s=0))
    try:
        prices = asyncio.run(fetch_prices(["TCS.NS", "BAD.NS"]))
    finally:
        set_market_data(None)
    assert prices["TCS.NS"] == (Decimal("1234.5"), "INR")
    assert prices["BAD.NS"] == (None, None)
