"""Phase 5b: offline eval metrics over cached research output."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from app.evals.harness import agreement, extract_citations, score_artifact, summarise


def _pack(*ids: str) -> str:
    now = datetime.now(timezone.utc).isoformat()
    return json.dumps({
        "pack_id": "p", "target": "TCS.NS", "created_at": now,
        "items": [
            {"id": i, "type": "news", "source": "tavily", "fetched_at": now, "freshness": "same_day", "summary": "s"}
            for i in ids
        ],
    })


def test_extract_citations_splits_grouped_and_fullwidth_brackets():
    text = "Revenue up [news_1]. Risky [comp_a, comp_b]. Also 【mkt_2】. Not a citation [see note]."
    assert extract_citations(text) == ["news_1", "comp_a", "comp_b", "mkt_2"]


def test_score_artifact_counts_unresolved_citations():
    meta = {"artifact_type": "ticker", "target": "TCS.NS", "recommendation": "hold",
            "confidence_score": 60, "evidence_pack_json": _pack("news_1", "comp_a")}
    s = score_artifact("A [news_1]. B [comp_a, made_up].", meta, "run_1")
    assert (s.cited, s.resolved, s.unresolved_ids, s.schema_errors) == (3, 2, ["made_up"], [])


def test_score_artifact_flags_schema_problems():
    meta = {"artifact_type": "ticker", "recommendation": "moon", "confidence_score": 140}
    s = score_artifact("no citations", meta, "run_1")
    assert len(s.schema_errors) == 3  # missing pack, bad verdict, bad confidence


def test_agreement_exact_and_direction():
    result = agreement({"TCS.NS": ["buy", "add", "add"], "INFY.NS": ["hold", "sell"]})
    assert result["pairs"] == 3
    assert result["exact"] == 1 / 3
    assert result["same_direction"] == 2 / 3  # buy->add and add->add point the same way
    assert result["changes"] == {"TCS.NS": ["buy->add"], "INFY.NS": ["hold->sell"]}


def test_summarise_aggregates_precision_and_validity():
    ok = score_artifact("[news_1]", {"artifact_type": "macro", "evidence_pack_json": _pack("news_1")}, "r")
    bad = score_artifact("[x]", {"artifact_type": "macro"}, "r")
    report = summarise([ok, bad], {})
    assert report["citation_precision"] == 0.5
    assert report["schema_validity"] == 0.5
    assert report["agreement"]["pairs"] == 0
