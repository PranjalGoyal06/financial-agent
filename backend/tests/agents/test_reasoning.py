"""Unit tests for final_reasoning node.

All Groq calls are mocked — no API key or network needed.
Tests verify per-intent routing, structured output contract, and fallback behaviour.
"""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from app.agents.reactive.reasoning import final_reasoning
from app.agents.reactive.schemas import (
    ComparisonCard,
    PortfolioAnalysisCard,
    RecommendationCard,
)

# ── Helpers ───────────────────────────────────────────────────────────────────


def _evidence_pack(ticker: str = "INFY.NS") -> list[dict]:
    return [
        {
            "evidence_id": "quote_001",
            "source_type": "market_quote",
            "ticker": ticker,
            "provider": "yfinance",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "quality_tier": "fresh",
            "payload": {"price": 1430.25},
            "failure_reason": None,
        }
    ]


def _base_state(intent: str, tickers: list[str] | None = None) -> dict:
    return {
        "intent": intent,
        "user_query": "test query",
        "portfolio_context": "No portfolio data available.",
        "graph_run_id": "test-run-001",
        "session_id": "test-session",
        "evidence_pack": _evidence_pack() if intent != "generic" else [],
        "relevant_tickers": tickers or ["INFY.NS"],
    }


def _mock_rec_card() -> RecommendationCard:
    return RecommendationCard(
        action="hold",
        confidence_tier="medium",
        rationale="Based on evidence, hold for now.",
        bear_case="Price could decline if market conditions worsen.",
        no_action_case="Doing nothing preserves current exposure without new risk.",
        key_risks=["Market volatility", "Sector rotation"],
        horizon="6–12 months",
        evidence_ids=["quote_001"],
        data_quality="good",
    )


def _mock_analysis_card() -> PortfolioAnalysisCard:
    return PortfolioAnalysisCard(
        summary="Portfolio is moderately concentrated.",
        key_metrics={"holding_count": 3, "top_sector": "IT"},
        strengths=["Diversified across sectors"],
        weaknesses=["High single-stock concentration in INFY"],
        concentration_flags=["INFY.NS > 40% of portfolio"],
        evidence_ids=["quote_001"],
    )


def _mock_comparison_card() -> ComparisonCard:
    return ComparisonCard(
        tickers=["INFY.NS", "TCS.NS"],
        metrics={"INFY.NS": {"price": 1430.25}, "TCS.NS": {"price": 3200.0}},
        summary="TCS trades at a premium but has stronger FCF.",
        risk_notes=["Both highly correlated with IT sector"],
        evidence_ids=["quote_001"],
    )


# ── Recommendation intent ─────────────────────────────────────────────────────


class TestRecommendationIntent:
    @patch("app.agents.reactive.reasoning._call_groq_structured")
    def test_recommendation_card_in_response(self, mock_groq):
        mock_groq.return_value = _mock_rec_card()
        result = final_reasoning(_base_state("recommendation"))

        final = result["final_response"]
        assert final["response_type"] == "recommendation"
        assert final["card_payload"]["bear_case"] != ""
        assert final["card_payload"]["no_action_case"] != ""
        assert final["card_payload"]["action"] == "hold"

    @patch("app.agents.reactive.reasoning._call_groq_structured")
    def test_recommendation_evidence_ids_propagated(self, mock_groq):
        mock_groq.return_value = _mock_rec_card()
        result = final_reasoning(_base_state("recommendation"))
        assert "quote_001" in result["final_response"]["evidence_ids"]

    @patch("app.agents.reactive.reasoning._call_groq_structured")
    def test_recommendation_fallback_on_groq_failure(self, mock_groq):
        """If Groq returns None, fallback card should be used — no crash."""
        mock_groq.return_value = None
        result = final_reasoning(_base_state("recommendation"))

        final = result["final_response"]
        assert final["card_payload"]["action"] == "insufficient_data"
        assert final["card_payload"]["bear_case"] != ""
        assert final["card_payload"]["no_action_case"] != ""

    @patch("app.agents.reactive.reasoning._call_groq_structured")
    def test_recommendation_fallback_on_exception(self, mock_groq):
        """If Groq raises, fallback card should be used — no crash."""
        mock_groq.side_effect = RuntimeError("API timeout")
        result = final_reasoning(_base_state("recommendation"))
        assert result["final_response"]["card_payload"]["action"] == "insufficient_data"


# ── Portfolio analysis intent ─────────────────────────────────────────────────


