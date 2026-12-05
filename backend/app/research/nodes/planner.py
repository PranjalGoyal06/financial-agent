from __future__ import annotations

import logging

from app.db import AsyncSessionLocal
from app.instruments.identity import to_symbol
from app.instruments.resolver import save_profile
from app.market_data.service import market_data
from app.models import InstrumentModel
from app.research.logger import get_run_logger
from app.research.state import ResearchState
from app.research.utils import run_concurrently
from app.watchlist.service import get_watchlist

logger = logging.getLogger(__name__)


async def _resolve_ticker_sector(ticker: str) -> tuple[str, str]:
    """Name and sector for a ticker: the instruments table first, else the cached profile."""
    symbol = to_symbol(ticker)
    async with AsyncSessionLocal() as session:
        inst = await session.get(InstrumentModel, symbol)
    if inst and inst.sector and inst.sector != "Unknown":
        return inst.display_name or inst.company_name or inst.ticker, inst.sector

    try:
        profile = await market_data().get_profile(symbol)
    except Exception as exc:
        logger.warning("Profile lookup failed for %s: %s", symbol, exc)
        return symbol, "Diversified"
    async with AsyncSessionLocal() as session:
        await save_profile(session, profile)
        await session.commit()
    logger.info("Resolved metadata for %s | sector=%s", symbol, profile.sector)
    return profile.display_name or profile.company_name or symbol, profile.sector or "Diversified"


async def plan_macro_sector(state: ResearchState) -> dict:
    """Planner Node 1: Resolves watchlist tickers and maps them to sectors.

    Retrieves the user's watchlist (holdings + watchlists), resolves the sector
    and metadata for each target ticker, and populates the sectors structure
    so that macro/sector collection can begin.
    """
    user_id = state.get("user_id") or "local-user"
    watchlist_id = state.get("watchlist_id")
    run_id = state.get("run_id")
    run_logger = get_run_logger(run_id)
    run_logger.log_event("plan_macro_sector", "node_start", f"Plan Macro/Sector Node starting | run_id={run_id}")
    logger.info("Plan Macro/Sector Node starting | user_id=%s watchlist_id=%s run_id=%s", user_id, watchlist_id, run_id)

    # 1. Fetch watchlist
    run_logger.log_debug("plan_macro_sector", f"Fetching watchlist for user_id={user_id}, watchlist_id={watchlist_id}")
    async with AsyncSessionLocal() as session:
        watchlist = await get_watchlist(session, user_id, watchlist_id)

    if not watchlist:
        msg = f"Watchlist is empty for user_id={user_id}. Nothing to analyze."
        logger.warning(msg)
        run_logger.log_event("plan_macro_sector", "node_complete", msg)
        return {
            "tickers": [],
            "sectors": [],
            "ticker_to_sector": {},
            "errors": [msg],
        }

    run_logger.log_debug("plan_macro_sector", f"Fetched {len(watchlist)} tickers from watchlist", {"watchlist": watchlist})

    # 2. Resolve sectors in parallel
    tasks = [_resolve_ticker_sector(t) for t in watchlist]
    results = await run_concurrently(tasks, execute_async=state.get("async_execution", True))

    # 3. Build structures
    ticker_to_sector = {}
    sectors_set = set()
    for idx, ticker in enumerate(watchlist):
        name, sector = results[idx]
        if sector == "Unknown":
            sector = "Diversified"
        ticker_to_sector[ticker] = sector
        sectors_set.add(sector)

    sectors = sorted(list(sectors_set))
    logger.info(
        "Plan Macro/Sector complete | watchlist=%s sectors=%s mappings=%s",
        watchlist,
        sectors,
        ticker_to_sector,
    )
    run_logger.log_debug("plan_macro_sector", f"Mapped {len(watchlist)} tickers to {len(sectors)} sectors", {"ticker_to_sector": ticker_to_sector, "sectors": sectors})
    run_logger.log_event("plan_macro_sector", "node_complete", f"Plan Macro/Sector complete. Mapped {len(watchlist)} tickers to {len(sectors)} sectors.")

    return {
        "tickers": watchlist,
        "sectors": sectors,
        "ticker_to_sector": ticker_to_sector,
    }


async def plan_tickers(state: ResearchState) -> dict:
    """Planner Node 2: Merges discovered tickers into the final target list.

    Runs after `discover_screen`. Resolves metadata for any newly discovered
    tickers. If a discovered ticker belongs to a sector that wasn't in the
    original watchlist, it will intentionally NOT be added to `sectors`, so
    it receives a degraded macro-only context during synthesis.
    """
    watchlist_tickers = state.get("tickers", [])
    discovered_tickers = state.get("discovered_tickers", [])
    run_id = state.get("run_id")
    run_logger = get_run_logger(run_id)
    run_logger.log_event("plan_tickers", "node_start", f"Plan Tickers Node starting | run_id={run_id}")

    logger.info(
        "Plan Tickers Node starting | run_id=%s watchlist=%s",
        run_id,
        watchlist_tickers,
    )
    
    discovered_tickers = state.get("discovered_tickers", [])
    if not discovered_tickers:
        run_logger.log_event("plan_tickers", "node_skipped", "Plan Tickers skipped (no discovered tickers)")
        return {}

    logger.info("Plan Tickers Node: Resolving metadata for %d discovered tickers", len(discovered_tickers))
    
    # 1. Resolve sectors for discovered tickers
    tasks = [_resolve_ticker_sector(t) for t in discovered_tickers]
    results = await run_concurrently(tasks, execute_async=state.get("async_execution", True))

    # 2. Update structures
    # We must merge with the existing ticker_to_sector map
    existing_map = state.get("ticker_to_sector", {})
    new_map = dict(existing_map)
    
    for idx, ticker in enumerate(discovered_tickers):
        name, sector = results[idx]
        if sector == "Unknown":
            sector = "Diversified"
        new_map[ticker] = sector
        # Intentionally NOT adding to state["sectors"] to avoid out-of-band sector collection.
        # Ticker synthesis will gracefully handle missing sector synthesis.

    final_tickers = watchlist_tickers + discovered_tickers
    
    logger.info(
        "Plan Tickers complete | final_tickers=%s added=%s",
        final_tickers,
        discovered_tickers,
    )
    run_logger.log_event("plan_tickers", "node_complete", f"Plan Tickers complete. Final universe size: {len(final_tickers)}.")

    return {
        "tickers": final_tickers,
        "ticker_to_sector": new_map,
    }
