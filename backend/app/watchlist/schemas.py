"""Request and response models for the watchlist endpoints."""
from __future__ import annotations

from pydantic import BaseModel


class WatchlistCreateRequest(BaseModel):
    name: str


class WatchlistItemRequest(BaseModel):
    ticker: str
    exchange: str = "NSE"


class Watchlist(BaseModel):
    id: str
    name: str
    slug: str
    type: str


class WatchlistList(BaseModel):
    watchlists: list[Watchlist]


class WatchlistItems(BaseModel):
    tickers: list[str]


class WatchlistItem(BaseModel):
    id: str
    ticker: str
    exchange: str


class MessageResponse(BaseModel):
    message: str
