"""Seed the instruments table from the bundled Nifty 500 list.

Upserts one row per constituent, keyed by Yahoo symbol (``RELIANCE.NS``).
Existing rows keep their enriched fields; only missing basics are filled.
Pass ``--enrich`` to also pull sector, market cap and the rest from yfinance
(slow: about one request per symbol).

    cd backend && uv run python scripts/seed_instruments.py [--enrich]
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import logging
from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf
from app.db import AsyncSessionLocal
from app.models import InstrumentModel

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

CSV_PATH = Path(__file__).resolve().parents[2] / "sample_imports" / "ind_nifty500list.csv"


def _bucket(market_cap: int | None) -> str | None:
    if not market_cap:
        return None
    if market_cap > 200_000_000_000:
        return "Large Cap"
    if market_cap >= 50_000_000_000:
        return "Mid Cap"
    return "Small Cap"


def _yf_metadata(symbol: str) -> dict:
    try:
        info = yf.Ticker(symbol).info
    except Exception as exc:
        logger.warning("yfinance lookup failed for %s: %s", symbol, exc)
        return {}
    return {
        "display_name": info.get("shortName"),
        "company_name": info.get("longName"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "market_cap": info.get("marketCap"),
        "market_cap_bucket": _bucket(info.get("marketCap")),
        "country": info.get("country"),
        "currency": info.get("currency"),
        "quote_type": info.get("quoteType"),
        "website": info.get("website"),
        "summary": info.get("longBusinessSummary"),
        "full_time_employees": info.get("fullTimeEmployees"),
        "raw_yfinance_info": info,
    }


async def seed(enrich: bool) -> None:
    with CSV_PATH.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    logger.info("Loaded %d constituents from %s", len(rows), CSV_PATH.name)

    created = 0
    async with AsyncSessionLocal() as session:
        for idx, row in enumerate(rows, start=1):
            base = row["Symbol"].strip()
            symbol = f"{base}.NS"
            inst = await session.get(InstrumentModel, symbol)
            if inst is None:
                inst = InstrumentModel(ticker=symbol, aliases="[]")
                session.add(inst)
                created += 1
            inst.canonical_ticker = base
            inst.exchange = "NSE"
            inst.display_name = inst.display_name or row["Company Name"]
            inst.company_name = inst.company_name or row["Company Name"]
            inst.industry = inst.industry or row["Industry"]
            inst.isin = row["ISIN Code"]
            inst.series = row["Series"]
            inst.currency = inst.currency or "INR"
            if enrich:
                for key, value in (await asyncio.to_thread(_yf_metadata, symbol)).items():
                    if value is not None:
                        setattr(inst, key, value)
                await asyncio.sleep(0.2)
            inst.last_synced_at = datetime.now(timezone.utc)
            if idx % 50 == 0:
                await session.commit()
                logger.info("Committed %d/%d", idx, len(rows))
        await session.commit()
    logger.info("Seed complete: %d new, %d updated", created, len(rows) - created)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--enrich", action="store_true", help="fetch full metadata from yfinance")
    asyncio.run(seed(parser.parse_args().enrich))
