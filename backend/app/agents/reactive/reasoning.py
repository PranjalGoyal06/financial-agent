from __future__ import annotations

import json
import os
from typing import Any

from pydantic import ValidationError

from app.config import settings
from app.llm.provider import get_chat_model, get_structured_model


from app.agents.reactive.schemas import (
    CARD_SCHEMA,
    ComparisonCard,
    ConfidenceTier,
    FinalResponse,
    PortfolioAnalysisCard,
    RecommendationCard,
)
from app.agents.reactive.state import ReactiveState

# ── Prompt builders ───────────────────────────────────────────────────────────


def _evidence_section(evidence_pack: list[dict[str, Any]]) -> str:
    """Format evidence items for the LLM prompt.

    Each item is rendered as a compact block so the LLM can scan IDs quickly
    without parsing full JSON. The full payload is included for reference.
    """
    if not evidence_pack:
        return "No evidence items available."
    lines: list[str] = []
    for item in evidence_pack:
        eid = item.get("evidence_id", "?")
        source = item.get("source_type", "?")
        ticker = item.get("ticker") or "portfolio"
        quality = item.get("quality_tier", "?")
        payload = item.get("payload") or {}
        failure = item.get("failure_reason")

        lines.append(f"[{eid}] {source} / {ticker} — quality: {quality}")
        if failure:
            lines.append(f"  UNAVAILABLE: {failure}")
        else:
            lines.append(f"  {json.dumps(payload, default=str)}")
    return "\n".join(lines)


def _build_system_prompt(
    intent: str,
    evidence_pack: list[dict[str, Any]],
    portfolio_context: str,
    user_query: str,
) -> str:
    evidence_text = _evidence_section(evidence_pack)
    evidence_ids = [item["evidence_id"] for item in evidence_pack]

    base = (
        f"You are PAISA — Portfolio Advisor and Investment Strategist Agent.\n"
        f"User's portfolio context:\n{portfolio_context}\n\n"
        f"EVIDENCE PACK:\n{evidence_text}\n\n"
        f"Valid evidence IDs: {evidence_ids}\n\n"
        "RULES:\n"
        "- Never fabricate prices or financial figures. Only cite data from the evidence pack.\n"
        "- You MUST only reference evidence IDs from the list above.\n"
        "- Mark your response advisory_only=true. PAISA never executes trades.\n"
    )

    if intent == "recommendation":
        base += (
            "\nTASK: Produce a structured recommendation.\n"
            "You MUST populate:\n"
            "  - action: one of buy / hold / sell / reduce / watch / insufficient_data\n"
            "  - confidence_tier: high / medium / low / insufficient\n"
            "  - rationale: your reasoning grounded in the evidence\n"
            "  - bear_case: concrete reasons this recommendation could be wrong\n"
            "  - no_action_case: why doing nothing is also a valid choice\n"
            "  - key_risks: list of specific risks\n"
            "  - horizon: investment time horizon\n"
            "  - evidence_ids: ONLY IDs from the valid list above\n"
            "bear_case and no_action_case are MANDATORY. Empty strings are not accepted."
        )
    elif intent == "portfolio_analysis":
        base += (
            "\nTASK: Analyse the user's portfolio. Be descriptive, not prescriptive.\n"
            "Do NOT recommend specific buy/sell actions.\n"
            "Populate: summary, key_metrics, strengths, weaknesses, "
            "concentration_flags, evidence_ids."
        )
    elif intent == "comparison":
        base += (
            "\nTASK: Compare the tickers side-by-side using the evidence.\n"
            "Populate: tickers, metrics (price/change/52w high-low per ticker), "
            "summary, risk_notes, evidence_ids."
        )
    elif intent == "data_request":
        base += (
            "\nTASK: Answer the data question concisely using only evidence-backed figures.\n"
            "Cite the fetched_at timestamp for every price you mention.\n"
            "Format: plain prose, no card needed."
        )
    else:  # generic
        base += (
            "\nTASK: Answer the user's general question helpfully and concisely.\n"
            "No evidence is available for this query — use only your training knowledge.\n"
            "Do not fabricate any prices or portfolio-specific figures."
        )

    return base


# ── Deterministic fallbacks ───────────────────────────────────────────────────


def _fallback_recommendation(evidence_ids: list[str]) -> RecommendationCard:
    return RecommendationCard(
        action="insufficient_data",
        confidence_tier="insufficient",
        rationale="Structured output call failed. Review evidence manually.",
        bear_case="Unable to assess downside — structured call did not succeed.",
        no_action_case="Taking no action is advisable until data quality is confirmed.",
        key_risks=["Structured output unavailable; manual review required."],
        horizon="unknown",
        evidence_ids=evidence_ids,
        data_quality="unknown",
    )


