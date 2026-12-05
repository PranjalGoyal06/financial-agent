"""All HTTP routes, assembled once.

Routers live with their feature (router → service → repository). This module
mounts them under one ``api_router``, which main.py serves at ``/api/v1`` and,
until the frontend moves over, at the legacy ``/api`` prefix.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.health import router as health_router
from app.api.models import router as models_router
from app.artifacts.router import router as artifacts_router
from app.briefing.router import router as briefing_router
from app.chat.router import router as chat_router
from app.market_data.router import router as market_data_router
from app.portfolio.router import router as portfolio_router
from app.research.router import router as research_router
from app.search.stocks_router import router as stocks_router
from app.watchlist.router import router as watchlist_router

api_router = APIRouter()
for _router in (
    health_router,
    models_router,
    chat_router,
    portfolio_router,
    watchlist_router,
    briefing_router,
    research_router,
    artifacts_router,
    market_data_router,
):
    api_router.include_router(_router)
api_router.include_router(stocks_router, prefix="/search")
