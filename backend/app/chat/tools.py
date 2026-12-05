"""The chat agent's toolset, shared by the ReAct agent and /create-artifact."""

from __future__ import annotations

from app.market_data.tools import MARKET_DATA_TOOLS
from app.portfolio.tools import get_ticker_recommendation_tool
from app.quant.tools import compute_metrics_tool
from app.search.tools import web_search_tool
from app.watchlist.tools import WATCHLIST_TOOLS

AGENT_TOOLS = [
    *MARKET_DATA_TOOLS,
    web_search_tool,
    compute_metrics_tool,
    get_ticker_recommendation_tool,
    *WATCHLIST_TOOLS,
]

for _tool in AGENT_TOOLS:
    _tool.handle_tool_error = True
