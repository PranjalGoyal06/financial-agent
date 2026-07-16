from __future__ import annotations

from operator import add
from typing import Annotated, Any, TypedDict


class ReactiveState(TypedDict, total=False):
    """LangGraph state for the reactive reasoning graph.

    Deliberately slim — no Chroma, no SQLAlchemy repos, no audit_events.
    Fields are populated node-by-node in this order:

        classify_intent  → intent, relevant_tickers
        execute_retrieval → market_data
        build_evidence_pack → evidence_pack
        final_reasoning  → llm_raw_output, parsed_output, final_response

    total=False means all fields are optional at construction time, which
    lets callers provide only the minimal input (session_id, user_query,
    portfolio_context) without pre-populating every key.
    """

    # ── Input fields (caller must provide) ────────────────────────────────
    session_id: str
    graph_run_id: str
    user_query: str
    portfolio_context: str  # markdown table of holdings, or fallback string

    # ── Set by classify_intent ─────────────────────────────────────────────
    intent: str
    relevant_tickers: list[str]

    # ── Set by execute_retrieval ───────────────────────────────────────────
    market_data: dict[str, Any]
    # Shape: {ticker: {"quote": dict|None, "historical": dict|None, "resolution": dict|None}}

    # ── Set by build_evidence_pack ─────────────────────────────────────────
    evidence_pack: list[dict[str, Any]]

    # ── Set by final_reasoning ─────────────────────────────────────────────
    llm_raw_output: str
    parsed_output: dict[str, Any]
    final_response: dict[str, Any]

    # ── Append-only trace (LangGraph reducer) ─────────────────────────────
    reasoning_trace: Annotated[list[dict[str, Any]], add]
