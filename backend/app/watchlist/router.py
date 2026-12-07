from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.watchlist.schemas import (
    MessageResponse,
    Watchlist,
    WatchlistCreateRequest,
    WatchlistItem,
    WatchlistItemRequest,
    WatchlistItems,
    WatchlistList,
)
from app.watchlist.service import (
    add_to_watchlist,
    create_watchlist,
    delete_watchlist,
    get_or_create_portfolio_watchlist,
    get_watchlist,
    list_watchlists,
    remove_from_watchlist,
    rename_watchlist,
)

router = APIRouter(prefix="/watchlists", tags=["watchlists"])


@router.get("", response_model=WatchlistList)
async def get_watchlists_endpoint(
    user_id: str = settings.default_user_id,
    session: AsyncSession = Depends(get_session)
):
    """Retrieve all watchlists for the user."""
    # Ensure portfolio watchlist exists
    await get_or_create_portfolio_watchlist(session, user_id)
    
    watchlists = await list_watchlists(session, user_id)
    return {
        "watchlists": [
            {
                "id": wl.id,
                "name": wl.name,
                "slug": wl.slug,
                "type": wl.type
            } for wl in watchlists
        ]
    }


@router.post("", status_code=status.HTTP_201_CREATED, response_model=Watchlist)
async def create_watchlist_endpoint(
    req: WatchlistCreateRequest,
    user_id: str = settings.default_user_id,
    session: AsyncSession = Depends(get_session)
):
    wl = await create_watchlist(session, user_id, req.name)
    await session.commit()
    return {"id": wl.id, "name": wl.name, "slug": wl.slug, "type": wl.type}


@router.patch("/{watchlist_id}", response_model=MessageResponse)
async def rename_watchlist_endpoint(
    watchlist_id: str,
    req: WatchlistCreateRequest,
    session: AsyncSession = Depends(get_session)
):
    success = await rename_watchlist(session, watchlist_id, req.name)
    if not success:
        raise HTTPException(status_code=404, detail="Custom watchlist not found or cannot be modified")
    await session.commit()
    return {"message": "Watchlist renamed"}


@router.delete("/{watchlist_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_watchlist_endpoint(
    watchlist_id: str,
    session: AsyncSession = Depends(get_session)
):
    success = await delete_watchlist(session, watchlist_id)
    if not success:
        raise HTTPException(status_code=404, detail="Custom watchlist not found or cannot be deleted")
    await session.commit()


@router.get("/{watchlist_id}/items", response_model=WatchlistItems)
async def get_watchlist_items_endpoint(
    watchlist_id: str,
    user_id: str = settings.default_user_id,
    session: AsyncSession = Depends(get_session)
):
    tickers = await get_watchlist(session, user_id, watchlist_id)
    return {"tickers": tickers}


@router.post("/{watchlist_id}/items", status_code=status.HTTP_201_CREATED, response_model=WatchlistItem)
async def add_watchlist_item_endpoint(
    watchlist_id: str,
    req: WatchlistItemRequest,
    session: AsyncSession = Depends(get_session)
):
    item = await add_to_watchlist(session, watchlist_id, req.ticker, req.exchange)
    await session.commit()
    return {"id": item.id, "ticker": item.canonical_ticker, "exchange": item.exchange}


@router.delete("/{watchlist_id}/items/{ticker}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_watchlist_item_endpoint(
    watchlist_id: str,
    ticker: str,
    session: AsyncSession = Depends(get_session)
):
    success = await remove_from_watchlist(session, watchlist_id, ticker)
    if not success:
        raise HTTPException(status_code=404, detail="Item not found in watchlist")
    await session.commit()

