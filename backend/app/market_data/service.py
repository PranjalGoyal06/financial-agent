"""One entry point for market data: cache, rate limit, then provider.

Every router, LangChain tool and graph node asks ``market_data()`` for quotes,
bars, fundamentals and company profiles. Reads go through two cache layers:

1. an in-process TTL map, so a research run asking for the same bars five
   times makes one call;
2. the ``market_snapshots`` Postgres table, shared across processes and
   restarts.

Only a miss on both reaches yfinance, through a small concurrency limit and a
minimum spacing between calls. Concurrent requests for the same key share one
upstream call.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta, timezone
from typing import Any, TypeVar

from pydantic import BaseModel

from app.instruments.identity import to_symbol
from app.market_data.cache import get_cached, make_params_hash, put_cache
from app.market_data.provider import MarketDataProvider, YFinanceProvider
from app.market_data.schemas import (
    FundamentalsSnapshot,
    HistoricalDataResponse,
    MarketQuote,
    SplitEvent,
    SplitHistory,
)

logger = logging.getLogger(__name__)

M = TypeVar("M", bound=BaseModel)

QUOTE_TTL = timedelta(seconds=YFinanceProvider.QUOTE_TTL_SECONDS)
CLOSED_BARS_TTL = timedelta(hours=24)
FUNDAMENTALS_TTL = timedelta(hours=24)
PROFILE_TTL = timedelta(days=7)
SPLITS_TTL = timedelta(hours=24)


class CompanyProfile(BaseModel):
    """Static company facts, shaped like the instruments table."""

    ticker: str
    display_name: str | None = None
    company_name: str | None = None
    sector: str | None = None
    industry: str | None = None
    market_cap: int | None = None
    market_cap_bucket: str | None = None
    country: str | None = None
    currency: str | None = None
    quote_type: str | None = None
    website: str | None = None
    summary: str | None = None
    full_time_employees: int | None = None


def market_cap_bucket(market_cap: int | None) -> str | None:
    if not market_cap:
        return None
    if market_cap > 200_000_000_000:
        return "Large Cap"
    if market_cap >= 50_000_000_000:
        return "Mid Cap"
    return "Small Cap"


def _profile_from_info(symbol: str, info: dict[str, Any]) -> CompanyProfile:
    return CompanyProfile(
        ticker=symbol,
        display_name=info.get("shortName"),
        company_name=info.get("longName"),
        sector=info.get("sector"),
        industry=info.get("industry"),
        market_cap=info.get("marketCap"),
        market_cap_bucket=market_cap_bucket(info.get("marketCap")),
        country=info.get("country"),
        currency=info.get("currency"),
        quote_type=info.get("quoteType"),
        website=info.get("website"),
        summary=info.get("longBusinessSummary"),
        full_time_employees=info.get("fullTimeEmployees"),
    )


def _historical_ttl(hist: HistoricalDataResponse) -> timedelta:
    """Short TTL while today's bar can still move; a day once all bars are closed."""
    today = date.today()
    return QUOTE_TTL if any(bar.date == today for bar in hist.bars) else CLOSED_BARS_TTL


