"""Recommendation track record (Phase 5a).

Every ticker verdict a research run produces is logged with the date and the
price at that moment, so it can be scored against later prices.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.market_data.service import market_data
from app.models import RecommendationLogModel

logger = logging.getLogger(__name__)


async def _price(ticker: str) -> tuple[Decimal | None, str | None]:
    try:
        quote = await market_data().get_quote(ticker)
    except Exception as exc:  # a missing quote must never fail the run
        logger.warning("No quote for %s when logging recommendation: %s", ticker, exc)
        return None, None
    price = getattr(quote, "price", None)
    return (Decimal(str(price)) if price is not None else None), getattr(quote, "currency", None) or "INR"


async def fetch_prices(tickers: list[str]) -> dict[str, tuple[Decimal | None, str | None]]:
    results = await asyncio.gather(*(_price(t) for t in tickers))
    return dict(zip(tickers, results))


def build_log_rows(
    run_id: str,
    syntheses: dict[str, Any],
    prices: dict[str, tuple[Decimal | None, str | None]],
    *,
    on: date | None = None,
) -> list[RecommendationLogModel]:
    on = on or date.today()
    rows = []
    for ticker, synth in syntheses.items():
        price, currency = prices.get(ticker, (None, None))
        rows.append(
            RecommendationLogModel(
                run_id=run_id,
                ticker=ticker,
                recommendation=synth.recommendation,
                confidence_score=getattr(synth, "confidence_score", None),
                # Null until a deterministic valuation tool supplies one with a
                # stated basis; model-written price targets are never logged.
                target_price=None,
                price_at_recommendation=price,
                currency=currency,
                recommended_on=on,
            )
        )
    return rows


async def log_recommendations(
    session: AsyncSession,
    run_id: str,
    syntheses: dict[str, Any],
    prices: dict[str, tuple[Decimal | None, str | None]],
) -> int:
    rows = build_log_rows(run_id, syntheses, prices)
    session.add_all(rows)
    return len(rows)
