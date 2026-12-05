"""FIFO lot matching: sells, oversells and splits."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from app.portfolio.fifo import match_fifo


@dataclass
class T:
    canonical_ticker: str
    trade_type: str
    quantity: Decimal
    price: Decimal
    trade_date: date | None
    order_execution_time: datetime | None = None


def t(kind, qty, price, d, ticker="INFY"):
    return T(ticker, kind, Decimal(qty), Decimal(price), d)


def test_partial_sell_consumes_oldest_lot_first():
    res = match_fifo([
        t("buy", 10, 100, date(2026, 1, 1)),
        t("buy", 10, 120, date(2026, 2, 1)),
        t("sell", 15, 130, date(2026, 3, 1)),
    ])
    # 10 * (130-100) + 5 * (130-120)
    assert res.realized_pnl == Decimal(350)
    [lot] = res.open_lots["INFY"]
    assert (lot.qty, lot.price, lot.trade_date) == (Decimal(5), Decimal(120), date(2026, 2, 1))
    assert res.warnings == []


def test_trades_are_sorted_before_matching():
    res = match_fifo([
        t("sell", 5, 150, date(2026, 3, 1)),
        t("buy", 5, 100, date(2026, 1, 1)),
    ])
    assert res.realized_pnl == Decimal(250)
    assert "INFY" not in res.open_lots


def test_oversell_is_reported_not_silently_dropped():
    res = match_fifo([
        t("buy", 5, 100, date(2026, 1, 1)),
        t("sell", 8, 110, date(2026, 2, 1)),
    ])
    assert res.realized_pnl == Decimal(50)  # only the 5 matched shares
    assert len(res.warnings) == 1 and "3" in res.warnings[0]
    assert "INFY" not in res.open_lots


def test_split_between_buy_and_sell_preserves_cost_basis():
    res = match_fifo(
        [t("buy", 10, 100, date(2026, 1, 1)), t("sell", 5, 60, date(2026, 3, 1))],
        splits={"INFY": [(date(2026, 2, 1), Decimal(2))]},
    )
    # after 2:1 split: 20 @ 50; selling 5 @ 60 realizes 5 * 10
    assert res.realized_pnl == Decimal(50)
    [lot] = res.open_lots["INFY"]
    assert (lot.qty, lot.price) == (Decimal(15), Decimal(50))


def test_split_after_last_trade_still_applies():
    res = match_fifo([t("buy", 10, 100, date(2026, 1, 1))], splits={"INFY": [(date(2026, 6, 1), Decimal(5))]})
    [lot] = res.open_lots["INFY"]
    assert (lot.qty, lot.price) == (Decimal(50), Decimal(20))


def test_tickers_are_independent():
    res = match_fifo([
        t("buy", 1, 10, date(2026, 1, 1), "A"),
        t("buy", 1, 20, date(2026, 1, 1), "B"),
        t("sell", 1, 15, date(2026, 1, 2), "A"),
    ])
    assert res.realized_pnl == Decimal(5)
    assert set(res.open_lots) == {"B"}
