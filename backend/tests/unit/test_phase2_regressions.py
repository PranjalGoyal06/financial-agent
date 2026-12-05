"""Regression tests for the silent-wrong-answer bugs fixed in Phase 2."""
from __future__ import annotations

import asyncio
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from app.market_data.schemas import HistoricalBar
from app.research.graph import build_research_graph
from app.research.nodes import synthesis, triage


def _bars(n: int, drift: float) -> list[HistoricalBar]:
    out, price = [], 100.0
    for i in range(n):
        price *= 1 + drift * (1 if i % 3 else -1)
        out.append(HistoricalBar(date=date(2026, 1, 1) + timedelta(days=i), open=price, high=price, low=price, close=price, volume=0))
    return out


def test_correlation_bars_are_dated_and_produce_a_matrix(monkeypatch):
    fake = MagicMock()
    fake.get_historical.side_effect = lambda t, *_: SimpleNamespace(bars=_bars(40, 0.01 if t == "A" else 0.02))
    monkeypatch.setattr(synthesis, "YFinanceProvider", lambda: fake)
    bars = asyncio.run(synthesis._fetch_correlation_bars(["A", "B"]))
    matrix = synthesis.compute_correlation_matrix(bars)
    assert matrix["A"]["B"] is not None  # was always empty when given bare floats


def test_triage_plans_follow_ups_only_for_insufficient_evidence(monkeypatch):
    scores = {"GOOD": True, "THIN": False}
    monkeypatch.setattr(
        triage, "compute_evidence_sufficiency_score",
        lambda pack: SimpleNamespace(score=1, is_sufficient=scores[pack.ticker], item_count=1),
    )
    gen = AsyncMock(return_value=["q1"])
    monkeypatch.setattr(triage, "_generate_follow_up", gen)
    monkeypatch.setattr(triage, "get_run_logger", lambda _: MagicMock())
    pack = lambda t: SimpleNamespace(ticker=t, items=[])  # noqa: E731
    out = asyncio.run(triage.evidence_triage({"run_id": "t", "ticker_evidence": {"GOOD": pack("GOOD"), "THIN": pack("THIN")}}))
    assert out["follow_up_queries"] == {"THIN": ["q1"]}


def test_fallback_top_picks_reads_dict_recs_and_orders_by_confidence():
    recs = {
        "A": {"recommendation": "buy", "confidence_score": 60},
        "B": {"recommendation": "hold", "confidence_score": 90},
        "C": {"recommendation": "add", "confidence_score": 80},
    }
    assert synthesis._fallback_top_picks(recs) == ["C", "A"]


def test_spillover_discovery_runs_after_macro_and_sector_synthesis():
    graph = build_research_graph()
    edges = {(a, b) for a, b in graph.edges}
    assert ("sector_synthesis", "discover_screen") in edges
    assert ("collect_macro_sector", "macro_synthesis") in edges


def test_recommend_prompt_contains_the_live_price(monkeypatch):
    from app.recommend import nodes

    captured = {}

    class FakeModel:
        async def ainvoke(self, prompt):
            captured["prompt"] = prompt
            raise RuntimeError("stop after prompt")

    monkeypatch.setattr(nodes, "structured_for_role", lambda *a, **k: FakeModel())
    state = {
        "ticker": "INFY",
        "market_data": {"quote": {"price": 1171.3, "day_change_pct": 1.69, "week52_high": 1900.0, "week52_low": 1100.0}},
        "prior_research": None,
        "messages": [],
    }
    asyncio.run(nodes.generate_card_node(state, {"configurable": {}}))
    assert "Current Price: 1171.3" in captured["prompt"]
    assert "52w High: 1900.0" in captured["prompt"]


# ── Citation enforcement ───────────────────────────────────────────────────────

from datetime import datetime, timezone  # noqa: E402

from app.evidence.schemas import EvidenceItem, EvidencePack  # noqa: E402
from app.research import citations  # noqa: E402
from pydantic import BaseModel  # noqa: E402


class _Note(BaseModel):
    analysis_markdown: str


def _pack():
    now = datetime.now(timezone.utc)
    return EvidencePack(
        pack_id="p", target="T", created_at=now,
        items=[EvidenceItem(id="news_1", type="news", source="tavily", fetched_at=now, freshness="same_day", summary="s")],
    )


def _with_repair(monkeypatch, repaired):
    from langchain_core.runnables import RunnableLambda

    monkeypatch.setattr(citations, "structured_for_role", lambda *a, **k: RunnableLambda(lambda _: repaired))


def test_valid_citations_pass_without_repair(monkeypatch):
    _with_repair(monkeypatch, None)
    note, bad = asyncio.run(citations.enforce_citations(_Note(analysis_markdown="ok [news_1]"), _pack(), lambda n: n.analysis_markdown))
    assert bad == [] and note.analysis_markdown == "ok [news_1]"


def test_invalid_citation_is_repaired_once(monkeypatch):
    _with_repair(monkeypatch, _Note(analysis_markdown="fixed [news_1]"))
    note, bad = asyncio.run(citations.enforce_citations(_Note(analysis_markdown="x [fake_9]"), _pack(), lambda n: n.analysis_markdown))
    assert bad == [] and note.analysis_markdown == "fixed [news_1]"


def test_unrepairable_citation_is_reported(monkeypatch):
    _with_repair(monkeypatch, _Note(analysis_markdown="still [fake_9]"))
    _, bad = asyncio.run(citations.enforce_citations(_Note(analysis_markdown="x [fake_9]"), _pack(), lambda n: n.analysis_markdown))
    assert bad == ["fake_9"]


def test_each_metric_is_its_own_citable_item():
    from app.research.nodes.collection import metric_evidence_items

    items = metric_evidence_items("INFY.NS", {"total_return": 0.1, "volatility_annualized": 0.25, "sharpe_ratio": None}, datetime.now(timezone.utc))
    assert [i.id for i in items] == ["comp_infy_ns_total_return", "comp_infy_ns_volatility_annualized"]
    assert items[0].summary == "Total return over the period: +10.00%"


def test_fullwidth_bracket_citations_are_validated():
    from app.evidence.lib import validate_citations

    result = validate_citations("claim 【news_1】 and 【made_up】", _pack())
    assert result.valid_citations == ["news_1"] and result.invalid_citations == ["made_up"]
