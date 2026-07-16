"""Unit tests for classify_intent node.

Pure string logic — no mocks, no network, no Groq API key required.
All tests exercise the heuristic path only so they run in CI with zero env setup.
"""
from __future__ import annotations

import pytest

from app.agents.reactive.classify import classify_intent, _heuristic_intent, _extract_tickers


# ── Heuristic tests ───────────────────────────────────────────────────────────


class TestHeuristicIntent:
    def test_recommendation_should_i_buy(self):
        assert _heuristic_intent("Should I buy INFY?") == "recommendation"

    def test_recommendation_sell(self):
        assert _heuristic_intent("Should I sell my Tesla position?") == "recommendation"

    def test_recommendation_invest(self):
        assert _heuristic_intent("Where should I invest ₹5 lakh?") == "recommendation"

    def test_comparison_vs(self):
        assert _heuristic_intent("Compare INFY vs TCS") == "comparison"

    def test_comparison_versus(self):
        assert _heuristic_intent("INFY versus WIPRO — which is better?") == "comparison"

    def test_portfolio_analysis_analyze_my(self):
        assert _heuristic_intent("Analyze my portfolio") == "portfolio_analysis"

    def test_portfolio_analysis_risk(self):
        assert _heuristic_intent("Explain my risk exposure") == "portfolio_analysis"

    def test_portfolio_analysis_allocation(self):
        assert _heuristic_intent("What's wrong with my allocation?") == "portfolio_analysis"

    def test_data_request_price(self):
        assert _heuristic_intent("What's the price of Infosys?") == "data_request"

    def test_data_request_how_am_i_doing(self):
        assert _heuristic_intent("How am I doing?") == "data_request"

    def test_data_request_performance(self):
        assert _heuristic_intent("Show today's performance") == "data_request"

    def test_generic_no_match(self):
        assert _heuristic_intent("What is a PE ratio?") is None

    def test_generic_greeting(self):
        assert _heuristic_intent("Hi there") is None

    def test_generic_concept(self):
        assert _heuristic_intent("Explain diversification") is None


# ── Ticker extraction tests ───────────────────────────────────────────────────


class TestExtractTickers:
    def test_single_ticker(self):
        tickers = _extract_tickers("Should I buy INFY?")
        assert "INFY" in tickers

    def test_two_tickers(self):
        tickers = _extract_tickers("Compare INFY vs TCS")
        assert "INFY" in tickers
        assert "TCS" in tickers

    def test_stopword_filtered(self):
        tickers = _extract_tickers("Should I buy or sell?")
        # BUY, SELL, OR are stopwords
        assert tickers == []

    def test_with_ns_suffix_stripped(self):
        # INFY.NS — the suffix is stripped, INFY is the token
        tickers = _extract_tickers("What is INFY.NS trading at?")
        assert "INFY" in tickers

    def test_deduplicated(self):
        tickers = _extract_tickers("INFY vs INFY performance")
        assert tickers.count("INFY") == 1


# ── classify_intent node tests ────────────────────────────────────────────────


class TestClassifyIntentNode:
    def _run(self, query: str, portfolio_context: str = "") -> dict:
        return classify_intent({
            "user_query": query,
            "portfolio_context": portfolio_context,
            "session_id": "test",
        })

    def test_recommendation_intent(self):
        result = self._run("Should I buy INFY?")
        assert result["intent"] == "recommendation"
        assert "INFY" in result["relevant_tickers"]

    def test_portfolio_analysis_intent(self):
        result = self._run("Analyze my portfolio")
        assert result["intent"] == "portfolio_analysis"
        assert result["relevant_tickers"] == []

    def test_comparison_tickers_extracted(self):
        result = self._run("Compare INFY vs TCS")
        assert result["intent"] == "comparison"
        assert "INFY" in result["relevant_tickers"]
        assert "TCS" in result["relevant_tickers"]

    def test_data_request_explicit_ticker(self):
        result = self._run("What's the price of WIPRO?")
        assert result["intent"] == "data_request"
        assert "WIPRO" in result["relevant_tickers"]

    def test_data_request_portfolio_fallback(self):
        """'How am I doing?' with no ticker should pull tickers from portfolio."""
        portfolio = (
            "| Ticker | Exchange |\n"
            "|---|---|\n"
            "| INFY.NS | NSE |\n"
            "| TCS.NS | NSE |\n"
        )
        result = self._run("How am I doing?", portfolio_context=portfolio)
        assert result["intent"] == "data_request"
        assert "INFY.NS" in result["relevant_tickers"]
        assert "TCS.NS" in result["relevant_tickers"]

    def test_generic_no_tickers(self):
        result = self._run("What is a PE ratio?")
        assert result["intent"] == "generic"
        assert result["relevant_tickers"] == []

    def test_generic_greeting(self):
        result = self._run("Hi")
        assert result["intent"] == "generic"
        assert result["relevant_tickers"] == []

    def test_reasoning_trace_present(self):
        result = self._run("Should I buy INFY?")
        trace = result["reasoning_trace"]
        assert len(trace) == 1
        assert trace[0]["node"] == "classify_intent"
        assert trace[0]["heuristic_matched"] is True
