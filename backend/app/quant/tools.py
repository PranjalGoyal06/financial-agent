"""The agent's single analytics tool: every metric and indicator from one cached bar series."""

from __future__ import annotations

import json

from langchain_core.tools import ToolException, tool

from app.market_data.provider import ProviderError, TickerNotFoundError
from app.market_data.service import market_data
from app.quant.lib import compute_all_metrics, compute_sharpe_ratio
from app.ta.lib import compute_ema, compute_rsi, compute_sma

_DESC = (
    "Compute price analytics for an Indian equity ticker (must end with .NS or .BO) "
    "over one bar series: total return, CAGR, annualised volatility, max drawdown "
    "(with peak and trough dates), Sharpe ratio, distance from the 52-week high and "
    "low, and the latest SMA, EMA and RSI. 'period' accepts 1mo 3mo 6mo 1y 2y 5y. "
    "An indicator needs at least 'window' bars; it is null with a reason when the "
    "period is too short. Call this once per ticker instead of fetching bars yourself."
)


def _latest(series: list[float | None]) -> float | None:
    return next((v for v in reversed(series) if v is not None), None)


def _indicator(name: str, values: list[float | None], window: int, min_bars: int, bars: int) -> dict:
    latest = _latest(values)
    entry: dict = {"name": f"{name}_{window}", "latest_value": latest}
    if latest is None:
        entry["reason"] = f"needs at least {min_bars} bars, period returned {bars}; use a longer period"
    return entry


@tool(description=_DESC)
async def compute_metrics_tool(
    ticker: str,
    period: str = "1y",
    interval: str = "1d",
    sma_window: int = 50,
    ema_window: int = 20,
    rsi_window: int = 14,
    risk_free_rate: float = 0.065,
) -> str:
    """Return-, risk- and indicator metrics for one ticker."""
    ticker = ticker.upper()
    try:
        hist = await market_data().get_historical(ticker, period, interval)
    except (TickerNotFoundError, ProviderError) as exc:
        raise ToolException(f"Data fetch failed: {exc}") from exc
    bars = hist.bars
    if not bars:
        raise ToolException(f"No price bars found for '{ticker}'.")

    metrics = compute_all_metrics(bars)
    metrics["sharpe_ratio"] = compute_sharpe_ratio(bars, risk_free_rate=risk_free_rate)
    n = len(bars)
    return json.dumps(
        {
            "ticker": ticker,
            "period": period,
            "interval": interval,
            "from_date": str(bars[0].date),
            "to_date": str(bars[-1].date),
            "risk_free_rate": risk_free_rate,
            **metrics,
            "indicators": [
                _indicator("SMA", compute_sma(bars, sma_window), sma_window, sma_window, n),
                _indicator("EMA", compute_ema(bars, ema_window), ema_window, ema_window, n),
                _indicator("RSI", compute_rsi(bars, rsi_window), rsi_window, rsi_window + 1, n),
            ],
            "fetched_at": hist.fetched_at.isoformat(),
        },
        default=str,
    )


compute_metrics_tool.handle_tool_error = True
