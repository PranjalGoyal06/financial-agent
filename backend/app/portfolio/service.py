from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.instruments.resolver import ensure_instrument
from app.market_data.service import market_data
from app.models import HoldingModel, PortfolioImportModel
from app.portfolio import repository as repo
from app.portfolio.fifo import Splits, match_fifo
from app.portfolio_parser import CsvFieldError, parse_portfolio_csv


class PortfolioValidationError(Exception):
    def __init__(self, errors: list[CsvFieldError]) -> None:
        self.errors = errors
        super().__init__("Portfolio CSV failed validation.")

    def as_response(self) -> dict[str, Any]:
        return {
            "message": "Portfolio CSV failed validation.",
            "errors": [error.as_dict() for error in self.errors],
        }


async def replace_portfolio_from_csv(
    session: AsyncSession,
    *,
    user_id: str,
    csv_text: str,
    source_filename: str | None,
) -> dict[str, Any]:
    result = parse_portfolio_csv(csv_text)
    if result.errors:
        raise PortfolioValidationError(result.errors)

    # Fetched before the transaction so slow lookups don't hold it open.
    splits, split_warnings = await _split_history(
        list(dict.fromkeys(t.canonical_ticker for t in result.holdings))
    )

    async with session.begin():
        portfolio = await repo.ensure_default_portfolio(session, user_id)
        portfolio_import = PortfolioImportModel(
            portfolio_id=portfolio.id,
            source_filename=source_filename,
            status="completed",
            imported_count=len(result.holdings),
            rejected_count=0,
        )
        session.add(portfolio_import)
        await session.flush()

        await repo.delete_holdings(session, portfolio.id)
        
        fifo = match_fifo(result.holdings, splits)
        first_trade = {}
        for trade in result.holdings:
            first_trade.setdefault(trade.canonical_ticker, trade)

        holding_models = []
        for ticker, lots in fifo.open_lots.items():
            trade = first_trade[ticker]
            total_qty = sum((lot.qty for lot in lots), Decimal("0"))
            if total_qty <= 0:
                continue
            total_cost = sum((lot.qty * lot.price for lot in lots), Decimal("0"))
            await ensure_instrument(session, ticker)
            holding_models.append(
                HoldingModel(
                    portfolio_id=portfolio.id,
                    import_id=portfolio_import.id,
                    raw_ticker=trade.raw_ticker,
                    canonical_ticker=ticker,
                    exchange=trade.exchange,
                    asset_class=_infer_asset_class(trade.isin),
                    quantity=total_qty,
                    avg_cost=total_cost / total_qty,
                    currency="INR",
                    # Oldest lot still held, not the first trade ever made.
                    purchase_date=lots[0].trade_date,
                )
            )

        session.add_all(holding_models)
        portfolio.realized_pnl = fifo.realized_pnl
        portfolio.updated_at = datetime.now(timezone.utc)

    return {
        "import_id": portfolio_import.id,
        "imported_count": len(result.holdings),
        "holdings": [_holding_response(holding) for holding in holding_models],
        "warnings": split_warnings + fifo.warnings,
    }


async def _split_history(tickers: list[str]) -> tuple[Splits, list[str]]:
    """Split and bonus history per ticker, so lots bought before one are adjusted.

    A lookup that fails leaves that ticker unadjusted and says so, rather than
    failing the import.
    """
    md = market_data()
    results = await asyncio.gather(*(md.get_splits(t) for t in tickers), return_exceptions=True)
    splits: Splits = {}
    warnings: list[str] = []
    for ticker, res in zip(tickers, results):
        if isinstance(res, BaseException):
            if not isinstance(res, Exception):
                raise res
            warnings.append(
                f"{ticker}: could not check for splits or bonus issues ({type(res).__name__}); "
                "quantities assume there were none."
            )
        elif res.splits:
            splits[ticker] = [(e.date, Decimal(str(e.ratio))) for e in res.splits]
    return splits, warnings


async def get_portfolio(session: AsyncSession, *, user_id: str) -> dict[str, Any]:
    async with session.begin():
        portfolio = await repo.ensure_default_portfolio(session, user_id)
        holdings = await repo.list_holdings(session, portfolio.id)

    return {
        "user_id": user_id,
        "portfolio_id": portfolio.id,
        "holdings": [_holding_response(holding) for holding in holdings],
        "total_holdings": len(holdings),
        "realized_pnl": _decimal_number(portfolio.realized_pnl),
        "updated_at": portfolio.updated_at.isoformat(),
    }


