from __future__ import annotations

import logging
from typing import Any

from app.db import AsyncSessionLocal
from app.research.logger import get_run_logger
from app.research.state import ResearchState
from app.research.store import save_research_artifact
from app.research.track_record import fetch_prices, log_recommendations

logger = logging.getLogger(__name__)

# Ends the downside block that opens every stored ticker report.
DOWNSIDE_END = "\n\n---\n\n"


def ticker_thesis(synth: Any) -> dict[str, Any]:
    """The structured parts of a ticker thesis, stored beside the report."""
    return {
        "bear_case": synth.bear_case,
        "kill_the_company": synth.kill_the_company,
        "risk_factors": list(synth.risk_factors),
        "rationale": list(synth.rationale),
        "source": synth.source,
        "frontier_judgment_unavailable": synth.frontier_judgment_unavailable,
    }


def ticker_report_markdown(synth: Any) -> str:
    """The stored ticker report: bear case, failure mode and risks before the analysis."""
    parts = ["## Bear case", synth.bear_case or "_None stated._", "## What could break the company",
             synth.kill_the_company or "_None stated._"]
    if synth.risk_factors:
        parts += ["## Key risks", "\n".join(f"- {r}" for r in synth.risk_factors)]
    if synth.rationale:
        parts += ["## Rationale", "\n".join(f"- {r}" for r in synth.rationale)]
    return "\n\n".join(parts) + DOWNSIDE_END + synth.analysis_markdown


async def persist_node(state: ResearchState) -> dict:
    """Persist Node: Writes all synthesis products and collected evidence to PG & Chroma."""
    run_id = state.get("run_id") or "test_run"
    run_logger = get_run_logger(run_id)
    run_logger.log_event("persist", "node_start", f"Persist Node starting | run_id={run_id}")
    logger.info("Persist Node starting | run_id=%s", run_id)
    
    saved_counts = {"macro": 0, "sector": 0, "ticker": 0, "portfolio": 0, "recommendations_logged": 0}
    ticker_dict = state.get("ticker_synthesis") or {}
    # Fetched before the transaction so slow quotes don't hold it open.
    prices = await fetch_prices(list(ticker_dict))

    async with AsyncSessionLocal() as session:
        async with session.begin():
            # ── 1. Persist Macro Synthesis ────────────────────────────────────
            macro = state.get("macro_synthesis")
            macro_pack = state.get("macro_evidence")
            if macro and macro_pack:
                await save_research_artifact(
                    session,
                    run_id=run_id,
                    artifact_type="macro",
                    target=None,
                    content_markdown=macro.analysis_markdown,
                    evidence_pack_json=macro_pack.model_dump_json(),
                )
                saved_counts["macro"] += 1

            # ── 2. Persist Sector Syntheses ───────────────────────────────────
            sector_dict = state.get("sector_synthesis") or {}
            sector_packs = state.get("sector_evidence") or {}
            for sector, sector_data in sector_dict.items():
                pack = sector_packs.get(sector)
                if pack:
                    await save_research_artifact(
                        session,
                        run_id=run_id,
                        artifact_type="sector",
                        target=sector,
                        content_markdown=sector_data.analysis_markdown,
                        evidence_pack_json=pack.model_dump_json(),
                    )
                    saved_counts["sector"] += 1

            # ── 3. Persist Ticker Syntheses ───────────────────────────────────
            ticker_packs = state.get("ticker_evidence") or {}
            for ticker, ticker_data in ticker_dict.items():
                pack = ticker_packs.get(ticker)
                if pack:
                    await save_research_artifact(
                        session,
                        run_id=run_id,
                        artifact_type="ticker",
                        target=ticker,
                        content_markdown=ticker_report_markdown(ticker_data),
                        evidence_pack_json=pack.model_dump_json(),
                        recommendation=ticker_data.recommendation,
                        confidence_score=ticker_data.confidence_score,
                        thesis=ticker_thesis(ticker_data),
                    )
                    saved_counts["ticker"] += 1

            # ── 3b. Track record: verdict + price today, for later scoring ─────
            saved_counts["recommendations_logged"] = await log_recommendations(
                session, run_id, ticker_dict, prices
            )

            # ── 4. Persist Portfolio Synthesis ────────────────────────────────
            portfolio = state.get("portfolio_synthesis")
            portfolio_pack = state.get("portfolio_evidence")
            if portfolio and portfolio_pack:
                await save_research_artifact(
                    session,
                    run_id=run_id,
                    artifact_type="portfolio",
                    target=None,
                    content_markdown=portfolio.analysis_markdown,
                    evidence_pack_json=portfolio_pack.model_dump_json(),
                )
                saved_counts["portfolio"] += 1

    run_logger.log_debug("persist", "Persisted research artifacts", {"saved_counts": saved_counts})
    run_logger.log_event("persist", "node_complete", f"Persist Node complete | saved_counts={saved_counts}", {"saved_counts": saved_counts})
    logger.info("Persist Node complete | Successfully saved all artifacts for run_id=%s", run_id)
    return {}
