from __future__ import annotations

import os
import re
from typing import Any

from app.config import settings
from app.agents.reactive.schemas import IntentPlan, QueryIntent
from app.agents.reactive.state import ReactiveState
from app.llm.provider import get_structured_model

# ── Regex patterns (heuristic-first pass) ────────────────────────────────────
#
# Order matters: more specific patterns are checked before broader ones.
# Each pattern maps to an intent. First match wins.

_INTENT_PATTERNS: list[tuple[re.Pattern[str], QueryIntent]] = [
    (
        re.compile(
            r"\bshould\s+i\b|\brecommend\b|\bwhere\s+(?:should|to)\s+invest\b"
            r"|\bbuy\b|\bsell\b|\bhold\b|\breduce\b|\binvest\b",
            re.IGNORECASE,
        ),
        "recommendation",
    ),
    (
        re.compile(
            r"\bcompare\b|\bvs\.?\b|\bversus\b|\bwhich\s+is\s+better\b",
            re.IGNORECASE,
        ),
        "comparison",
    ),
    (
        re.compile(
            r"\banalyze\s+my\b|\banalyse\s+my\b|\bmy\s+portfolio\b"
            r"|\bwhat.s\s+wrong\b|\bmy\s+risk\b|\bmy\s+allocation\b"
            r"|\bhow\s+diversified\b|\bconcentration\b",
            re.IGNORECASE,
        ),
        "portfolio_analysis",
    ),
    (
        re.compile(
            r"\bprice\s+of\b|\bcurrent\s+price\b|\bquote\b|\btrading\s+at\b"
            r"|\bhow\s+am\s+i\s+doing\b|\btoday.s\s+performance\b"
            r"|\bshow\s+(?:my\s+)?performance\b|\bmy\s+(?:portfolio\s+)?(?:value|performance)\b",
            re.IGNORECASE,
        ),
        "data_request",
    ),
]

# Ticker-like tokens: 1–15 uppercase letters, optionally followed by .NS or .BO
_TICKER_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,14})(?:\.(?:NS|BO))?\b")

# Words that look like tickers but aren't
_TICKER_STOPWORDS = {
    "SHOULD", "ADD", "BUY", "SELL", "HOLD", "ETF", "USD", "INR",
    "NSE", "BSE", "AI", "VS", "PE", "MY", "ME", "AM", "IS", "IT",
    "IN", "OF", "OR", "AT", "TO", "A", "I",
    # Common words that pass the ticker regex but aren't tickers
    "ANALYZE", "ANALYSE", "PORTFOLIO", "EXPLAIN", "REVIEW",
    "COMPARE", "SHOW", "HOW", "DOING", "WHAT", "WHEN", "WHERE",
    "WHY", "THIS", "THAT", "THE", "AND", "BUT", "FOR", "GET",
    "CAN", "DO", "WOULD", "COULD", "TELL", "HELP", "GIVE",
    "TODAY", "WEEK", "MONTH", "YEAR", "NOW", "THEN", "ANY",
    "ALL", "NEW", "TOP", "ETF", "SIP", "NAV", "IPO", "FD",
}


def _extract_tickers(query: str) -> list[str]:
    """Extract candidate ticker symbols from a query string.

    Strips stopwords and deduplicates. Does not validate against an exchange —
    downstream execute_retrieval resolves and validates.
    """
    seen: set[str] = set()
    result: list[str] = []
    for match in _TICKER_RE.finditer(query.upper()):
        token = match.group(1)
        if token not in _TICKER_STOPWORDS and token not in seen:
            seen.add(token)
            result.append(token)
    return result


def _heuristic_intent(query: str) -> QueryIntent | None:
    """Return intent if exactly one pattern matches; None if ambiguous/none."""
    matches: list[QueryIntent] = []
    for pattern, intent in _INTENT_PATTERNS:
        if pattern.search(query):
            matches.append(intent)
            break  # first-match wins — patterns are ordered by specificity
    return matches[0] if matches else None


def _llm_classify(query: str) -> IntentPlan | None:
    """Classify an ambiguous query using structured LLM output.

    Returns None if the call fails or LLM is not configured.
    """
    try:
        structured = get_structured_model(IntentPlan, temperature=0)
        system = (
            "You are a query intent classifier for an Indian equity portfolio advisor. "
            "Classify the user query into exactly one intent:\n"
            "  - recommendation: user wants advice on what to do (buy/sell/hold)\n"
            "  - portfolio_analysis: user wants to understand their own portfolio\n"
            "  - comparison: user wants to compare two or more assets\n"
            "  - data_request: user wants a specific price/data point or current portfolio status\n"
            "  - generic: everything else (concepts, greetings, general questions)\n\n"
            "Also extract any ticker symbols explicitly mentioned in the query "
            "(without exchange suffixes). If none, return an empty list."
        )
        result = structured.invoke([("system", system), ("human", query)])
        return result if isinstance(result, IntentPlan) else None
    except Exception:
        return None


def _tickers_from_portfolio(portfolio_context: str) -> list[str]:
    """Extract held tickers from the portfolio markdown table in state.

    Used for data_request when no explicit ticker is in the query —
    e.g. "How am I doing?" implies all held positions.
    """
    tickers: list[str] = []
    seen: set[str] = set()
    for match in re.finditer(r"\b([A-Z][A-Z0-9]{1,14}\.(?:NS|BO))\b", portfolio_context):
        ticker = match.group(1)
        if ticker not in seen:
            seen.add(ticker)
            tickers.append(ticker)
    return tickers


# ── Node ──────────────────────────────────────────────────────────────────────


def classify_intent(state: ReactiveState) -> dict[str, Any]:
    """Node 1: classify user intent and extract relevant tickers.

    Strategy:
      1. Heuristic regex pass — fast, zero cost, handles ~90% of queries.
      2. If ambiguous, fall back to a single ChatGroq structured call.
      3. If that also fails, default to 'generic'.

    For data_request with no explicit tickers, relevant_tickers is populated
    from the user's portfolio holdings so "How am I doing?" fetches all positions.
    """
    query = state.get("user_query", "")
    portfolio_context = state.get("portfolio_context", "")

    # Step 1: heuristic
    intent = _heuristic_intent(query)
    tickers = _extract_tickers(query)

    # Step 2: LLM fallback if heuristic didn't match
    if intent is None:
        plan = _llm_classify(query)
        if plan is not None:
            intent = plan.intent
            if plan.relevant_tickers:
                tickers = plan.relevant_tickers
        else:
            intent = "generic"

    # Step 3: for data_request with no explicit tickers, use portfolio holdings
    if intent == "data_request" and not tickers:
        tickers = _tickers_from_portfolio(portfolio_context)

    # portfolio_analysis never needs tickers extracted from the query —
    # it operates on held positions which are in portfolio_context
    if intent == "portfolio_analysis":
        tickers = []

    # generic never needs tickers
    if intent == "generic":
        tickers = []

    return {
        "intent": intent,
        "relevant_tickers": tickers,
        "reasoning_trace": [
            {
                "node": "classify_intent",
                "intent": intent,
                "relevant_tickers": tickers,
                "heuristic_matched": _heuristic_intent(query) is not None,
            }
        ],
    }