def _fallback_portfolio_analysis(evidence_ids: list[str]) -> PortfolioAnalysisCard:
    return PortfolioAnalysisCard(
        summary="Structured output call failed. Raw evidence is available above.",
        key_metrics={},
        strengths=[],
        weaknesses=["Structured analysis unavailable."],
        concentration_flags=[],
        evidence_ids=evidence_ids,
    )


def _fallback_comparison(
    tickers: list[str], evidence_ids: list[str]
) -> ComparisonCard:
    return ComparisonCard(
        tickers=tickers,
        metrics={},
        summary="Structured output call failed. Consult the evidence pack directly.",
        risk_notes=["Structured comparison unavailable."],
        evidence_ids=evidence_ids,
    )


# ── LLM call ──────────────────────────────────────────────────────────────────


def _call_groq_structured(system: str, query: str, schema: type) -> Any | None:
    try:
        structured = get_structured_model(schema, temperature=0)
        return structured.invoke([("system", system), ("human", query)])
    except Exception:
        return None


def _call_groq_text(system: str, query: str) -> str | None:
    try:
        llm = get_chat_model(temperature=0)
        response = llm.invoke([("system", system), ("human", query)])
        content = getattr(response, "content", response)
        return content if isinstance(content, str) else str(content)
    except Exception:
        return None



# ── Node ──────────────────────────────────────────────────────────────────────


def final_reasoning(state: ReactiveState) -> dict[str, Any]:
    """Node 4: produce the final structured or plain-text response.

    Routing:
      recommendation   → with_structured_output(RecommendationCard)
      portfolio_analysis → with_structured_output(PortfolioAnalysisCard)
      comparison       → with_structured_output(ComparisonCard)
      data_request     → plain text LLM call
      generic          → plain text LLM call (no evidence)

    Structured calls fall back to deterministic cards if the LLM fails
    validation — the node is always non-fatal.
    """
    intent = state.get("intent", "generic")
    evidence_pack: list[dict[str, Any]] = state.get("evidence_pack", [])
    user_query = state.get("user_query", "")
    portfolio_context = state.get("portfolio_context", "No portfolio data available.")
    graph_run_id = state.get("graph_run_id", "unknown")

    evidence_ids = [item["evidence_id"] for item in evidence_pack]

    system_prompt = _build_system_prompt(
        intent, evidence_pack, portfolio_context, user_query
    )

    card_payload: dict[str, Any] | None = None
    bubble_text = ""
    confidence_tier: ConfidenceTier = "low"
    llm_raw = ""

    if intent == "recommendation":
        try:
            card = _call_groq_structured(system_prompt, user_query, RecommendationCard)
        except Exception:
            card = None
        if not isinstance(card, RecommendationCard):
            card = _fallback_recommendation(evidence_ids)
        card_payload = card.model_dump(mode="json")
        bubble_text = card.rationale
        confidence_tier = card.confidence_tier
        llm_raw = card.model_dump_json()

    elif intent == "portfolio_analysis":
        try:
            card = _call_groq_structured(system_prompt, user_query, PortfolioAnalysisCard)
        except Exception:
            card = None
        if not isinstance(card, PortfolioAnalysisCard):
            card = _fallback_portfolio_analysis(evidence_ids)
        card_payload = card.model_dump(mode="json")
        bubble_text = card.summary
        confidence_tier = "medium"
        llm_raw = card.model_dump_json()

    elif intent == "comparison":
        relevant_tickers = state.get("relevant_tickers", [])
        try:
            card = _call_groq_structured(system_prompt, user_query, ComparisonCard)
        except Exception:
            card = None
        if not isinstance(card, ComparisonCard):
            card = _fallback_comparison(relevant_tickers, evidence_ids)
        card_payload = card.model_dump(mode="json")
        bubble_text = card.summary
        confidence_tier = "medium"
        llm_raw = card.model_dump_json()

    else:
        # data_request and generic — plain text
        text = _call_groq_text(system_prompt, user_query)
        bubble_text = text or (
            "I can help with portfolio questions, market data, and investing concepts. "
            "Try asking about a specific holding or ticker."
        )
        confidence_tier = "medium" if intent == "data_request" else "high"
        llm_raw = bubble_text

    final = FinalResponse(
        response_type=intent,  # type: ignore[arg-type]
        bubble_text=bubble_text,
        card_payload=card_payload,
        confidence_tier=confidence_tier,
        evidence_ids=evidence_ids,
        advisory_only=True,
        graph_run_id=graph_run_id,
    )

    return {
        "llm_raw_output": llm_raw,
        "parsed_output": card_payload or {"bubble_text": bubble_text},
        "final_response": final.model_dump(mode="json"),
        "reasoning_trace": [
            {
                "node": "final_reasoning",
                "intent": intent,
                "used_structured_output": intent in {"recommendation", "portfolio_analysis", "comparison"},
                "evidence_ids_cited": evidence_ids,
                "confidence_tier": confidence_tier,
            }
        ],
    }
