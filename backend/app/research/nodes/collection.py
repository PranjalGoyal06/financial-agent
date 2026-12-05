import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, cast

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app.evidence.schemas import EvidenceItem, EvidencePack
from app.llm.provider import structured_for_role
from app.market_data.provider import (
    ProviderError,
    TickerNotFoundError,
    YFinanceProvider,
)
from app.quant.lib import compute_all_metrics
from app.research.logger import get_run_logger
from app.research.state import ResearchState
from app.research.store import search_prior_artifacts
from app.research.utils import run_concurrently
from app.search.client import search as search_tavily

logger = logging.getLogger(__name__)
_provider = YFinanceProvider()


class SearchQueries(BaseModel):
    queries: list[str] = Field(
        description="List of specific search queries to run against a search engine."
    )


async def _generate_queries(prompt_text: str, max_queries: int = 3) -> list[str]:
    """Generates specific search queries using a local LLM."""
    prompt = ChatPromptTemplate.from_messages([
        ("system", f"You are a research analyst. Generate up to {max_queries} highly specific search engine queries to gather evidence for the following topic. Return ONLY the JSON array."),
        ("user", "{topic}")
    ])
    
    model = structured_for_role(SearchQueries, "research_light", temperature=0.1)
    chain = prompt | model
    
    try:
        result: SearchQueries = await chain.ainvoke({"topic": prompt_text})
        return result.queries[:max_queries]
    except Exception as e:
        logger.warning(f"Query generation failed: {e}")
        return [prompt_text]  # Fallback to the raw prompt


async def _search_with_delay(query: str, max_results: int) -> list[EvidenceItem]:
    """Wraps Tavily search with a small delay to avoid rate limits."""
    await asyncio.sleep(0.5)
    return await search_tavily(query, max_results=max_results)


async def _collect_macro(run_id: str) -> EvidencePack:
    """Collect macro-level research evidence."""
    run_logger = get_run_logger(run_id)
    fetched_at = datetime.now(timezone.utc)
    queries = await _generate_queries("India equity market macroeconomic outlook, interest rates, and systemic risks this week", max_queries=3)
    run_logger.log_debug("collect_macro_sector", f"Generated {len(queries)} macro search queries", {"queries": queries})
    
    items = []
    for q in queries:
        res = await _search_with_delay(q, max_results=3)
        items.extend(res)
    
    run_logger.log_debug("collect_macro_sector", f"Gathered {len(items)} macro evidence items", {
        "queries": queries,
        "items": [{"id": it.id, "title": it.title, "url": it.url, "summary": it.summary} for it in items[:5]]
    })
    
    return EvidencePack(
        pack_id=f"{run_id}_macro",
        target="macro",
        items=items,
        created_at=fetched_at,
    )


async def _collect_sector(run_id: str, sector: str) -> tuple[str, EvidencePack]:
    """Collect industry/sector level research evidence."""
    run_logger = get_run_logger(run_id)
    fetched_at = datetime.now(timezone.utc)
    queries = await _generate_queries(f"Current trends, headwinds, and tailwinds for the {sector} sector in the Indian equity market", max_queries=3)
    run_logger.log_debug("collect_macro_sector", f"Generated {len(queries)} queries for sector '{sector}'", {"sector": sector, "queries": queries})
    
    items = []
    for q in queries:
        res = await _search_with_delay(q, max_results=3)
        items.extend(res)
    
    run_logger.log_debug("collect_macro_sector", f"Gathered {len(items)} evidence items for sector '{sector}'", {
        "sector": sector,
        "queries": queries,
        "items_count": len(items)
    })
    
    pack = EvidencePack(
        pack_id=f"{run_id}_sector_{sector.lower().replace(' ', '_')}",
        target=sector,
        items=items,
        created_at=fetched_at,
    )
    return sector, pack


