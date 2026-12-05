from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class MacroSynthesis(BaseModel):
    """Output of the market-wide macro synthesis node."""

    outlook: Literal["bullish", "neutral", "bearish"] = Field(
        description="Market-wide short-term outlook"
    )
    key_drivers: list[str] = Field(
        description="Top 3-5 macro drivers with [id] citations"
    )
    analysis_markdown: str = Field(
        description="Detailed macro narrative (Markdown format) with [id] citations"
    )


class SectorSynthesis(BaseModel):
    """Output of the sector-level synthesis node."""

    sector_name: str
    outlook: Literal["bullish", "neutral", "bearish"] = Field(
        description="Sector outlook"
    )
    key_drivers: list[str] = Field(
        description="Top 3-5 sector drivers with [id] citations"
    )
    analysis_markdown: str = Field(
        description="Detailed sector analysis (Markdown format) with [id] citations"
    )


class TickerSynthesis(BaseModel):
    """Output of the ticker-level synthesis node."""

    canonical_ticker: str
    recommendation: Literal[
        "buy", "add", "hold", "reduce", "sell", "strong_sell", "watch", "no_action", "insufficient_data"
    ]
    confidence_score: int = Field(
        ge=0, le=100, description="Confidence in the recommendation (0-100)"
    )
    target_price: float | None = Field(
        default=None, description="12-month target price (INR), or null if insufficient data"
    )
    rationale: list[str] = Field(
        description="Key points of investment rationale with [id] citations"
    )
    risk_factors: list[str] = Field(
        description="Key risk factors with [id] citations"
    )
    bear_case: str = Field(
        description="Detailed downside scenario analysis with [id] citations"
    )
    kill_the_company: str = Field(
        description="Structural/catastrophic risk that could ruin the company (non-generic)"
    )
    analysis_markdown: str = Field(
        description="Detailed company-specific analysis (Markdown format) with [id] citations"
    )
    
    # Provenance and status fields
    source: Literal["watchlist", "discovered"] = Field(default="watchlist")
    discovery_vector: str | None = Field(default=None)
    discovery_reason: str | None = Field(default=None)
    frontier_judgment_unavailable: bool = Field(default=False)


class CioDelta(BaseModel):
    """The CIO step's verdict: only the fields it may change, not a rewritten thesis."""

    recommendation: Literal[
        "buy", "add", "hold", "reduce", "sell", "strong_sell", "watch", "no_action", "insufficient_data"
    ]
    confidence_score: int = Field(ge=0, le=100, description="Confidence in the recommendation (0-100)")
    target_price: float | None = Field(default=None, description="12-month target price (INR), or null")
    what_changed_and_why: str = Field(
        description="What you changed from the analyst's thesis (recommendation, confidence, target, or nothing) and why, citing [id]s."
    )


class PortfolioSynthesis(BaseModel):
    """Output of the portfolio aggregation/synthesis node."""

    allocation_adjustments: list[str] = Field(
        description="Suggested portfolio allocation adjustments with rationales referencing [id]"
    )
    top_picks: list[str] = Field(
        description="Top high-conviction tickers from the watchlist"
    )
    risk_aggregates: str = Field(
        description="Markdown overview of portfolio risk concentration"
    )
    analysis_markdown: str = Field(
        description="Detailed portfolio-wide synthesis narrative with [id] citations"
    )
