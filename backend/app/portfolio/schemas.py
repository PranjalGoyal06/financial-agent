"""Response models for the portfolio endpoints."""
from __future__ import annotations

from pydantic import BaseModel

# Decimal quantities and prices are sent as integers when whole, floats otherwise.
Number = int | float


class Holding(BaseModel):
    id: str
    raw_ticker: str
    canonical_ticker: str
    exchange: str
    asset_class: str
    quantity: Number
    avg_cost: Number
    currency: str
    purchase_date: str | None
    created_at: str


class PortfolioResponse(BaseModel):
    user_id: str
    portfolio_id: str
    holdings: list[Holding]
    total_holdings: int
    realized_pnl: Number
    updated_at: str


class ValuedHolding(Holding):
    market_value: float | None
    unrealized_pnl_pct: float | None
    recommendation: str | None
    confidence_score: Number | None
    last_updated: str | None
    run_id: str | None


class ValuedSummary(BaseModel):
    total_market_value: float
    total_unrealized_pnl: float
    realized_pnl: float


class ValuedPortfolio(BaseModel):
    summary: ValuedSummary
    holdings: list[ValuedHolding]


class HoldingQuote(BaseModel):
    """A quote with a one-month sparkline, or only `error` when the fetch failed.

    Served with exclude_unset, so a failed quote carries just the error.
    """

    ticker: str | None = None
    exchange: str | None = None
    price: float | None = None
    day_change: float | None = None
    day_change_pct: float | None = None
    volume: int | None = None
    week52_high: float | None = None
    week52_low: float | None = None
    provider: str | None = None
    fetched_at: str | None = None
    fresh_until: str | None = None
    is_stale: bool | None = None
    sparkline: list[float] | None = None
    error: str | None = None


class UploadResult(BaseModel):
    import_id: str
    imported_count: int
    holdings: list[Holding]
    warnings: list[str]


class UploadFieldError(BaseModel):
    row: int
    field: str
    message: str


class UploadErrorResponse(BaseModel):
    message: str
    errors: list[UploadFieldError]