async def collect_macro_sector(state: ResearchState) -> dict:
    """Node 2: Collects Macro and Sector evidence."""
    sectors = state.get("sectors", [])
    run_id = state.get("run_id")
    run_logger = get_run_logger(run_id)
    run_logger.log_event("collect_macro_sector", "node_start", f"Collect Macro/Sector Node starting | run_id={run_id}")
    run_logger.log_debug("collect_macro_sector", f"Starting macro and sector evidence collection for {len(sectors)} sectors", {"sectors": sectors})

    logger.info("Collect Macro/Sector Node starting | run_id=%s sectors=%s", run_id, sectors)
    errors = []

    macro_task = _collect_macro(run_id)
    sector_tasks = [_collect_sector(run_id, sec) for sec in sectors]

    gathered = await run_concurrently([macro_task, *sector_tasks], execute_async=state.get("async_execution", True), return_exceptions=True)

    idx = 0
    macro_pack = gathered[idx]
    if isinstance(macro_pack, Exception):
        errors.append(f"Macro collection failed: {macro_pack}")
        macro_pack = EvidencePack(pack_id=f"{run_id}_macro", target="macro", items=[], created_at=datetime.now(timezone.utc))
    else:
        macro_pack = cast(EvidencePack, macro_pack)
    idx += 1

    sector_results = []
    for _ in sectors:
        res = gathered[idx]
        if isinstance(res, Exception):
            errors.append(f"Sector collection failed: {res}")
        else:
            sector_results.append(cast(tuple[str, EvidencePack], res))
        idx += 1
        
    # Build structures
    sector_evidence = {sector: pack for sector, pack in sector_results}

    logger.info("Collect Macro/Sector complete | %d sectors processed", len(sector_evidence))
    run_logger.log_debug("collect_macro_sector", "Collect Macro/Sector processing complete", {
        "macro_items_count": len(macro_pack.items),
        "sectors_processed": list(sector_evidence.keys()),
        "errors": errors
    })
    run_logger.log_event("collect_macro_sector", "node_complete", f"Collect Macro/Sector complete. Processed {len(sector_evidence)} sectors.")

    update = {
        "macro_evidence": macro_pack,
        "sector_evidence": sector_evidence,
    }
    if errors:
        update["errors"] = errors
    return update


# ── Ticker Collection (Round 1) ────────────────────────────────────────────────

def _fetch_ticker_yfinance(ticker: str) -> tuple[dict, list, dict | None]:
    quote = _provider.get_quote(ticker)
    historical = _provider.get_historical(ticker, period="1y", interval="1d")
    try:
        fundamentals = _provider.get_fundamentals(ticker)
    except Exception as exc:
        logger.warning("Failed to retrieve fundamentals for %s: %s", ticker, exc)
        fundamentals = None
    return quote.model_dump(), historical.bars, (fundamentals.model_dump() if fundamentals else None)


async def _collect_ticker_r1(run_id: str, ticker: str, execute_async: bool = True) -> tuple[str, EvidencePack, list]:
    fetched_at = datetime.now(timezone.utc)
    items = []
    bars = []

    queries = await _generate_queries(f"{ticker} stock news, recent earnings, and analyst ratings", max_queries=3)
    
    try:
        tavily_tasks = [_search_with_delay(q, max_results=2) for q in queries]
        chroma_task = search_prior_artifacts(f"{ticker} investment research analysis", limit=3, target=ticker)
        yf_task = asyncio.to_thread(_fetch_ticker_yfinance, ticker)

        results = await run_concurrently([*tavily_tasks, chroma_task, yf_task], execute_async=execute_async)
        
        # Unpack results
        for t_res in results[:-2]:
            items.extend(t_res)
        items.extend(results[-2])  # Chroma
        quote_dict, bars, fund_dict = results[-1]  # YFinance
        
    except (TickerNotFoundError, ProviderError) as exc:
        logger.error("Market data fetch failed for target %s: %s", ticker, exc)
        pack = EvidencePack(pack_id=f"{run_id}_ticker_{ticker}_r1", target=ticker, items=[], created_at=fetched_at)
        return ticker, pack, []

    # Add yfinance quote item
    items.append(
        EvidenceItem(
            id=f"mkt_quote_{ticker.lower().replace('.', '_')}",
            type="market_data",
            source="yfinance",
            fetched_at=fetched_at,
            freshness="same_day",
            summary=(
                f"Current Price: INR {quote_dict.get('price')} | "
                f"Day Change: {quote_dict.get('day_change_pct'):+.2f}%"
            ),
        )
    )

    if fund_dict:
        items.append(
            EvidenceItem(
                id=f"mkt_fund_{ticker.lower().replace('.', '_')}",
                type="market_data",
                source="yfinance",
                fetched_at=fetched_at,
                freshness="same_day",
                summary=f"Valuation: P/E={fund_dict.get('pe_ratio')}, Market Cap: INR {fund_dict.get('market_cap')}",
            )
        )

    if bars:
        items.extend(metric_evidence_items(ticker, compute_all_metrics(bars), fetched_at))

    pack = EvidencePack(
        pack_id=f"{run_id}_ticker_{ticker}",
        target=ticker,
        items=items,
        created_at=fetched_at,
    )
    return ticker, pack, bars


# Metric key -> (label, formatter). Each becomes its own citable evidence item,
# so a thesis can cite e.g. [comp_infy_ns_volatility_annualized] instead of one opaque blob.
_METRIC_FORMATS: dict[str, tuple[str, Any]] = {
    "total_return": ("Total return over the period", lambda v: f"{v:+.2%}"),
    "cagr": ("CAGR (annualised)", lambda v: f"{v:+.2%}"),
    "volatility_annualized": ("Annualised volatility", lambda v: f"{v:.2%}"),
    "max_drawdown": ("Maximum drawdown", lambda v: f"{v:.2%}"),
    "sharpe_ratio": ("Sharpe ratio (rf 6.5%)", lambda v: f"{v:.2f}"),
    "pct_from_high": ("Distance from 52-week high", lambda v: f"{v:+.2%}"),
    "pct_from_low": ("Distance from 52-week low", lambda v: f"{v:+.2%}"),
}


