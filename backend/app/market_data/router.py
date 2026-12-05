from __future__ import annotations

from collections.abc import Awaitable
from typing import Annotated, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.instruments.resolver import resolve_instrument
from app.market_data.provider import ProviderError, TickerNotFoundError
from app.market_data.schemas import AssetResolution, HistoricalDataResponse, MarketQuote
from app.market_data.service import market_data

router = APIRouter(prefix="/tools", tags=["market-data"])

T = TypeVar("T")

_VALID_RANGES = frozenset({"1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "ytd", "max"})
_VALID_INTERVALS = frozenset({"1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "1d", "5d", "1wk", "1mo", "1q"})
_VALID_SUFFIXES = (".NS", ".BO")


@router.get("/resolve-asset", response_model=AssetResolution)
async def resolve_asset_endpoint(
    query: Annotated[str, Query(min_length=1, max_length=200)],
    session: AsyncSession = Depends(get_session),
) -> AssetResolution:
    """Map a free-text company name or alias to NSE/BSE ticker candidates.

    Example: GET /api/v1/tools/resolve-asset?query=tata+motors
    """
    return await resolve_instrument(session, query)


@router.get("/quote", response_model=MarketQuote)
async def quote_endpoint(ticker: Annotated[str, Query(min_length=1, max_length=40)]) -> MarketQuote:
    """Latest price snapshot for an NSE (.NS) or BSE (.BO) ticker, cached for 90 seconds.

    Example: GET /api/v1/tools/quote?ticker=INFY.NS
    """
    ticker = ticker.upper()
    _validate_indian_ticker(ticker)
    return await _guard(market_data().get_quote(ticker))


@router.get("/historical-data", response_model=HistoricalDataResponse)
async def historical_data_endpoint(
    ticker: Annotated[str, Query(min_length=1, max_length=40)],
    range: Annotated[str, Query()] = "6mo",
    interval: Annotated[str, Query()] = "1d",
) -> HistoricalDataResponse:
    """Provider-adjusted OHLCV bars. Cached 90 seconds while today's bar is open, else 24 hours.

    Example: GET /api/v1/tools/historical-data?ticker=INFY.NS&range=6mo&interval=1d
    """
    ticker = ticker.upper()
    _validate_indian_ticker(ticker)
    if range not in _VALID_RANGES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid range '{range}'. Valid values: {sorted(_VALID_RANGES)}",
        )
    if interval not in _VALID_INTERVALS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid interval '{interval}'. Valid values: {sorted(_VALID_INTERVALS)}",
        )
    return await _guard(market_data().get_historical(ticker, range, interval))


async def _guard(call: Awaitable[T]) -> T:
    """Translate provider failures into HTTP errors."""
    try:
        return await call
    except TickerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Market data provider is temporarily unavailable.",
        ) from exc


def _validate_indian_ticker(ticker: str) -> None:
    if not any(ticker.endswith(s) for s in _VALID_SUFFIXES):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Ticker '{ticker}' must end with .NS (NSE) or .BO (BSE). "
                "Use /api/v1/tools/resolve-asset to find the canonical ticker for a company."
            ),
        )
