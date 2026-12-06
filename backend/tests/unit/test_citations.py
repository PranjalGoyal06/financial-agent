"""Citation checks: grouped citations and the portfolio synthesis's evidence."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.evals.harness import score_artifact
from app.evidence.lib import extract_citations, validate_citations
from app.evidence.schemas import EvidenceItem, EvidencePack
from app.research.nodes import synthesis
from app.research.schemas import PortfolioSynthesis
from langchain_core.runnables import RunnableLambda


def _pack(*ids: str, target: str = "T") -> EvidencePack:
    now = datetime.now(timezone.utc)
    return EvidencePack(
        pack_id=f"p_{target}", target=target, created_at=now,
        items=[EvidenceItem(id=i, type="news", source="tavily", fetched_at=now, freshness="same_day", summary="s") for i in ids],
    )


def test_extract_citations_reads_single_grouped_and_fullwidth():
    text = "a [news_1] b [news_2, mkt_quote_x] c 【comp_a,comp_b】 d [not an id]"
    assert extract_citations(text) == ["news_1", "news_2", "mkt_quote_x", "comp_a", "comp_b"]


def test_grouped_citations_are_validated():
    result = validate_citations("claim [news_1, made_up] and 【news_1, other】", _pack("news_1"))
    assert not result.is_valid
    assert result.valid_citations == ["news_1"]
    assert result.invalid_citations == ["made_up", "other"]


def test_grouped_citations_that_resolve_pass():
    assert validate_citations("claim [news_1, news_2]", _pack("news_1", "news_2")).is_valid


def test_portfolio_citations_resolve_against_ticker_evidence(monkeypatch):
    """The synthesis quotes ticker rationales; their ids must resolve and be stored."""
    cited = PortfolioSynthesis(
        allocation_adjustments=["Trim INFY [news_infy, comp_infy_ns_total_return]."],
        top_picks=[],
        risk_aggregates="Concentrated in IT.",
        analysis_markdown="Macro is calm [news_macro]. INFY momentum faded [comp_infy_ns_total_return].",
    )
    monkeypatch.setattr(synthesis, "structured_for_role", lambda *a, **k: RunnableLambda(lambda _: cited))
    monkeypatch.setattr(synthesis, "get_run_logger", lambda _: MagicMock())

    state = {
        "run_id": "r1",
        "macro_evidence": _pack("news_macro", target="macro"),
        "sector_evidence": {"IT": _pack("news_it", target="IT")},
        "ticker_evidence": {"INFY.NS": _pack("news_infy", "comp_infy_ns_total_return", target="INFY.NS")},
        "ticker_synthesis": {
            "INFY.NS": SimpleNamespace(recommendation="hold", confidence_score=60, rationale=["Momentum faded [comp_infy_ns_total_return]."]),
        },
    }
    out = asyncio.run(synthesis.portfolio_synthesis_node(state))

    assert "errors" not in out  # previously fell back: the ids were not in its pack
    assert out["portfolio_synthesis"] is cited
    stored = out["portfolio_evidence"]
    assert {"news_macro", "news_it", "news_infy", "comp_infy_ns_total_return", "macro_portfolio_context"} <= stored.item_ids
    score = score_artifact(cited.analysis_markdown, {"artifact_type": "portfolio", "evidence_pack_json": stored.model_dump_json()}, "r1")
    assert score.cited == score.resolved == 2


def test_merged_pack_keeps_one_item_per_id():
    own = _pack("comp_portfolio_correlation", target="portfolio")
    state = {"macro_evidence": _pack("news_1"), "ticker_evidence": {"A": _pack("news_1", "news_2"), "B": None}}
    merged = synthesis._merged_pack(own, state)
    assert [i.id for i in merged.items] == ["comp_portfolio_correlation", "news_1", "news_2"]
    assert merged.pack_id == own.pack_id
