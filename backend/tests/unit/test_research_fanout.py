from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import pytest
from app.research.budget import (
    BudgetCallback,
    BudgetExceededError,
    current_budget,
    research_budget,
)
from app.research.nodes import ticker as ticker_node
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langgraph.types import Send


def test_budget_counts_calls_and_stops_at_the_cap():
    with research_budget(max_llm_calls=2, max_minutes=10) as budget:
        model = FakeListChatModel(responses=["a", "b", "c"])
        config = {"callbacks": [BudgetCallback(budget)]}
        model.invoke("x", config)
        model.invoke("y", config)
        with pytest.raises(BudgetExceededError):
            model.invoke("z", config)
        assert budget.usage()["llm_calls"] == 2
    assert current_budget() is None


def test_budget_time_limit():
    with research_budget(max_llm_calls=100, max_minutes=0) as budget:
        assert "time budget" in (budget.exhausted_reason() or "")


def test_fan_out_sends_one_task_per_ticker():
    sends = ticker_node.fan_out_tickers({"run_id": "r", "tickers": ["A.NS", "B.NS"], "sector_synthesis": {}})
    assert [s.arg["ticker"] for s in sends] == ["A.NS", "B.NS"]
    assert all(isinstance(s, Send) and s.node == "research_ticker" for s in sends)


def test_fan_out_with_no_tickers_goes_straight_on():
    assert ticker_node.fan_out_tickers({"tickers": []}) == ticker_node.AFTER_TICKERS


def test_research_ticker_skips_when_budget_is_spent(monkeypatch):
    monkeypatch.setattr(ticker_node, "get_run_logger", lambda _: MagicMock())
    with research_budget(max_llm_calls=0, max_minutes=10):
        out = asyncio.run(ticker_node.research_ticker({"ticker": "A.NS", "run_id": "r"}))
    assert "budget exhausted" in out["errors"][0]
    assert "ticker_synthesis" not in out
