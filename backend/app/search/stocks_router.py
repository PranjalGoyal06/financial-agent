from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.instruments.resolver import resolve_instrument

router = APIRouter()

class StockResponse(BaseModel):
    symbol: str
    name: str
    isin: Optional[str] = None
    series: Optional[str] = None
    exchange: Optional[str] = "NSE"


@router.get("/stocks", response_model=List[StockResponse])
async def search_stocks(q: str = Query(""), session: AsyncSession = Depends(get_session)):
    """Search stocks by symbol or name in the local database. Returns top 10 results."""
    query = q.strip()
    if not query:
        return []
        
    resolution = await resolve_instrument(session, query, limit=10)
    return [
        {"symbol": c.canonical_ticker, "name": c.name, "isin": None, "series": None, "exchange": c.exchange}
        for c in resolution.candidates
    ]