async def get_ticker_recommendation(session: AsyncSession, ticker: str) -> dict | None:
    """The latest research verdict for a ticker, or None if it was never researched."""
    artifact = await repo.latest_ticker_artifact(session, ticker)
    if artifact is None:
        return None
    meta = artifact.meta
    return {
        "ticker": ticker,
        "recommendation": meta.get("recommendation"),
        "confidence_score": meta.get("confidence_score"),
        "last_updated": artifact.created_at,
        "run_id": artifact.source_ref_id,
    }


async def _quote_with_sparkline(symbol: str) -> dict[str, Any]:
    md = market_data()
    try:
        quote = (await md.get_quote(symbol)).model_dump(mode="json")
    except Exception as exc:
        return {"error": str(exc)}
    try:
        hist = await md.get_historical(symbol, "1mo", "1d")
        quote["sparkline"] = [round(float(b.close), 2) for b in hist.bars]
    except Exception:
        quote["sparkline"] = []
    return quote


def _priced_tickers(holdings: list[dict[str, Any]]) -> list[str]:
    return list(dict.fromkeys(
        h["canonical_ticker"] for h in holdings
        if h.get("canonical_ticker") and h.get("asset_class") in ("equity", "etf")
    ))


async def get_portfolio_quotes(session: AsyncSession, *, user_id: str) -> dict[str, Any]:
    holdings = (await get_portfolio(session, user_id=user_id))["holdings"]
    tickers = _priced_tickers(holdings)
    results = await asyncio.gather(*(_quote_with_sparkline(t) for t in tickers))
    return dict(zip(tickers, results))


async def get_valued_portfolio(session: AsyncSession, *, user_id: str) -> dict[str, Any]:
    """Holdings with market value, unrealised P&L and the latest research verdict."""
    data = await get_portfolio(session, user_id=user_id)
    holdings = data["holdings"]
    realized = float(data.get("realized_pnl", 0))
    tickers = _priced_tickers(holdings)

    quotes = dict(zip(tickers, await asyncio.gather(*(_quote_with_sparkline(t) for t in tickers))))
    recs = {t: await get_ticker_recommendation(session, t) for t in tickers}

    total_value = total_invested = 0.0
    rows = []
    for h in holdings:
        ticker = h.get("canonical_ticker")
        price = quotes.get(ticker, {}).get("price")
        rec = recs.get(ticker) or {}
        qty, avg_cost = float(h.get("quantity", 0)), float(h.get("avg_cost", 0))
        invested = qty * avg_cost
        market_value = pnl_pct = None
        if price is not None:
            market_value = qty * float(price)
            if invested > 0:
                pnl_pct = (market_value - invested) / invested * 100
            total_value += market_value
            total_invested += invested
        rows.append({
            **h,
            "market_value": market_value,
            "unrealized_pnl_pct": pnl_pct,
            "recommendation": rec.get("recommendation"),
            "confidence_score": rec.get("confidence_score"),
            "last_updated": rec["last_updated"].isoformat() if rec.get("last_updated") else None,
            "run_id": rec.get("run_id"),
        })

    return {
        "summary": {
            "total_market_value": total_value,
            "total_unrealized_pnl": total_value - total_invested if total_invested > 0 else 0.0,
            "realized_pnl": realized,
        },
        "holdings": rows,
    }


def _holding_response(holding: HoldingModel) -> dict[str, Any]:
    return {
        "id": holding.id,
        "raw_ticker": holding.raw_ticker,
        "canonical_ticker": holding.canonical_ticker,
        "exchange": holding.exchange,
        "asset_class": holding.asset_class,
        "quantity": _decimal_number(holding.quantity),
        "avg_cost": _decimal_number(holding.avg_cost),
        "currency": holding.currency,
        "purchase_date": holding.purchase_date.isoformat()
        if holding.purchase_date
        else None,
        "created_at": holding.created_at.isoformat(),
    }


def _decimal_number(value: Decimal) -> int | float:
    if value == value.to_integral_value():
        return int(value)
    return float(value)


# ISIN prefix classification:
#   INE* → corporate equity (NSE/BSE listed shares)
#   INF* → investment funds (exchange-traded ETFs / MFs)
# Anything else (no ISIN, unknown prefix) defaults to "equity" conservatively.
_ISIN_PREFIX_ASSET_CLASS: dict[str, str] = {
    "INE": "equity",
    "INF": "etf",
}


def _infer_asset_class(isin: str) -> str:
    prefix = (isin or "")[:3].upper()
    return _ISIN_PREFIX_ASSET_CLASS.get(prefix, "equity")
