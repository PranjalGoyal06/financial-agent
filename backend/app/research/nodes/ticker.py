"""Per-ticker fan-out: one pipeline per ticker, run in parallel with Send.

Each ticker goes through collect (round 1) → sufficiency triage → follow-up
search (round 2) → draft / critique / revise / CIO delta / citation check,
independently of the others. Results merge back through the state reducers.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, TypedDict

from langgraph.types import Send

from app.evidence.schemas import EvidenceItem, EvidencePack
from app.research.budget import current_budget
from app.research.logger import get_run_logger
from app.research.nodes.collection import _collect_ticker_r1, _search_with_delay
from app.research.nodes.synthesis import _run_ticker_synthesis
from app.research.nodes.triage import plan_follow_ups
from app.research.schemas import SectorSynthesis
from app.research.state import ResearchState

logger = logging.getLogger(__name__)

AFTER_TICKERS = "reconcile_with_prior"


class TickerTask(TypedDict):
    ticker: str
    run_id: str
    async_execution: bool
    ticker_to_sector: dict[str, str]
    sector_synthesis: dict[str, SectorSynthesis]
    discovered_tickers: list[str]


def fan_out_tickers(state: ResearchState) -> list[Send] | str:
    tickers = state.get("tickers") or []
    if not tickers:
        return AFTER_TICKERS
    shared = {
        "run_id": state.get("run_id"),
        "async_execution": state.get("async_execution", True),
        "ticker_to_sector": state.get("ticker_to_sector", {}),
        "sector_synthesis": state.get("sector_synthesis", {}),
        "discovered_tickers": state.get("discovered_tickers", []),
    }
    return [Send("research_ticker", {"ticker": t, **shared}) for t in tickers]


async def research_ticker(task: TickerTask) -> dict[str, Any]:
    ticker, run_id = task["ticker"], task["run_id"]
    run_logger = get_run_logger(run_id)

    budget = current_budget()
    reason = budget.exhausted_reason() if budget else None
    if reason:
        run_logger.log_event("ticker_synthesis", "node_skipped", f"{ticker} skipped: {reason}", target=ticker)
        return {"errors": [f"{ticker}: skipped, research budget exhausted ({reason})"]}

    run_logger.log_event("collect_tickers_round1", "node_start", f"Collecting evidence for {ticker}", target=ticker)
    try:
        _, pack, _ = await _collect_ticker_r1(run_id, ticker, task.get("async_execution", True))
    except Exception as exc:
        logger.exception("Round 1 collection failed for %s", ticker)
        pack = EvidencePack(pack_id=f"{run_id}_ticker_{ticker}", target=ticker, items=[], created_at=datetime.now(timezone.utc))
        run_logger.log_event("collect_tickers_round1", "node_error", f"Collection failed for {ticker}: {exc}", target=ticker)
    run_logger.log_event("collect_tickers_round1", "node_complete", f"{ticker}: {len(pack.items)} evidence items", target=ticker)

    run_logger.log_event("evidence_triage", "node_start", f"Triage for {ticker}", target=ticker)
    queries = await plan_follow_ups(run_id, ticker, pack) if pack.items else []
    run_logger.log_event("evidence_triage", "node_complete", f"{ticker}: {len(queries)} follow-up queries", target=ticker)

    if queries:
        run_logger.log_event("collect_tickers_round2", "node_start", f"Follow-up search for {ticker}", target=ticker)
        extra: list[EvidenceItem] = []
        for query in queries:
            try:
                extra.extend(await _search_with_delay(query, max_results=3))
            except Exception as exc:
                logger.warning("Round 2 search failed for %s: %s", ticker, exc)
        pack.items.extend(extra)
        pack.metadata["r2_queries"] = queries
        run_logger.log_event("collect_tickers_round2", "node_complete", f"{ticker}: +{len(extra)} items", target=ticker)

    run_logger.log_event("ticker_synthesis", "node_start", f"Synthesising {ticker}", target=ticker)
    synthesis_state = {
        "run_id": run_id,
        "ticker_evidence": {ticker: pack},
        "ticker_to_sector": task.get("ticker_to_sector", {}),
        "sector_synthesis": task.get("sector_synthesis", {}),
        "discovered_tickers": task.get("discovered_tickers", []),
    }
    _, synthesis = await _run_ticker_synthesis(ticker, synthesis_state)  # type: ignore[arg-type]
    run_logger.log_event("ticker_synthesis", "progress", f"Completed synthesis for {ticker}", {"ticker": ticker}, target=ticker)

    update: dict[str, Any] = {"ticker_evidence": {ticker: pack}}
    if synthesis is not None:
        update["ticker_synthesis"] = {ticker: synthesis}
    else:
        update["errors"] = [f"Ticker synthesis failed for {ticker}"]
    return update
