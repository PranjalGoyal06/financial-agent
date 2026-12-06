"""Split history lookup: yfinance's series becomes dated ratios, oldest first."""
from __future__ import annotations

import asyncio
from datetime import date
from types import SimpleNamespace

import pandas as pd
import yfinance as yf
from app.market_data.service import MarketDataService


def test_get_splits_parses_yfinance_series(monkeypatch) -> None:
    index = pd.to_datetime(["2024-10-28", "2017-09-07"]).tz_localize("Asia/Kolkata")
    series = pd.Series([2.0, 2.0], index=index)
    calls = []
    monkeypatch.setattr(yf, "Ticker", lambda symbol: calls.append(symbol) or SimpleNamespace(splits=series))

    service = MarketDataService(use_db_cache=False, min_interval_s=0)
    history = asyncio.run(service.get_splits("RELIANCE.NS"))

    assert [(e.date, e.ratio) for e in history.splits] == [(date(2017, 9, 7), 2.0), (date(2024, 10, 28), 2.0)]
    assert calls == ["RELIANCE.NS"]


def test_get_splits_with_no_history(monkeypatch) -> None:
    monkeypatch.setattr(yf, "Ticker", lambda symbol: SimpleNamespace(splits=pd.Series([], dtype=float)))
    service = MarketDataService(use_db_cache=False, min_interval_s=0)
    assert asyncio.run(service.get_splits("TCS.NS")).splits == []
