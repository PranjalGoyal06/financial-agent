"""Track-record scoring: the math, checked against hand-computed values."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from app.market_data.schemas import HistoricalBar
from app.models import RecommendationLogModel
from app.research.scoring import (
    add_months,
    aggregate_by_verdict,
    aggregate_overall,
    calibration,
    close_on_or_before,
    history_period,
    horizon_outcome,
    latest_per_day,
    score_verdict,
    stance,
)


def _bars(closes: dict[date, float]) -> list[HistoricalBar]:
    return [
        HistoricalBar(date=d, open=c, high=c, low=c, close=c, volume=1)
        for d, c in sorted(closes.items())
    ]


# Stock: 100 → 110 one month later → 90 three months later.
STOCK = _bars({
    date(2026, 1, 14): 98.0,
    date(2026, 1, 15): 100.0,
    date(2026, 1, 16): 101.0,
    date(2026, 2, 13): 110.0,  # Friday; 15 Feb is a Sunday
    date(2026, 4, 15): 90.0,
})
# Nifty: 20000 → 21000 → 19000.
NIFTY = _bars({
    date(2026, 1, 14): 19900.0,
    date(2026, 1, 15): 20000.0,
    date(2026, 1, 16): 20100.0,
    date(2026, 2, 13): 21000.0,
    date(2026, 4, 15): 19000.0,
})
AS_OF = date(2026, 6, 30)


def _row(rec: str, on: date = date(2026, 1, 15), confidence: int | None = 70, **kw) -> RecommendationLogModel:
    return RecommendationLogModel(
        id=kw.pop("id", f"id-{rec}-{on}"),
        run_id="run",
        ticker=kw.pop("ticker", "TEST.NS"),
        recommendation=rec,
        confidence_score=confidence,
        price_at_recommendation=kw.pop("price", None),
        recommended_on=on,
        created_at=kw.pop("created_at", datetime(2026, 1, 15, tzinfo=timezone.utc)),
    )


@pytest.mark.parametrize(
    ("start", "months", "expected"),
    [
        (date(2026, 1, 15), 1, date(2026, 2, 15)),
        (date(2026, 1, 31), 1, date(2026, 2, 28)),
        (date(2028, 1, 31), 1, date(2028, 2, 29)),
        (date(2026, 8, 31), 6, date(2027, 2, 28)),
        (date(2026, 11, 30), 3, date(2027, 2, 28)),
    ],
)
def test_add_months_clamps_to_month_end(start, months, expected):
    assert add_months(start, months) == expected


@pytest.mark.parametrize(
    ("rec", "expected"),
    [
        ("buy", "bullish"), ("add", "bullish"), ("strong_buy", "bullish"),
        ("sell", "bearish"), ("reduce", "bearish"), ("strong_sell", "bearish"), ("avoid", "bearish"),
        ("hold", "neutral"), ("no_action", "neutral"),
        ("watch", "unscored"), ("insufficient_data", "unscored"),
    ],
)
def test_stance(rec, expected):
    assert stance(rec) == expected


def test_close_on_or_before_uses_prior_trading_day():
    assert close_on_or_before(STOCK, date(2026, 2, 15)).close == 110.0
    assert close_on_or_before(STOCK, date(2026, 1, 15)).close == 100.0
    assert close_on_or_before(STOCK, date(2026, 1, 1)) is None


def test_buy_one_and_three_month_outcomes():
    v = score_verdict(_row("buy"), STOCK, NIFTY, AS_OF)
    one, three = v.outcomes
    # 1m: stock 100→110 = +10%, Nifty 20000→21000 = +5%, excess +5 → right.
    assert (one.months, one.start_date, one.end_date) == (1, date(2026, 1, 15), date(2026, 2, 13))
    assert one.stock_return_pct == pytest.approx(10.0)
    assert one.benchmark_return_pct == pytest.approx(5.0)
    assert one.excess_return_pct == pytest.approx(5.0)
    assert one.correct is True
    # 3m: stock 100→90 = −10%, Nifty 20000→19000 = −5%, excess −5 → wrong.
    assert three.stock_return_pct == pytest.approx(-10.0)
    assert three.benchmark_return_pct == pytest.approx(-5.0)
    assert three.excess_return_pct == pytest.approx(-5.0)
    assert three.correct is False
    # 6m target is 15 Jul, after AS_OF: not scored.
    assert [o.months for o in v.outcomes] == [1, 3]


def test_sell_is_right_when_it_lags_the_index():
    one, three = score_verdict(_row("sell"), STOCK, NIFTY, AS_OF).outcomes
    assert one.correct is False
    assert three.correct is True


def test_hold_is_right_inside_the_band():
    # Stock +2% vs Nifty 0% at 1m: inside the 3% band.
    stock = _bars({date(2026, 3, 2): 100.0, date(2026, 4, 2): 102.0})
    nifty = _bars({date(2026, 3, 2): 20000.0, date(2026, 4, 2): 20000.0})
    (one,) = score_verdict(_row("hold", on=date(2026, 3, 2)), stock, nifty, AS_OF).outcomes
    assert one.excess_return_pct == pytest.approx(2.0)
    assert one.correct is True
    # The +5% excess in the shared series is outside the 3% band at 1m, but inside 5% at 3m.
    one, three = score_verdict(_row("hold"), STOCK, NIFTY, AS_OF).outcomes
    assert one.correct is False
    assert three.correct is True


def test_watch_has_returns_but_no_judgement():
    one, _ = score_verdict(_row("watch"), STOCK, NIFTY, AS_OF).outcomes
    assert one.excess_return_pct == pytest.approx(5.0)
    assert one.correct is None


def test_weekend_verdict_enters_at_previous_close():
    # Saturday 17 Jan: entry is Friday 16 Jan (101 / 20100).
    one = horizon_outcome(date(2026, 1, 17), 1, STOCK, NIFTY, "bullish", AS_OF)
    assert one.start_date == date(2026, 1, 16)
    assert one.stock_return_pct == pytest.approx((110 / 101 - 1) * 100, abs=1e-4)
    assert one.benchmark_return_pct == pytest.approx((21000 / 20100 - 1) * 100, abs=1e-4)


def test_logged_quote_does_not_affect_returns():
    # A pre-split quote of 2000 is logged; returns still come from the adjusted series.
    one, _ = score_verdict(_row("buy", price=Decimal("2000")), STOCK, NIFTY, AS_OF).outcomes
    assert one.stock_return_pct == pytest.approx(10.0)


def test_stale_exit_price_is_not_used():
    # History stops in mid-February: the 3m exit (15 Apr) would be two months stale.
    stock = [b for b in STOCK if b.date <= date(2026, 2, 13)]
    assert [o.months for o in score_verdict(_row("buy"), stock, NIFTY, AS_OF).outcomes] == [1]


def test_missing_history_is_noted_not_raised():
    v = score_verdict(_row("buy"), None, NIFTY, AS_OF)
    assert v.outcomes == []
    assert v.note


def test_nothing_elapsed_yet():
    v = score_verdict(_row("buy", on=date(2026, 6, 20)), STOCK, NIFTY, AS_OF)
    assert v.outcomes == [] and v.note is None


def test_aggregates_hand_computed():
    # Buy A: 1m excess +5 (right). Buy B: 1m excess −3 (wrong). Sell C: 1m excess −4 (right).
    stock_b = _bars({date(2026, 1, 15): 100.0, date(2026, 2, 13): 102.0})
    stock_c = _bars({date(2026, 1, 15): 100.0, date(2026, 2, 13): 101.0})
    a = score_verdict(_row("buy", confidence=75, id="a"), STOCK, NIFTY, date(2026, 3, 1))
    b = score_verdict(_row("buy", confidence=55, id="b"), stock_b, NIFTY, date(2026, 3, 1))
    c = score_verdict(_row("sell", confidence=72, id="c"), stock_c, NIFTY, date(2026, 3, 1))

    stats = {(s.recommendation, s.months): s for s in aggregate_by_verdict([a, b, c])}
    buy = stats[("buy", 1)]
    assert (buy.scored, buy.hits, buy.hit_rate) == (2, 1, 0.5)
    assert buy.mean_return_pct == pytest.approx(6.0)  # (10 + 2) / 2
    assert buy.mean_excess_pct == pytest.approx(1.0)  # (5 − 3) / 2
    sell = stats[("sell", 1)]
    assert (sell.scored, sell.hits, sell.hit_rate) == (1, 1, 1.0)
    assert sell.mean_excess_pct == pytest.approx(-4.0)

    overall = {s.months: s for s in aggregate_overall([a, b, c])}
    assert (overall[1].scored, overall[1].hits) == (3, 2)
    assert overall[1].hit_rate == pytest.approx(0.6667)
    assert overall[3].scored == 0 and overall[3].hit_rate is None

    cal = {(r.low, r.months): r for r in calibration([a, b, c])}
    assert (cal[(70, 1)].scored, cal[(70, 1)].hits, cal[(70, 1)].hit_rate) == (2, 2, 1.0)
    assert (cal[(50, 1)].scored, cal[(50, 1)].hits, cal[(50, 1)].hit_rate) == (1, 0, 0.0)
    assert cal[(80, 1)].hit_rate is None


def test_latest_per_day_keeps_the_last_call():
    early = _row("hold", id="early", created_at=datetime(2026, 1, 15, 9, tzinfo=timezone.utc))
    late = _row("buy", id="late", created_at=datetime(2026, 1, 15, 15, tzinfo=timezone.utc))
    other = _row("sell", id="other", ticker="OTHER.NS")
    kept = {r.id for r in latest_per_day([early, late, other])}
    assert kept == {"late", "other"}


def test_history_period_covers_oldest_verdict():
    as_of = date(2026, 12, 7)
    assert history_period(date(2026, 6, 1), as_of) == "1y"
    assert history_period(date(2025, 6, 1), as_of) == "2y"
    assert history_period(date(2016, 1, 1), as_of) == "max"
