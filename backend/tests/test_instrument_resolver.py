"""The single resolver against the test database."""
from __future__ import annotations

import asyncio
from unittest.mock import patch

from app.db import AsyncSessionLocal
from app.instruments.resolver import ensure_instrument, resolve_instrument
from app.market_data.schemas import Asset, AssetResolution
from app.models import InstrumentModel
from sqlalchemy import delete


async def _seed() -> None:
    async with AsyncSessionLocal() as s:
        await s.execute(delete(InstrumentModel).where(InstrumentModel.ticker.like("ZZ%")))
        s.add_all([
            InstrumentModel(ticker="ZZTCS.NS", canonical_ticker="ZZTCS", company_name="Zz Consultancy Services", exchange="NSE", market_cap=10, aliases="[]"),
            InstrumentModel(ticker="ZZTCS.BO", canonical_ticker="ZZTCS", company_name="Zz Consultancy Services", exchange="BSE", market_cap=5, aliases="[]"),
        ])
        await s.commit()


async def _resolve(q: str) -> AssetResolution:
    async with AsyncSessionLocal() as s:
        return await resolve_instrument(s, q)


def test_bare_ticker_resolves_exactly_with_nse_first(client):
    asyncio.run(_seed())
    res = asyncio.run(_resolve("zztcs"))
    assert [c.canonical_ticker for c in res.candidates[:2]] == ["ZZTCS.NS", "ZZTCS.BO"]
    assert res.candidates[0].confidence == 1.0


def test_company_name_resolves_locally(client):
    asyncio.run(_seed())
    res = asyncio.run(_resolve("consultancy"))
    assert res.resolved and res.candidates[0].canonical_ticker.startswith("ZZTCS")


def test_upstream_hits_are_remembered(client):
    upstream = AssetResolution(query="q", resolved=True, candidates=[
        Asset(canonical_ticker="ZZNEW.NS", exchange="NSE", name="Zz New Ltd", asset_class="equity", confidence=0.8)
    ])
    with patch("app.instruments.resolver.resolve_asset", return_value=upstream):
        res = asyncio.run(_resolve("zz brand new co"))
    assert res.candidates[0].canonical_ticker == "ZZNEW.NS"

    async def _stored():
        async with AsyncSessionLocal() as s:
            return await s.get(InstrumentModel, "ZZNEW.NS")

    assert asyncio.run(_stored()) is not None


def test_ensure_instrument_is_idempotent(client):
    async def run():
        async with AsyncSessionLocal() as s:
            a = await ensure_instrument(s, "ZZIDEM.NS")
            b = await ensure_instrument(s, "ZZIDEM.NS")
            await s.commit()
            return a is b, a.canonical_ticker, a.exchange

    assert asyncio.run(run()) == (True, "ZZIDEM", "NSE")