class MarketDataService:
    def __init__(
        self,
        provider: MarketDataProvider | None = None,
        *,
        max_concurrency: int = 4,
        min_interval_s: float = 0.2,
        use_db_cache: bool = True,
    ) -> None:
        self.provider = provider or YFinanceProvider()
        self._max_concurrency = max_concurrency
        self._min_interval_s = min_interval_s
        self._use_db_cache = use_db_cache
        self._memory: dict[str, tuple[float, BaseModel]] = {}
        self._inflight: dict[str, asyncio.Future[BaseModel]] = {}
        self._semaphore: asyncio.Semaphore | None = None
        self._pace_lock: asyncio.Lock | None = None
        self._last_call = 0.0

    # ── Public API ──────────────────────────────────────────────────────────

    async def get_quote(self, ticker: str) -> MarketQuote:
        symbol = to_symbol(ticker)
        return await self._cached(
            "quote", symbol, {}, MarketQuote,
            lambda: self.provider.get_quote(symbol),
            ttl=lambda _q: QUOTE_TTL,
        )

    async def get_historical(self, ticker: str, period: str = "6mo", interval: str = "1d") -> HistoricalDataResponse:
        symbol = to_symbol(ticker)
        return await self._cached(
            "historical", symbol, {"range": period, "interval": interval}, HistoricalDataResponse,
            lambda: self.provider.get_historical(symbol, period, interval),
            ttl=_historical_ttl,
        )

    async def get_fundamentals(self, ticker: str) -> FundamentalsSnapshot:
        symbol = to_symbol(ticker)
        return await self._cached(
            "fundamentals", symbol, {}, FundamentalsSnapshot,
            lambda: self.provider.get_fundamentals(symbol),
            ttl=lambda _f: FUNDAMENTALS_TTL,
        )

    async def get_profile(self, ticker: str) -> CompanyProfile:
        symbol = to_symbol(ticker)

        def fetch() -> CompanyProfile:
            import yfinance as yf

            return _profile_from_info(symbol, yf.Ticker(symbol).info or {})

        return await self._cached("profile", symbol, {}, CompanyProfile, fetch, ttl=lambda _p: PROFILE_TTL)

    async def get_splits(self, ticker: str) -> SplitHistory:
        symbol = to_symbol(ticker)

        def fetch() -> SplitHistory:
            import yfinance as yf

            series = yf.Ticker(symbol).splits
            events = [
                SplitEvent(date=ts.date(), ratio=float(ratio))
                for ts, ratio in series.items()
                if ratio and float(ratio) > 0
            ]
            return SplitHistory(
                ticker=symbol,
                splits=sorted(events, key=lambda e: e.date),
                provider="yfinance",
                fetched_at=datetime.now(timezone.utc),
            )

        return await self._cached("splits", symbol, {}, SplitHistory, fetch, ttl=lambda _s: SPLITS_TTL)

    def clear_memory(self) -> None:
        self._memory.clear()

    # ── Internals ───────────────────────────────────────────────────────────

    async def _cached(
        self,
        kind: str,
        symbol: str,
        params: dict[str, str],
        model: type[M],
        fetch: Callable[[], M],
        *,
        ttl: Callable[[M], timedelta],
    ) -> M:
        key = make_params_hash(symbol, kind, **params)

        hit = self._memory.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]  # type: ignore[return-value]

        pending = self._inflight.get(key)
        if pending is not None:
            return await asyncio.shield(pending)  # type: ignore[return-value]

        future: asyncio.Future[BaseModel] = asyncio.get_running_loop().create_future()
        self._inflight[key] = future
        try:
            value = await self._load(kind, symbol, key, model, fetch, ttl)
            future.set_result(value)
            return value
        except BaseException as exc:
            future.set_exception(exc)
            future.exception()  # mark retrieved when nobody else is waiting
            raise
        finally:
            self._inflight.pop(key, None)

    async def _load(
        self,
        kind: str,
        symbol: str,
        key: str,
        model: type[M],
        fetch: Callable[[], M],
        ttl: Callable[[M], timedelta],
    ) -> M:
        if self._use_db_cache:
            cached = await self._db_read(kind, key)
            if cached is not None:
                value = model.model_validate(cached)
                self._remember(key, value, ttl(value))
                return value

        value = await self._call_upstream(fetch)
        lifetime = ttl(value)
        self._remember(key, value, lifetime)
        if self._use_db_cache:
            await self._db_write(kind, key, symbol, value, lifetime)
        return value

    def _remember(self, key: str, value: BaseModel, lifetime: timedelta) -> None:
        self._memory[key] = (time.monotonic() + lifetime.total_seconds(), value)

    async def _call_upstream(self, fetch: Callable[[], M]) -> M:
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(self._max_concurrency)
            self._pace_lock = asyncio.Lock()
        async with self._semaphore:
            assert self._pace_lock is not None
            async with self._pace_lock:
                wait = self._last_call + self._min_interval_s - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                self._last_call = time.monotonic()
            return await asyncio.to_thread(fetch)

    async def _db_read(self, kind: str, key: str) -> dict | None:
        return await _with_session(lambda s: get_cached(s, kind, key), default=None)

    async def _db_write(self, kind: str, key: str, symbol: str, value: BaseModel, lifetime: timedelta) -> None:
        async def write(session) -> None:
            await put_cache(
                session,
                snapshot_type=kind,
                params_hash=key,
                ticker=symbol,
                payload=value.model_dump(mode="json"),
                provider=getattr(value, "provider", None) or "yfinance",
                fresh_until=datetime.now(timezone.utc) + lifetime,
            )
            await session.commit()

        await _with_session(write, default=None)


async def _with_session(fn: Callable[[Any], Awaitable[Any]], default: Any) -> Any:
    """Run a cache query in its own session; a cache failure never fails the read."""
    from app.db import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            return await fn(session)
    except Exception as exc:
        logger.warning("Market data cache unavailable: %s", type(exc).__name__)
        return default


_service: MarketDataService | None = None


def market_data() -> MarketDataService:
    global _service
    if _service is None:
        _service = MarketDataService()
    return _service


def set_market_data(service: MarketDataService | None) -> None:
    """Swap the shared service (tests)."""
    global _service
    _service = service