def metric_evidence_items(ticker: str, metrics: dict[str, Any], fetched_at: datetime) -> list[EvidenceItem]:
    slug = ticker.lower().replace(".", "_")
    items = []
    for key, (label, fmt) in _METRIC_FORMATS.items():
        value = metrics.get(key)
        if value is None:
            continue
        summary = f"{label}: {fmt(value)}"
        if key == "max_drawdown" and metrics.get("max_drawdown_peak_date"):
            summary += f" (peak {metrics['max_drawdown_peak_date']}, trough {metrics['max_drawdown_trough_date']})"
        if key in ("pct_from_high", "pct_from_low") and metrics.get("high_52w") is not None:
            summary += f" (52w range {metrics['low_52w']:.2f}-{metrics['high_52w']:.2f})"
        items.append(
            EvidenceItem(
                id=f"comp_{slug}_{key}",
                type="computed_metric",
                source="internal_computation",
                fetched_at=fetched_at,
                freshness="same_day",
                summary=summary,
            )
        )
    return items


async def collect_tickers_round1(state: ResearchState) -> dict:
    tickers = state.get("tickers", [])
    run_id = state.get("run_id")
    run_logger = get_run_logger(run_id)
    run_logger.log_event("collect_tickers_round1", "node_start", f"Collect Tickers Round 1 Node starting | run_id={run_id}")

    logger.info("Collect Tickers Round 1 Node starting | run_id=%s tickers=%s", run_id, tickers)
    errors = []

    async_exec = state.get("async_execution", True)
    ticker_tasks = [_collect_ticker_r1(run_id, tick, async_exec) for tick in tickers]
    gathered = await run_concurrently(ticker_tasks, execute_async=async_exec, return_exceptions=True)

    ticker_evidence: dict[str, EvidencePack] = {}
    
    for tick, res in zip(tickers, gathered):
        if isinstance(res, Exception):
            errors.append(f"Ticker R1 collection failed for {tick}: {res}")
            ticker_evidence[tick] = EvidencePack(pack_id=f"{run_id}_ticker_{tick}", target=tick, items=[], created_at=datetime.now(timezone.utc))
        else:
            ticker, tick_pack, _ = cast(tuple[str, EvidencePack, list], res)
            ticker_evidence[ticker] = tick_pack

    logger.info("Collect Tickers Round 1 complete")
    run_logger.log_event("collect_tickers_round1", "node_complete", f"Collect Tickers Round 1 complete. Processed {len(tickers)} tickers.")

    update = {"ticker_evidence": ticker_evidence}
    if errors:
        update["errors"] = errors
    return update


# ── Ticker Collection (Round 2) ────────────────────────────────────────────────

async def collect_tickers_round2(state: ResearchState) -> dict:
    """Executes follow-up queries generated by evidence_triage."""
    # Only execute follow-ups if requested by triage
    follow_up_queries = state.get("follow_up_queries", {})
    run_id = state.get("run_id")
    run_logger = get_run_logger(run_id)
    run_logger.log_event("collect_tickers_round2", "node_start", f"Collect Tickers Round 2 Node starting | run_id={run_id}")
    
    if not follow_up_queries:
        logger.info("Collect Tickers Round 2 Node skipping (no queries)")
        run_logger.log_event("collect_tickers_round2", "node_skipped", "Collect Tickers Round 2 skipped (no follow-up queries)")
        return {}
    
    ticker_evidence = dict(state.get("ticker_evidence", {}))
    
    logger.info("Collect Tickers Round 2 Node starting")
    
    for ticker, queries in follow_up_queries.items():
        pack = ticker_evidence.get(ticker)
        if not pack:
            continue
            
        items = []
        for q in queries:
            try:
                res = await _search_with_delay(q, max_results=3)
                items.extend(res)
            except Exception as e:
                logger.warning(f"R2 Search failed for {ticker}: {e}")
                
        # Merge into existing packs
        ticker_evidence[ticker].items.extend(items)
        ticker_evidence[ticker].metadata["r2_queries"] = queries

    logger.info("Collect Tickers Round 2 complete | processed %d follow-ups", len(follow_up_queries))
    run_logger.log_event("collect_tickers_round2", "node_complete", f"Collect Tickers Round 2 complete. Processed {len(follow_up_queries)} follow-ups.")

    return {
        "ticker_evidence": ticker_evidence,
    }