class TestPortfolioAnalysisIntent:
    @patch("app.agents.reactive.reasoning._call_groq_structured")
    def test_analysis_card_no_action_field(self, mock_groq):
        """PortfolioAnalysisCard must NOT have an action field."""
        mock_groq.return_value = _mock_analysis_card()
        result = final_reasoning(_base_state("portfolio_analysis"))
        card = result["final_response"]["card_payload"]
        assert "action" not in card
        assert card["summary"] != ""

    @patch("app.agents.reactive.reasoning._call_groq_structured")
    def test_analysis_fallback_on_none(self, mock_groq):
        mock_groq.return_value = None
        result = final_reasoning(_base_state("portfolio_analysis"))
        assert result["final_response"]["card_payload"] is not None
        assert "summary" in result["final_response"]["card_payload"]


# ── Comparison intent ─────────────────────────────────────────────────────────


class TestComparisonIntent:
    @patch("app.agents.reactive.reasoning._call_groq_structured")
    def test_comparison_tickers_in_card(self, mock_groq):
        mock_groq.return_value = _mock_comparison_card()
        state = _base_state("comparison", tickers=["INFY.NS", "TCS.NS"])
        result = final_reasoning(state)
        card = result["final_response"]["card_payload"]
        assert "INFY.NS" in card["tickers"]
        assert "TCS.NS" in card["tickers"]

    @patch("app.agents.reactive.reasoning._call_groq_structured")
    def test_comparison_fallback_uses_state_tickers(self, mock_groq):
        """Fallback card should use relevant_tickers from state."""
        mock_groq.return_value = None
        state = _base_state("comparison", tickers=["INFY.NS", "TCS.NS"])
        result = final_reasoning(state)
        card = result["final_response"]["card_payload"]
        assert "INFY.NS" in card["tickers"]


# ── Data request intent ───────────────────────────────────────────────────────


class TestDataRequestIntent:
    @patch("app.agents.reactive.reasoning._call_groq_text")
    def test_data_request_no_card(self, mock_groq_text):
        mock_groq_text.return_value = "INFY.NS is trading at ₹1430.25 as of 2 min ago [quote_001]."
        result = final_reasoning(_base_state("data_request"))
        final = result["final_response"]
        assert final["card_payload"] is None
        assert final["bubble_text"] != ""
        assert final["response_type"] == "data_request"

    @patch("app.agents.reactive.reasoning._call_groq_text")
    def test_data_request_evidence_ids_in_response(self, mock_groq_text):
        mock_groq_text.return_value = "INFY.NS: ₹1430.25"
        result = final_reasoning(_base_state("data_request"))
        assert "quote_001" in result["final_response"]["evidence_ids"]

    @patch("app.agents.reactive.reasoning._call_groq_text")
    def test_data_request_fallback_on_none(self, mock_groq_text):
        """None from Groq should use hardcoded fallback text — no crash."""
        mock_groq_text.return_value = None
        result = final_reasoning(_base_state("data_request"))
        assert result["final_response"]["bubble_text"] != ""


# ── Generic intent ────────────────────────────────────────────────────────────


class TestGenericIntent:
    @patch("app.agents.reactive.reasoning._call_groq_text")
    def test_generic_no_card_no_evidence(self, mock_groq_text):
        mock_groq_text.return_value = "A PE ratio measures price relative to earnings."
        result = final_reasoning(_base_state("generic"))
        final = result["final_response"]
        assert final["card_payload"] is None
        assert final["evidence_ids"] == []
        assert final["response_type"] == "generic"

    @patch("app.agents.reactive.reasoning._call_groq_text")
    def test_generic_fallback_on_none(self, mock_groq_text):
        mock_groq_text.return_value = None
        result = final_reasoning(_base_state("generic"))
        assert result["final_response"]["bubble_text"] != ""


# ── Reasoning trace ───────────────────────────────────────────────────────────


class TestReasoningTrace:
    @patch("app.agents.reactive.reasoning._call_groq_structured")
    def test_trace_contains_node_name(self, mock_groq):
        mock_groq.return_value = _mock_rec_card()
        result = final_reasoning(_base_state("recommendation"))
        trace = result["reasoning_trace"]
        assert len(trace) == 1
        assert trace[0]["node"] == "final_reasoning"
        assert trace[0]["intent"] == "recommendation"
        assert trace[0]["used_structured_output"] is True

    @patch("app.agents.reactive.reasoning._call_groq_text")
    def test_trace_generic_not_structured(self, mock_groq_text):
        mock_groq_text.return_value = "answer"
        result = final_reasoning(_base_state("generic"))
        assert result["reasoning_trace"][0]["used_structured_output"] is False


# ── Advisory only ─────────────────────────────────────────────────────────────


class TestAdvisoryOnly:
    @patch("app.agents.reactive.reasoning._call_groq_structured")
    def test_advisory_only_always_true(self, mock_groq):
        mock_groq.return_value = _mock_rec_card()
        result = final_reasoning(_base_state("recommendation"))
        assert result["final_response"]["advisory_only"] is True
