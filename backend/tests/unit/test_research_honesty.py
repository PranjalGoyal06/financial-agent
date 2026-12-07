"""Regression tests: model-written text never becomes evidence, verdicts carry no
invented numbers, discovery grades only against fetched evidence, and the
downside of every thesis is persisted."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from app.evidence.schemas import EvidenceItem, EvidencePack
from app.research import citations
from app.research.nodes import synthesis
from app.research.schemas import CioDelta, MacroSynthesis, PortfolioSynthesis, TickerSynthesis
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
