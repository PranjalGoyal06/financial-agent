"""The one instrument resolver: free text or ticker → canonical symbols.

Order: exact symbol in the local instruments table, then a name/ticker search
of that table, then Yahoo Finance search as a last resort. Symbols found only
upstream are saved to the instruments table so they resolve locally next time.
"""
from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.instruments.identity import base_ticker, exchange_of, to_symbol
from app.market_data.resolver import _score, resolve_asset
from app.market_data.schemas import Asset, AssetResolution
from app.market_data.service import CompanyProfile
from app.models import InstrumentModel

_TICKERISH = re.compile(r"^[\^$@]?[A-Za-z0-9&\-]+(\.(NS|BO|ns|bo))?$")


def _asset(inst: InstrumentModel, query: str, exact: bool) -> Asset | None:
    exchange = exchange_of(inst.ticker)
    if exchange == "INDEX":
        return None
    name = inst.company_name or inst.display_name or inst.ticker
    return Asset(
        canonical_ticker=inst.ticker,
        exchange=exchange,
        name=name,
        asset_class=(inst.quote_type or "equity").lower() if (inst.quote_type or "").upper() != "EQUITY" else "equity",
        currency=inst.currency or "INR",
        confidence=1.0 if exact else max(_score(query, inst.ticker, name), 0.3),
    )


async def ensure_instrument(session: AsyncSession, symbol: str, name: str | None = None) -> InstrumentModel:
    """Return the instruments row for ``symbol``, creating a minimal one if missing.

    Holdings and watchlist items reference instruments by foreign key, so every
    write path calls this before inserting.
    """
    inst = await session.get(InstrumentModel, symbol)
    if inst is None:
        inst = InstrumentModel(
            ticker=symbol,
            canonical_ticker=base_ticker(symbol),
            display_name=name or base_ticker(symbol),
            exchange=exchange_of(symbol),
            aliases="[]",
        )
        session.add(inst)
        await session.flush()
    return inst


async def save_profile(session: AsyncSession, profile: CompanyProfile) -> InstrumentModel:
    """Write a fetched company profile onto its instruments row."""
    inst = await ensure_instrument(session, profile.ticker, profile.display_name)
    for field, value in profile.model_dump(exclude={"ticker"}).items():
        if value is not None:
            setattr(inst, field, value)
    inst.last_synced_at = datetime.now(timezone.utc)
    return inst


async def resolve_instrument(session: AsyncSession, query: str, limit: int = 10) -> AssetResolution:
    q = query.strip()
    if not q:
        return AssetResolution(query=query, resolved=False, candidates=[])

    candidates: list[Asset] = []
    seen: set[str] = set()

    def add(inst: InstrumentModel, exact: bool) -> None:
        asset = _asset(inst, q, exact)
        if asset and asset.canonical_ticker not in seen:
            seen.add(asset.canonical_ticker)
            candidates.append(asset)

    # 1. Exact symbol (both exchanges for a bare ticker).
    if _TICKERISH.match(q):
        symbol = to_symbol(q)
        wanted = [symbol]
        if "." not in q:
            wanted.append(f"{base_ticker(symbol)}.BO")
        rows = (await session.execute(select(InstrumentModel).where(InstrumentModel.ticker.in_(wanted)))).scalars().all()
        for inst in sorted(rows, key=lambda r: wanted.index(r.ticker)):
            add(inst, exact=True)

    # 2. Local search by ticker or name.
    term = f"%{q}%"
    rows = (
        await session.execute(
            select(InstrumentModel)
            .where(or_(
                InstrumentModel.ticker.ilike(term),
                InstrumentModel.display_name.ilike(term),
                InstrumentModel.company_name.ilike(term),
            ))
            .order_by(InstrumentModel.market_cap.desc().nulls_last())
            .limit(limit)
        )
    ).scalars().all()
    for inst in rows:
        add(inst, exact=False)

    # 3. Upstream search, remembered locally.
    if not candidates:
        upstream = await asyncio.to_thread(resolve_asset, q)
        for asset in upstream.candidates:
            await ensure_instrument(session, asset.canonical_ticker, asset.name)
            if asset.canonical_ticker not in seen:
                seen.add(asset.canonical_ticker)
                candidates.append(asset)
        if upstream.candidates:
            await session.commit()

    candidates.sort(key=lambda c: c.confidence, reverse=True)
    candidates = candidates[:limit]
    return AssetResolution(query=query, resolved=bool(candidates), candidates=candidates)
