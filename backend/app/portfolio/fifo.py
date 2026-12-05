"""FIFO lot matching for a tradebook.

Pure functions only, so the cost-basis rules can be unit-tested without a database.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol


class Trade(Protocol):
    canonical_ticker: str
    trade_type: str
    quantity: Decimal
    price: Decimal
    trade_date: date | None
    order_execution_time: datetime | None


@dataclass
class Lot:
    qty: Decimal
    price: Decimal
    trade_date: date | None


@dataclass
class FifoResult:
    open_lots: dict[str, list[Lot]]
    realized_pnl: Decimal
    # Sells for more shares than were held (e.g. shares bought before the
    # tradebook starts). The unmatched quantity has no known cost basis, so it is
    # excluded from realized P&L and reported instead of being silently dropped.
    warnings: list[str] = field(default_factory=list)


# A split of ratio r on date d multiplies the quantity of lots bought before d
# by r and divides their price by r, so cost basis is unchanged.
Splits = dict[str, list[tuple[date, Decimal]]]


def _sort_key(trade: Trade) -> tuple[date, datetime]:
    return (trade.trade_date or date.min, trade.order_execution_time or datetime.min)


def _apply_splits(lots: list[Lot], splits: list[tuple[date, Decimal]], upto: date | None) -> list[tuple[date, Decimal]]:
    """Apply every pending split dated on or before ``upto``; return the rest."""
    remaining = []
    for split_date, ratio in splits:
        if upto is None or split_date <= upto:
            for lot in lots:
                if lot.trade_date is None or lot.trade_date < split_date:
                    lot.qty *= ratio
                    lot.price /= ratio
        else:
            remaining.append((split_date, ratio))
    return remaining


def match_fifo(trades: list[Trade], splits: Splits | None = None) -> FifoResult:
    lots_by_ticker: dict[str, list[Lot]] = defaultdict(list)
    pending_splits = {t: sorted(s) for t, s in (splits or {}).items()}
    realized = Decimal("0")
    warnings: list[str] = []

    for trade in sorted(trades, key=_sort_key):
        ticker = trade.canonical_ticker
        lots = lots_by_ticker[ticker]
        if ticker in pending_splits:
            pending_splits[ticker] = _apply_splits(lots, pending_splits[ticker], trade.trade_date)

        if trade.trade_type == "buy":
            lots.append(Lot(qty=trade.quantity, price=trade.price, trade_date=trade.trade_date))
            continue
        if trade.trade_type != "sell":
            continue

        to_sell = trade.quantity
        while to_sell > 0 and lots:
            lot = lots[0]
            matched = min(lot.qty, to_sell)
            realized += matched * (trade.price - lot.price)
            lot.qty -= matched
            to_sell -= matched
            if lot.qty == 0:
                lots.pop(0)
        if to_sell > 0:
            warnings.append(
                f"{ticker}: sold {to_sell} more shares than held on {trade.trade_date}; "
                "excluded from realized P&L (no cost basis in the tradebook)."
            )

    for ticker, remaining in pending_splits.items():
        _apply_splits(lots_by_ticker[ticker], remaining, None)

    open_lots = {t: lots for t, lots in lots_by_ticker.items() if lots}
    return FifoResult(open_lots=open_lots, realized_pnl=realized, warnings=warnings)
