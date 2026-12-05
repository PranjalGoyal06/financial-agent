from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.research.nodes.collection import collect_macro_sector
from app.research.nodes.discovery import discover_screen
from app.research.nodes.persist import persist_node
from app.research.nodes.planner import plan_macro_sector, plan_tickers
from app.research.nodes.reconciliation import reconcile_with_prior
from app.research.nodes.synthesis import (
    macro_synthesis_node,
    portfolio_synthesis_node,
    sector_synthesis_node,
)
from app.research.nodes.ticker import AFTER_TICKERS, fan_out_tickers, research_ticker
from app.research.state import ResearchState


def build_research_graph() -> StateGraph:
    """The deep research workflow (compile with a checkpointer to make runs resumable).

    Macro and sector synthesis run before discovery, because spillover
    extraction reads their text. Each ticker then runs its own pipeline in
    parallel (``research_ticker`` via Send); results merge through reducers.
    """
    workflow = StateGraph(ResearchState)

    workflow.add_node("plan_macro_sector", plan_macro_sector)
    workflow.add_node("collect_macro_sector", collect_macro_sector)
    workflow.add_node("macro_synthesis", macro_synthesis_node)
    workflow.add_node("sector_synthesis", sector_synthesis_node)
    workflow.add_node("discover_screen", discover_screen)
    workflow.add_node("plan_tickers", plan_tickers)
    workflow.add_node("research_ticker", research_ticker)
    workflow.add_node("reconcile_with_prior", reconcile_with_prior)
    workflow.add_node("portfolio_synthesis", portfolio_synthesis_node)
    workflow.add_node("persist", persist_node)

    workflow.add_edge(START, "plan_macro_sector")
    workflow.add_edge("plan_macro_sector", "collect_macro_sector")
    workflow.add_edge("collect_macro_sector", "macro_synthesis")
    workflow.add_edge("macro_synthesis", "sector_synthesis")
    workflow.add_edge("sector_synthesis", "discover_screen")
    workflow.add_edge("discover_screen", "plan_tickers")
    workflow.add_conditional_edges("plan_tickers", fan_out_tickers, ["research_ticker", AFTER_TICKERS])
    workflow.add_edge("research_ticker", AFTER_TICKERS)
    workflow.add_edge("reconcile_with_prior", "portfolio_synthesis")
    workflow.add_edge("portfolio_synthesis", "persist")
    workflow.add_edge("persist", END)

    return workflow
