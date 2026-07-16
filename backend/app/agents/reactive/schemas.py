from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

# ── Literal types ─────────────────────────────────────────────────────────────

QueryIntent = Literal[
    "recommendation",
    "portfolio_analysis",
    "comparison",
    "data_request",
    "generic",
]

SourceType = Literal["market_quote", "historical", "resolution"]

QualityTier = Literal["fresh", "stale", "unavailable"]

ConfidenceTier = Literal["high", "medium", "low", "insufficient"]


# ── Classification ────────────────────────────────────────────────────────────


class IntentPlan(BaseModel):
    """Structured output of the intent classifier.

    Used as the schema for with_structured_output() when the heuristic pass
    is ambiguous. relevant_tickers should contain only tickers explicitly
    mentioned in the user query (without exchange suffixes — normalisation
    happens downstream).
    """

    intent: QueryIntent
    relevant_tickers: list[str] = Field(default_factory=list)
    reasoning: str = ""


# ── Evidence ──────────────────────────────────────────────────────────────────


class EvidenceItem(BaseModel):
    """A single verified fact retrieved from a market data provider.

    evidence_id follows the pattern {source_type}_{NNN} (e.g. quote_001).
    The LLM is instructed to cite these IDs in its response so every factual
    claim is traceable to a specific provider fetch.
    """

    evidence_id: str
    source_type: SourceType
    ticker: str | None = None
    provider: str
    fetched_at: datetime
    quality_tier: QualityTier
    payload: dict[str, Any] = Field(default_factory=dict)
    failure_reason: str | None = None


# ── Card schemas ──────────────────────────────────────────────────────────────
#
# Each card is the structured output the LLM must produce for the corresponding
# intent. Non-optional fields like bear_case / no_action_case are enforced by
# the schema — the LLM call fails validation (and falls back) if they're empty.


class RecommendationCard(BaseModel):
    """Structured output for intent == 'recommendation'.

    action is a typed enum to prevent soft/hedged language that evades
    accountability. bear_case and no_action_case are mandatory — omitting
    them is a Pydantic validation error, not a prompt violation.
    """

    action: Literal["buy", "hold", "sell", "reduce", "watch", "insufficient_data"]
    confidence_tier: ConfidenceTier
    rationale: str
    bear_case: str  # mandatory — why this thesis could be wrong
    no_action_case: str  # mandatory — why NOT acting is also valid
    key_risks: list[str] = Field(default_factory=list)
    horizon: str = ""  # e.g. "6–12 months"
    evidence_ids: list[str] = Field(default_factory=list)
    data_quality: str = ""


class PortfolioAnalysisCard(BaseModel):
    """Structured output for intent == 'portfolio_analysis'.

    No action field — analysis is purely descriptive. The LLM must NOT
    recommend buys/sells here unless the intent escalates to 'recommendation'.
    """

    summary: str
    key_metrics: dict[str, Any] = Field(default_factory=dict)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    concentration_flags: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class ComparisonCard(BaseModel):
    """Structured output for intent == 'comparison'."""

    tickers: list[str]
    metrics: dict[str, Any] = Field(default_factory=dict)
    summary: str
    risk_notes: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


# ── Wire format ───────────────────────────────────────────────────────────────


class FinalResponse(BaseModel):
    """The graph's output wire format — returned to the API layer.

    card_payload is None for data_request and generic intents.
    advisory_only is always True — this system never executes trades.
    """

    response_type: QueryIntent
    bubble_text: str
    card_payload: dict[str, Any] | None = None
    confidence_tier: ConfidenceTier = "low"
    evidence_ids: list[str] = Field(default_factory=list)
    advisory_only: bool = True
    graph_run_id: str


# ── Card registry ─────────────────────────────────────────────────────────────

CARD_SCHEMA: dict[str, type[BaseModel]] = {
    "recommendation": RecommendationCard,
    "portfolio_analysis": PortfolioAnalysisCard,
    "comparison": ComparisonCard,
}
