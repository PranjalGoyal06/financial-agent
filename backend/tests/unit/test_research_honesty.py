"""Regression tests: model-written text never becomes evidence, verdicts carry no
invented numbers, discovery grades only against fetched evidence, and the
downside of every thesis is persisted."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.briefing import service as briefing
from app.evidence.schemas import EvidenceItem, EvidencePack
from app.research import citations, store
from app.research.nodes import discovery, persist, synthesis
from app.research.nodes.discovery import CandidateGrading
from app.research.schemas import (
    CioDelta,
    MacroSynthesis,
    PortfolioSynthesis,
    TickerSynthesis,
)
from langchain_core.runnables import RunnableLambda
from pydantic import ValidationError

NOW = datetime.now(timezone.utc)


def _news(item_id: str, summary: str) -> EvidenceItem:
    return EvidenceItem(
        id=item_id, type="news", source="tavily", url=f"https://example.com/{item_id}",
        fetched_at=NOW, freshness="same_day", summary=summary,
    )


class _CapturingModel:
    def __init__(self, result):
        self.result = result
        self.calls: list = []

    async def ainvoke(self, messages, *args, **kwargs):
        self.calls.append(messages)
        return self.result


# ── Evidence provenance ─────────────────────────────────────────────────────


def test_evidence_items_cannot_claim_model_written_provenance():
    with pytest.raises(ValidationError):
        EvidenceItem(
            id="reconciliation_drift_reports", type="computed_metric", source="reconciliation_node",
            fetched_at=NOW, freshness="same_day", summary="{}",
        )


def test_portfolio_pack_holds_no_model_written_text(monkeypatch):
    drift = "MODEL WROTE THIS: thesis softened since last run"
    model = _CapturingModel(PortfolioSynthesis(
        allocation_adjustments=["Trim cyclicals [news_macro1]."],
        top_picks=[], risk_aggregates="", analysis_markdown="Rates rising [news_macro1].",
    ))
    monkeypatch.setattr(synthesis, "structured_for_role", lambda *a, **k: model)
    monkeypatch.setattr(synthesis, "get_run_logger", lambda _: MagicMock())
    state = {
        "run_id": "run_test",
        "macro_synthesis": MacroSynthesis(outlook="neutral", key_drivers=["Rates [news_macro1]"], analysis_markdown="x"),
        "macro_evidence": EvidencePack(
            pack_id="m", target="macro", created_at=NOW,
            items=[_news("news_macro1", "RBI holds rates"), _news("news_macro2", "CPI eases"), _news("news_macro3", "x")],
        ),
        "drift_reports": {"TCS.NS": drift},
        "ticker_synthesis": {},
    }

    out = asyncio.run(synthesis.portfolio_synthesis_node(state))

    pack = out["portfolio_evidence"]
    ids = {item.id for item in pack.items}
    assert "reconciliation_drift_reports" not in ids
    assert "macro_portfolio_context" not in ids
    assert {"news_macro1", "news_macro2"} <= ids
    assert all(drift not in item.summary for item in pack.items)
    # Macro items keep their real provenance rather than being relabelled.
    assert all(item.source == "tavily" for item in pack.items if item.id.startswith("news_"))
    # The drift report still reaches the model, but only as labelled context.
    prompt = model.calls[0][1]["content"]
    assert drift in prompt
    assert "not evidence" in prompt
    assert out["portfolio_synthesis"].analysis_markdown == "Rates rising [news_macro1]."


def test_portfolio_synthesis_cannot_cite_the_drift_report(monkeypatch):
    model = _CapturingModel(PortfolioSynthesis(
        allocation_adjustments=[], top_picks=[], risk_aggregates="",
        analysis_markdown="Thesis drifted [reconciliation_drift_reports].",
    ))
    monkeypatch.setattr(synthesis, "structured_for_role", lambda *a, **k: model)
    monkeypatch.setattr(synthesis, "get_run_logger", lambda _: MagicMock())
    monkeypatch.setattr(citations, "structured_for_role", MagicMock(side_effect=RuntimeError("no repair")))
    state = {"run_id": "run_test", "drift_reports": {"TCS.NS": "softened"}, "ticker_synthesis": {}}

    out = asyncio.run(synthesis.portfolio_synthesis_node(state))

    assert "Fallback" in out["portfolio_synthesis"].analysis_markdown
    assert out["errors"]


# ── Target price ────────────────────────────────────────────────────────────


def test_model_schemas_have_no_target_price():
    assert "target_price" not in TickerSynthesis.model_fields
    assert "target_price" not in CioDelta.model_fields
    # A model that volunteers one anyway has it dropped, not stored.
    delta = CioDelta.model_validate({
        "recommendation": "buy", "confidence_score": 70, "target_price": 5000, "what_changed_and_why": "x",
    })
    assert not hasattr(delta, "target_price")


# ── Discovery grading ───────────────────────────────────────────────────────


def _discovery_state(monkeypatch, news: dict[str, list[EvidenceItem]], reasoning: dict[str, str]):
    graded: list[str] = []

    async def fake_search(query, max_results=5, **_):
        return news.get(query.split()[0], [])

    async def fake_grade(prompt_value):
        ticker = prompt_value.to_string().split("Ticker: ")[1].split()[0]
        graded.append(ticker)
        return CandidateGrading(score=9, reasoning=reasoning[ticker])

    monkeypatch.setattr(discovery, "search_tavily", fake_search)
    monkeypatch.setattr(discovery, "structured_for_role", lambda *a, **k: RunnableLambda(fake_grade))
    monkeypatch.setattr(discovery, "get_run_logger", lambda _: MagicMock())
    monkeypatch.setattr(discovery, "_run_local_screener", lambda _: [
        {"ticker": t, "vector": "screener", "reason": "Screener: 1-day move of 5.00%", "metric": 0.05}
        for t in ("NOEV.NS", "CITED.NS", "MADEUP.NS", "BARE.NS")
    ])
    monkeypatch.setattr(discovery, "_extract_spillover", AsyncMock(return_value=[]))
    return graded


def test_discovery_grades_only_candidates_with_fetched_evidence(monkeypatch):
    news = {
        "CITED": [_news("news_cited1", "Order win")],
        "MADEUP": [_news("news_madeup1", "Results")],
        "BARE": [_news("news_bare1", "Results")],
    }
    reasoning = {
        "CITED.NS": "Large order win [news_cited1].",
        "MADEUP.NS": "Strong results [news_not_fetched].",
        "BARE.NS": "Strong results, I recall.",
    }
    graded = _discovery_state(monkeypatch, news, reasoning)

    out = asyncio.run(discovery.discover_screen({"run_id": "run_test", "tickers": [], "async_execution": False}))

    # No news: never sent to the model. Uncited or mis-cited grades: discarded.
    assert "NOEV.NS" not in graded
    assert out["discovered_tickers"] == ["CITED.NS"]


def test_screener_move_alone_is_not_enough_to_grade(monkeypatch):
    graded = _discovery_state(monkeypatch, {}, {"NOEV.NS": "Moved [comp_NOEV.NS_move_1d]."})

    out = asyncio.run(discovery.discover_screen({"run_id": "run_test", "tickers": [], "async_execution": False}))

    assert graded == []
    assert out["discovered_tickers"] == []


# ── Downside persisted and surfaced ─────────────────────────────────────────


def _thesis(**overrides) -> TickerSynthesis:
    fields = dict(
        canonical_ticker="TCS.NS", recommendation="hold", confidence_score=60,
        rationale=["Deal wins [news_a]."], risk_factors=["Visa costs [news_b]."],
        bear_case="Pricing pressure compresses margins [news_b].",
        kill_the_company="Loss of top client [news_c].",
        analysis_markdown="## TCS steady\n\nBody [news_a].",
    )
    return TickerSynthesis(**{**fields, **overrides})


def test_ticker_report_puts_the_downside_before_the_analysis():
    md = persist.ticker_report_markdown(_thesis())
    assert md.index("Pricing pressure") < md.index("Loss of top client") < md.index("Visa costs") < md.index("TCS steady")


def test_persist_stores_bear_case_and_risks_as_fields(monkeypatch):
    saved = AsyncMock()

    class _Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        def begin(self):
            return self

    monkeypatch.setattr(persist, "AsyncSessionLocal", _Session)
    monkeypatch.setattr(persist, "save_research_artifact", saved)
    monkeypatch.setattr(persist, "fetch_prices", AsyncMock(return_value={}))
    monkeypatch.setattr(persist, "log_recommendations", AsyncMock(return_value=1))
    monkeypatch.setattr(persist, "get_run_logger", lambda _: MagicMock())
    pack = EvidencePack(pack_id="p", target="TCS.NS", created_at=NOW, items=[])

    asyncio.run(persist.persist_node({
        "run_id": "run_test", "ticker_synthesis": {"TCS.NS": _thesis()}, "ticker_evidence": {"TCS.NS": pack},
    }))

    kwargs = saved.await_args.kwargs
    assert kwargs["thesis"]["bear_case"] == "Pricing pressure compresses margins [news_b]."
    assert kwargs["thesis"]["kill_the_company"] == "Loss of top client [news_c]."
    assert kwargs["thesis"]["risk_factors"] == ["Visa costs [news_b]."]
    assert kwargs["content_markdown"].startswith("## Bear case")


def test_save_research_artifact_keeps_the_thesis_out_of_flat_metadata(monkeypatch):
    saved = AsyncMock()
    monkeypatch.setattr(store, "save_artifact", saved)
    monkeypatch.setattr("app.instruments.resolver.ensure_instrument", AsyncMock())
    thesis = persist.ticker_thesis(_thesis())

    asyncio.run(store.save_research_artifact(
        MagicMock(), run_id="run_x", artifact_type="ticker", target="TCS.NS",
        content_markdown="x", evidence_pack_json="{}", thesis=thesis,
    ))

    assert saved.await_args.kwargs["metadata_json"]["thesis"] == thesis


def test_action_card_reads_the_stored_bear_case():
    synth = _thesis()
    meta = {"thesis": persist.ticker_thesis(synth)}
    headline, bear = briefing._card_text(persist.ticker_report_markdown(synth), meta, "TCS.NS")
    assert headline == "TCS steady"
    assert bear == synth.bear_case


def test_kill_the_company_citations_are_checked():
    text = synthesis._ticker_cited_text(_thesis(kill_the_company="Fraud [news_invented]."))
    assert "news_invented" in text
