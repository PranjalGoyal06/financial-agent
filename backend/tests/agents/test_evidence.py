"""Unit tests for build_evidence_pack node.

Pure dict input — no network calls, no mocks needed.
Tests verify ID generation, quality_tier assignment, and edge cases.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.agents.reactive.evidence import build_evidence_pack
from app.agents.reactive.schemas import EvidenceItem

# ── Fixtures ──────────────────────────────────────────────────────────────────


def _make_quote(ticker: str, is_stale: bool = False) -> dict:
    return {
        "ticker": ticker,
        "exchange": "NSE",
        "price": 1430.25,
        "day_change": -12.5,
        "day_change_pct": -0.87,
        "volume": 3_500_000,
        "week52_high": 1750.0,
        "week52_low": 1200.0,
        "provider": "yfinance",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "fresh_until": datetime.now(timezone.utc).isoformat(),
        "is_stale": is_stale,
    }


def _make_hist(ticker: str) -> dict:
    return {
        "ticker": ticker,
        "period": "6mo",
        "bars_count": 120,
        "from_date": "2025-01-13",
        "to_date": "2025-07-13",
        "open": 1200.0,
        "latest_close": 1430.25,
        "period_high": 1750.0,
        "period_low": 1180.0,
        "pct_change": 19.19,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def _make_resolution(ticker: str) -> dict:
    return {
        "query": ticker,
        "resolved": True,
        "candidates": [
            {
                "canonical_ticker": f"{ticker}.NS",
                "exchange": "NSE",
                "name": ticker,
                "asset_class": "equity",
                "currency": "INR",
                "confidence": 0.95,
            }
        ],
    }


def _state(
    intent: str,
    market_data: dict,
) -> dict:
    return {
        "intent": intent,
        "market_data": market_data,
        "user_query": "test query",
        "session_id": "test-session",
        "graph_run_id": "test-run",
    }


# ── Tests ─────────────────────────────────────────────────────────────────────


class TestBuildEvidencePack:
    def test_single_ticker_ids(self):
        """One ticker with quote + historical should produce quote_001, hist_001."""
        state = _state(
            "data_request",
            {
                "INFY.NS": {
                    "quote": _make_quote("INFY.NS"),
                    "historical": _make_hist("INFY.NS"),
                    "resolution": None,
                    "errors": {},
                }
            },
        )
        result = build_evidence_pack(state)
        ids = [item["evidence_id"] for item in result["evidence_pack"]]
        assert "quote_001" in ids
        assert "hist_001" in ids

    def test_two_tickers_increment(self):
        """Two tickers should produce quote_001, quote_002 etc."""
        state = _state(
            "comparison",
            {
                "INFY.NS": {
                    "quote": _make_quote("INFY.NS"),
                    "historical": _make_hist("INFY.NS"),
                    "resolution": None,
                    "errors": {},
                },
                "TCS.NS": {
                    "quote": _make_quote("TCS.NS"),
                    "historical": _make_hist("TCS.NS"),
                    "resolution": None,
                    "errors": {},
                },
            },
        )
        result = build_evidence_pack(state)
        ids = [item["evidence_id"] for item in result["evidence_pack"]]
        assert "quote_001" in ids
        assert "quote_002" in ids
        assert "hist_001" in ids
        assert "hist_002" in ids

    def test_fresh_quality_tier(self):
        """Non-stale quote should have quality_tier='fresh'."""
        state = _state(
            "data_request",
            {
                "INFY.NS": {
                    "quote": _make_quote("INFY.NS", is_stale=False),
                    "historical": None,
                    "resolution": None,
                    "errors": {},
                }
            },
        )
        result = build_evidence_pack(state)
        quote_item = next(
            i for i in result["evidence_pack"] if i["evidence_id"] == "quote_001"
        )
        assert quote_item["quality_tier"] == "fresh"

    def test_stale_quality_tier(self):
        """Stale quote should have quality_tier='stale'."""
        state = _state(
            "data_request",
            {
                "INFY.NS": {
                    "quote": _make_quote("INFY.NS", is_stale=True),
                    "historical": None,
                    "resolution": None,
                    "errors": {},
                }
            },
        )
        result = build_evidence_pack(state)
        quote_item = next(
            i for i in result["evidence_pack"] if i["evidence_id"] == "quote_001"
        )
        assert quote_item["quality_tier"] == "stale"

    def test_missing_quote_unavailable(self):
        """None quote with an error message should produce quality_tier='unavailable'."""
        state = _state(
            "data_request",
            {
                "INFY.NS": {
                    "quote": None,
                    "historical": None,
                    "resolution": None,
                    "errors": {"quote": "Ticker 'INFY.NS' not found on exchange."},
                }
            },
        )
        result = build_evidence_pack(state)
        quote_item = next(
            i for i in result["evidence_pack"] if i["evidence_id"] == "quote_001"
        )
        assert quote_item["quality_tier"] == "unavailable"
        assert quote_item["failure_reason"] is not None

    def test_resolution_included_when_resolved(self):
        """A resolved resolution item should add a resolve_001 evidence item."""
        state = _state(
            "data_request",
            {
                "INFY.NS": {
                    "quote": _make_quote("INFY.NS"),
                    "historical": None,
                    "resolution": _make_resolution("INFY"),
                    "errors": {},
                }
            },
        )
        result = build_evidence_pack(state)
        ids = [item["evidence_id"] for item in result["evidence_pack"]]
        assert "resolve_001" in ids

    def test_resolution_excluded_when_not_resolved(self):
        """An unresolved resolution should not add any evidence item."""
        state = _state(
            "data_request",
            {
                "INFY.NS": {
                    "quote": _make_quote("INFY.NS"),
                    "historical": None,
                    "resolution": {"query": "INFY", "resolved": False, "candidates": []},
                    "errors": {},
                }
            },
        )
        result = build_evidence_pack(state)
        ids = [item["evidence_id"] for item in result["evidence_pack"]]
        assert not any(i.startswith("resolve_") for i in ids)

    def test_generic_intent_skipped(self):
        """Generic intent should return empty evidence pack without error."""
        state = _state("generic", {"INFY.NS": {"quote": _make_quote("INFY.NS"), "historical": None, "resolution": None, "errors": {}}})
        result = build_evidence_pack(state)
        assert result["evidence_pack"] == []
        assert result["reasoning_trace"][0]["skipped"] is True

    def test_empty_market_data_returns_empty(self):
        """Empty market_data dict should produce empty evidence pack."""
        state = _state("data_request", {})
        result = build_evidence_pack(state)
        assert result["evidence_pack"] == []

    def test_evidence_items_are_valid_pydantic(self):
        """All produced items should deserialise as valid EvidenceItem models."""
        state = _state(
            "recommendation",
            {
                "INFY.NS": {
                    "quote": _make_quote("INFY.NS"),
                    "historical": _make_hist("INFY.NS"),
                    "resolution": _make_resolution("INFY"),
                    "errors": {},
                }
            },
        )
        result = build_evidence_pack(state)
        for item_dict in result["evidence_pack"]:
            item = EvidenceItem.model_validate(item_dict)
            assert item.evidence_id != ""
