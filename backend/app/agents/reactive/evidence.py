from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from app.agents.reactive.schemas import EvidenceItem, QualityTier
from app.agents.reactive.state import ReactiveState
from app.market_data.provider import ProviderError, TickerNotFoundError, YFinanceProvider
from app.market_data.resolver import resolve_asset

# Singleton provider — same instance the rest of the app uses.
_provider = YFinanceProvider()


# ── Helpers ───────────────────────────────────────────────────────────────────


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _sequential_id(source_type: str, counter: dict[str, int]) -> str:
    """Generate a deterministic sequential evidence ID.

    IDs are scoped per source_type within a single graph run:
      quote_001, quote_002, hist_001, resolve_001, …

    Deterministic ordering means the LLM's cited IDs stay stable even if
    the caller re-runs with the same input.
    """
    counter[source_type] = counter.get(source_type, 0) + 1
    return f"{source_type}_{counter[source_type]:03d}"


def _quality_tier(data: dict[str, Any] | None, source_type: str) -> QualityTier:
    if data is None:
        return "unavailable"
    if source_type == "market_quote" and data.get("is_stale"):
        return "stale"
    return "fresh"


# ── Retrieval ─────────────────────────────────────────────────────────────────


def _fetch_market_data(tickers: list[str]) -> dict[str, Any]:
    """Fetch quote + historical + resolution for each ticker synchronously.

    Called via asyncio.to_thread in execute_retrieval to avoid blocking the
    event loop. Returns a dict keyed by ticker with sub-keys:
      quote        — MarketQuote dict or None
      historical   — HistoricalSummary dict or None
      resolution   — AssetResolution dict or None
      errors       — dict of source_type → error message for failed fetches
    """
    result: dict[str, Any] = {}

    for ticker in tickers:
        entry: dict[str, Any] = {
            "quote": None,
            "historical": None,
            "resolution": None,
            "errors": {},
        }

        # Quote
        try:
            quote = _provider.get_quote(ticker)
            entry["quote"] = quote.model_dump(mode="json")
        except TickerNotFoundError:
            entry["errors"]["quote"] = f"Ticker '{ticker}' not found on exchange."
        except ProviderError as exc:
            entry["errors"]["quote"] = f"Market data unavailable: {exc}"

        # Historical (6-month daily bars, summarised)
        try:
            hist = _provider.get_historical(ticker, period="6mo", interval="1d")
            if hist.bars:
                first = hist.bars[0]
                last = hist.bars[-1]
                pct_change = (
                    round((last.close - first.open) / first.open * 100, 2)
                    if first.open
                    else None
                )
                entry["historical"] = {
                    "ticker": ticker,
                    "period": "6mo",
                    "bars_count": len(hist.bars),
                    "from_date": str(first.date),
                    "to_date": str(last.date),
                    "open": first.open,
                    "latest_close": last.close,
                    "period_high": max(b.high for b in hist.bars),
                    "period_low": min(b.low for b in hist.bars),
                    "pct_change": pct_change,
                    "fetched_at": hist.fetched_at.isoformat(),
                }
        except (TickerNotFoundError, ProviderError) as exc:
            entry["errors"]["historical"] = str(exc)

        # Resolution
        try:
            resolution = resolve_asset(ticker)
            entry["resolution"] = resolution.model_dump(mode="json")
        except Exception as exc:
            entry["errors"]["resolution"] = str(exc)

        result[ticker] = entry

    return result


def execute_retrieval(state: ReactiveState) -> dict[str, Any]:
    """Node 2: fetch market data for all relevant tickers.

    Skipped for 'generic' intent (no tickers, no I/O).
    Calls YFinanceProvider directly — no LangChain tool overhead.
    All network calls run synchronously (yfinance is sync-only); this node
    is expected to be the only I/O-heavy node in the graph.
    """
    intent = state.get("intent", "generic")
    tickers = state.get("relevant_tickers", [])

    if intent == "generic" or not tickers:
        return {
            "market_data": {},
            "reasoning_trace": [{"node": "execute_retrieval", "skipped": True, "reason": intent}],
        }

    market_data = _fetch_market_data(tickers)

    return {
        "market_data": market_data,
        "reasoning_trace": [
            {
                "node": "execute_retrieval",
                "tickers": tickers,
                "fetched_count": len(market_data),
            }
        ],
    }


# ── Evidence packing ──────────────────────────────────────────────────────────


def build_evidence_pack(state: ReactiveState) -> dict[str, Any]:
    """Node 3: wrap fetched market data into EvidenceItem[] with stable IDs.

    Pure transform — no I/O, no network calls. Takes whatever is in
    state['market_data'] and produces a serialised list of EvidenceItems.

    ID counter resets per graph run so IDs are deterministic:
      quote_001 for the first ticker's quote, quote_002 for the second, etc.

    Skipped for 'generic' intent (market_data is empty).
    """
    intent = state.get("intent", "generic")
    market_data: dict[str, Any] = state.get("market_data", {})

    if intent == "generic" or not market_data:
        return {
            "evidence_pack": [],
            "reasoning_trace": [{"node": "build_evidence_pack", "skipped": True}],
        }

    counter: dict[str, int] = {}
    items: list[EvidenceItem] = []

    for ticker, entry in market_data.items():
        errors: dict[str, str] = entry.get("errors", {})

        # Quote evidence
        quote_data = entry.get("quote")
        quote_error = errors.get("quote")
        items.append(
            EvidenceItem(
                evidence_id=_sequential_id("quote", counter),
                source_type="market_quote",
                ticker=ticker,
                provider="yfinance",
                fetched_at=_utc_now(),
                quality_tier=_quality_tier(quote_data, "market_quote"),
                payload=quote_data or {},
                failure_reason=quote_error,
            )
        )

        # Historical evidence
        hist_data = entry.get("historical")
        hist_error = errors.get("historical")
        items.append(
            EvidenceItem(
                evidence_id=_sequential_id("hist", counter),
                source_type="historical",
                ticker=ticker,
                provider="yfinance",
                fetched_at=_utc_now(),
                quality_tier=_quality_tier(hist_data, "historical"),
                payload=hist_data or {},
                failure_reason=hist_error,
            )
        )

        # Resolution evidence (only include if resolved)
        resolution_data = entry.get("resolution")
        if resolution_data and resolution_data.get("resolved"):
            items.append(
                EvidenceItem(
                    evidence_id=_sequential_id("resolve", counter),
                    source_type="resolution",
                    ticker=ticker,
                    provider="static_mapping",
                    fetched_at=_utc_now(),
                    quality_tier="fresh",
                    payload=resolution_data,
                )
            )

    serialised = [item.model_dump(mode="json") for item in items]

    return {
        "evidence_pack": serialised,
        "reasoning_trace": [
            {
                "node": "build_evidence_pack",
                "evidence_count": len(items),
                "ids": [item.evidence_id for item in items],
            }
        ],
    }
