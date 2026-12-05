import logging

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app import prompts
from app.evidence.lib import compute_evidence_sufficiency_score
from app.evidence.schemas import EvidencePack
from app.llm.provider import structured_for_role
from app.research.logger import get_run_logger

logger = logging.getLogger(__name__)


class FollowUpQueries(BaseModel):
    queries: list[str] = Field(
        description="List of 1 to 3 targeted follow-up queries."
    )


async def _generate_follow_up(ticker: str, pack_summary: str) -> list[str]:
    """Generates targeted follow-up queries using a local LLM."""
    prompt = ChatPromptTemplate.from_messages([
        ("system", prompts.load("research/triage_followup_system")),
        ("user", "Ticker: {ticker}\n\nCurrent Evidence Summary:\n{pack_summary}")
    ])
    
    model = structured_for_role(FollowUpQueries, "research_light", temperature=0.1)
    chain = prompt | model
    
    try:
        # Values go through template variables: evidence text often contains braces.
        result: FollowUpQueries = await chain.ainvoke({"ticker": ticker, "pack_summary": pack_summary})
        return result.queries[:3]
    except Exception as e:
        logger.warning(f"Follow-up query generation failed for {ticker}: {e}")
        return []


async def plan_follow_ups(run_id: str, ticker: str, pack: EvidencePack) -> list[str]:
    """Sufficiency gate: follow-up queries only for a ticker whose evidence is thin."""
    run_logger = get_run_logger(run_id)
    result = compute_evidence_sufficiency_score(pack)
    run_logger.log_event(
        "evidence_triage", "triage_gate",
        f"Sufficiency check for {ticker}: score={result.score}, sufficient={result.is_sufficient}",
        {"ticker": ticker, "score": result.score, "is_sufficient": result.is_sufficient, "item_count": result.item_count},
        target=ticker,
    )
    if result.is_sufficient:
        return []
    summary = "\n".join(f"[{i.source}] {i.summary[:200]}" for i in pack.items[:5])
    queries = await _generate_follow_up(ticker, summary)
    if queries:
        run_logger.log_event("evidence_triage", "llm_call", f"Follow-up queries generated for {ticker}", {"queries": queries}, target=ticker)
    return queries
