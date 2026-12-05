from __future__ import annotations

import asyncio
import json

from langchain_core.tools import ToolException, tool

from app.market_data.provider import (
    ProviderError,
    TickerNotFoundError,
    YFinanceProvider,
)
from app.ta.lib import compute_ema, compute_rsi, compute_sma

_provider = YFinanceProvider()


async def _latest_indicator(name: str, fn, ticker: str, window: int, period: str, interval: str, min_bars: int) -> str:
    """Fetch bars, compute an indicator series, and return its latest value as JSON.

    A too-short period used to yield ``"latest_value": null`` silently; now the
    tool says why, so the model can retry with a longer period.
    """
    ticker = ticker.upper()
    try:
        hist = await asyncio.to_thread(_provider.get_historical, ticker, period, interval)
    except (TickerNotFoundError, ProviderError) as exc:
        raise ToolException(f"Data fetch failed: {exc}") from exc
    if not hist.bars:
        raise ToolException(f"No price bars found for '{ticker}'.")
    latest = next((v for v in reversed(fn(hist.bars, window)) if v is not None), None)
    if latest is None:
        raise ToolException(
            f"{name}_{window} needs at least {min_bars} bars but period='{period}' returned "
            f"{len(hist.bars)}. Retry with a longer period (e.g. '6mo' or '1y')."
        )
    return json.dumps({"ticker": ticker, "indicator": f"{name}_{window}", "latest_value": latest})


@tool
async def compute_sma_tool(ticker: str, window: int = 50, period: str = "1y", interval: str = "1d") -> str:
    """Compute Simple Moving Average (SMA) for a ticker. Returns the latest value."""
    return await _latest_indicator("SMA", compute_sma, ticker, window, period, interval, min_bars=window)


@tool
async def compute_ema_tool(ticker: str, window: int = 20, period: str = "1y", interval: str = "1d") -> str:
    """Compute Exponential Moving Average (EMA) for a ticker. Returns the latest value."""
    return await _latest_indicator("EMA", compute_ema, ticker, window, period, interval, min_bars=window)


@tool
async def compute_rsi_tool(ticker: str, window: int = 14, period: str = "1y", interval: str = "1d") -> str:
    """Compute Relative Strength Index (RSI) for a ticker. Returns the latest value."""
    return await _latest_indicator("RSI", compute_rsi, ticker, window, period, interval, min_bars=window + 1)
