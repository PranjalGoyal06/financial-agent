"""Hand-computed checks for the deterministic quant and TA layer."""
from __future__ import annotations

import math
from datetime import date, timedelta

import pytest
from app.market_data.schemas import HistoricalBar
from app.quant import lib as q
from app.ta import lib as ta

D0 = date(2026, 1, 1)


def bars(closes, highs=None, lows=None):
    highs = highs or closes
    lows = lows or closes
    return [
        HistoricalBar(date=D0 + timedelta(days=i), open=c, high=h, low=lo, close=c, volume=0)
        for i, (c, h, lo) in enumerate(zip(closes, highs, lows))
    ]


# ── TA ─────────────────────────────────────────────────────────────────────────

def test_sma_warmup_and_values():
    assert ta.compute_sma(bars([1, 2, 3, 4, 5]), 3) == [None, None, 2, 3, 4]


def test_ema_seeded_from_sma():
    # k = 0.5; seed = mean(1,2,3) = 2; then 4*.5+2*.5 = 3; 5*.5+3*.5 = 4
    assert ta.compute_ema(bars([1, 2, 3, 4, 5]), 3) == [None, None, 2, 3, 4]


def test_rsi_wilder_smoothing():
    # deltas +1,-1,+1; seed avg gain = avg loss = 0.5 -> RSI 50
    # next: ag = (0.5+1)/2 = .75, al = (0.5+0)/2 = .25 -> RS 3 -> RSI 75
    assert ta.compute_rsi(bars([1, 2, 1, 2]), 2) == [None, None, 50, 75]


def test_rsi_is_100_without_losses():
    assert ta.compute_rsi(bars([1, 2, 3, 4]), 2)[-1] == 100


def test_sma_propagates_invalid_close_as_none():
    assert ta.compute_sma(bars([1, float("nan"), 3, 4]), 2) == [None, None, None, 3.5]


# ── Quant ──────────────────────────────────────────────────────────────────────

def test_simple_and_log_returns():
    assert q.compute_returns(bars([100, 110]), "simple") == pytest.approx(0.10)
    assert q.compute_returns(bars([100, 110]), "log") == pytest.approx([math.log(1.1)])


def test_cagr_over_exactly_one_trading_year():
    closes = [100.0] * 252 + [121.0]  # 252 intervals = 1 year
    assert q.compute_returns(bars(closes), "cagr") == pytest.approx(0.21)


def test_volatility_is_sample_std_of_log_returns_annualised():
    # log returns ln(1.1), ln(0.9); sample std * sqrt(252)
    assert q.compute_volatility(bars([100, 110, 99])) == pytest.approx(2.2525229699)


def test_sharpe_with_zero_risk_free_rate():
    assert q.compute_sharpe_ratio(bars([100, 110, 99]), risk_free_rate=0.0) == pytest.approx(-0.5621884147)


def test_max_drawdown_uses_high_to_later_low():
    b = bars([10, 11, 7, 12], highs=[10, 12, 11, 13], lows=[9, 11, 6, 12])
    dd, peak, trough = q.compute_max_drawdown(b)
    assert dd == pytest.approx(-0.5)  # (6 - 12) / 12
    assert (peak, trough) == (D0 + timedelta(days=1), D0 + timedelta(days=2))


def test_52w_distance():
    b = bars([100, 120, 90, 108], highs=[100, 125, 95, 110], lows=[95, 115, 80, 100])
    out = q.compute_52w_distance(b)
    assert out["high_52w"] == 125 and out["low_52w"] == 80
    assert out["pct_from_high"] == pytest.approx((108 - 125) / 125)
    assert out["pct_from_low"] == pytest.approx((108 - 80) / 80)


def test_correlation_matrix_perfect_and_inverse():
    a = [100 * (1.01 if i % 2 else 0.99) ** i for i in range(30)]
    b_same = [2 * x for x in a]          # identical log returns -> +1
    b_inv = [10_000 / x for x in a]      # negated log returns -> -1
    m = q.compute_correlation_matrix({"A": bars(a), "B": bars(b_same), "C": bars(b_inv)})
    assert m["A"]["A"] == 1.0
    assert m["A"]["B"] == pytest.approx(1.0)
    assert m["A"]["C"] == pytest.approx(-1.0)


def test_correlation_needs_ten_overlapping_days():
    m = q.compute_correlation_matrix({"A": bars([1, 2, 3, 4, 5]), "B": bars([5, 4, 3, 2, 1])})
    assert m["A"]["B"] is None
