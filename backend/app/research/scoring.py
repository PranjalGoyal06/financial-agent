"""Score logged research verdicts against what the market did next.

Deterministic and LLM-free. For each verdict in ``recommendation_log`` it
measures the stock's return over 1, 3 and 6 months (only horizons that have
fully elapsed), the Nifty 50 return over the same window, and the excess
between them, then judges the call right or wrong. The rule is recorded in
``docs/DECISIONS.md``.

Both legs of every return come from the same split-adjusted daily series, so a
split or bonus issue between the two dates cannot distort the result. The
logged ``price_at_recommendation`` is an unadjusted quote and is shown for
reference only.
"""
from __future__ import annotations

import asyncio
import bisect
import calendar
import logging
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.market_data.schemas import HistoricalBar
from app.market_data.service import market_data
from app.models import RecommendationLogModel

logger = logging.getLogger(__name__)

BENCHMARK = "^NSEI"
HORIZONS_MONTHS: tuple[int, ...] = (1, 3, 6)
# A hold is right when the stock stays within this band of the index (percent).
# Roughly 3% x sqrt(months): the band widens as dispersion grows with time.
HOLD_BAND_PCT: dict[int, float] = {1: 3.0, 3: 5.0, 6: 7.0}
# Confidence buckets for calibration, as inclusive (low, high) bounds.
CONFIDENCE_BUCKETS: tuple[tuple[int, int], ...] = ((0, 49), (50, 59), (60, 69), (70, 79), (80, 100))
# A close older than this before the entry or exit date is treated as missing
# (stale data, suspended or delisted stock) rather than silently used.
MAX_GAP_DAYS = 7
# yfinance periods, smallest first, with the days each one covers.
_PERIODS: tuple[tuple[str, int], ...] = (("1y", 365), ("2y", 730), ("5y", 1826), ("10y", 3652))

Stance = Literal["bullish", "neutral", "bearish", "unscored"]


# ── Response models ──────────────────────────────────────────────────────────


class HorizonOutcome(BaseModel):
    months: int
    start_date: date = Field(description="Trading day whose close is the entry price")
    end_date: date = Field(description="Trading day whose close is the exit price")
    stock_return_pct: float
    benchmark_return_pct: float
    excess_return_pct: float = Field(description="Stock return minus benchmark return, in percentage points")
    correct: bool | None = Field(description="Whether the call was right; null for verdicts that make no directional claim")


class ScoredVerdict(BaseModel):
    id: str
    run_id: str
    ticker: str
    recommendation: str
    stance: Stance
    confidence_score: int | None
    recommended_on: date
    price_at_recommendation: float | None = Field(description="Quote logged with the verdict (unadjusted, for reference)")
    outcomes: list[HorizonOutcome]
    note: str | None = Field(default=None, description="Why some horizons could not be scored")


class VerdictHorizonStats(BaseModel):
    recommendation: str
    months: int
    scored: int = Field(description="Verdicts with an outcome at this horizon")
    hits: int
    hit_rate: float | None = Field(description="hits / scored, 0-1; null when nothing is judged right or wrong")
    mean_return_pct: float | None
    mean_excess_pct: float | None


class CalibrationRow(BaseModel):
    low: int
    high: int
    months: int
    scored: int
    hits: int
    hit_rate: float | None


class TickerRecordSummary(BaseModel):
    ticker: str
    verdicts: int
    latest_recommendation: str
    latest_on: date


class TrackRecordSummary(BaseModel):
    as_of: date
    benchmark: str
    horizons: list[int]
    total_verdicts: int
    by_verdict: list[VerdictHorizonStats]
    overall: list[VerdictHorizonStats] = Field(description="All directional calls together, one row per horizon")
    calibration: list[CalibrationRow]
    tickers: list[TickerRecordSummary]


class TickerTrackRecord(BaseModel):
    ticker: str
    as_of: date
    benchmark: str
    verdicts: list[ScoredVerdict]
    by_verdict: list[VerdictHorizonStats]


# ── Pure scoring ─────────────────────────────────────────────────────────────


def stance(recommendation: str) -> Stance:
    """Which way a verdict points. Unknown labels are matched by keyword."""
    r = recommendation.strip().lower()
    if r in {"buy", "add", "strong_buy", "accumulate"} or "buy" in r:
        return "bullish"
    if r in {"reduce", "sell", "strong_sell", "avoid", "exit"} or "sell" in r or "avoid" in r:
        return "bearish"
    if r in {"hold", "no_action"}:
        return "neutral"
    return "unscored"  # watch, insufficient_data: no claim about relative performance


def is_correct(verdict_stance: Stance, excess_pct: float, months: int) -> bool | None:
    if verdict_stance == "bullish":
        return excess_pct > 0
    if verdict_stance == "bearish":
        return excess_pct < 0
    if verdict_stance == "neutral":
        return abs(excess_pct) <= HOLD_BAND_PCT[months]
    return None


def add_months(d: date, months: int) -> date:
    """Same day ``months`` later, clamped to the month's last day (31 Jan + 1 → 28/29 Feb)."""
    total = d.month - 1 + months
    year, month = d.year + total // 12, total % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def close_on_or_before(bars: Sequence[HistoricalBar], day: date) -> HistoricalBar | None:
    """Last bar on or before ``day``; ``bars`` must be sorted by date."""
    i = bisect.bisect_right([b.date for b in bars], day)
    return bars[i - 1] if i else None


def _pct(start: float, end: float) -> float:
    return (end / start - 1.0) * 100.0


def horizon_outcome(
    recommended_on: date,
    months: int,
    stock: Sequence[HistoricalBar],
    benchmark: Sequence[HistoricalBar],
    verdict_stance: Stance,
    as_of: date,
) -> HorizonOutcome | None:
    """Outcome at one horizon, or None if it has not elapsed or prices are missing.

    Entry is the last close on or before the verdict date (the price available
    when it was made); exit is the last close on or before the horizon date.
    Either close may be at most MAX_GAP_DAYS old.
    """
    target = add_months(recommended_on, months)
    if target > as_of:
        return None
    s0, s1 = close_on_or_before(stock, recommended_on), close_on_or_before(stock, target)
    b0, b1 = close_on_or_before(benchmark, recommended_on), close_on_or_before(benchmark, target)
    if not (s0 and s1 and b0 and b1) or s1.date <= s0.date or b1.date <= b0.date:
        return None
    if any((day - bar.date).days > MAX_GAP_DAYS for day, bar in ((recommended_on, s0), (target, s1), (recommended_on, b0), (target, b1))):
        return None
    stock_ret, bench_ret = _pct(s0.close, s1.close), _pct(b0.close, b1.close)
    excess = stock_ret - bench_ret
    return HorizonOutcome(
        months=months,
        start_date=s0.date,
        end_date=s1.date,
        stock_return_pct=round(stock_ret, 4),
        benchmark_return_pct=round(bench_ret, 4),
        excess_return_pct=round(excess, 4),
        correct=is_correct(verdict_stance, excess, months),
    )


def score_verdict(
    row: RecommendationLogModel,
    stock: Sequence[HistoricalBar] | None,
    benchmark: Sequence[HistoricalBar] | None,
    as_of: date,
) -> ScoredVerdict:
    verdict_stance = stance(row.recommendation)
    outcomes: list[HorizonOutcome] = []
    note = None
    if stock is None or benchmark is None:
        note = "No price history available."
    else:
        for months in HORIZONS_MONTHS:
            outcome = horizon_outcome(row.recommended_on, months, stock, benchmark, verdict_stance, as_of)
            if outcome:
                outcomes.append(outcome)
        if not outcomes and add_months(row.recommended_on, HORIZONS_MONTHS[0]) <= as_of:
            note = "Price history does not cover this verdict."
    price = row.price_at_recommendation
    return ScoredVerdict(
        id=row.id,
        run_id=row.run_id,
        ticker=row.ticker,
        recommendation=row.recommendation,
        stance=verdict_stance,
        confidence_score=row.confidence_score,
        recommended_on=row.recommended_on,
        price_at_recommendation=float(price) if price is not None else None,
        outcomes=outcomes,
        note=note,
    )


def _stats(recommendation: str, months: int, outcomes: list[HorizonOutcome]) -> VerdictHorizonStats:
    judged = [o for o in outcomes if o.correct is not None]
    hits = sum(1 for o in judged if o.correct)
    n = len(outcomes)
    return VerdictHorizonStats(
        recommendation=recommendation,
        months=months,
        scored=n,
        hits=hits,
        hit_rate=round(hits / len(judged), 4) if judged else None,
        mean_return_pct=round(sum(o.stock_return_pct for o in outcomes) / n, 4) if n else None,
        mean_excess_pct=round(sum(o.excess_return_pct for o in outcomes) / n, 4) if n else None,
    )


def aggregate_by_verdict(verdicts: Iterable[ScoredVerdict]) -> list[VerdictHorizonStats]:
    """Hit rate and mean excess for each recommendation label and horizon."""
    groups: dict[tuple[str, int], list[HorizonOutcome]] = defaultdict(list)
    for v in verdicts:
        for o in v.outcomes:
            groups[(v.recommendation, o.months)].append(o)
    return [_stats(rec, months, groups[(rec, months)]) for rec, months in sorted(groups)]


def aggregate_overall(verdicts: Iterable[ScoredVerdict]) -> list[VerdictHorizonStats]:
    """All directional (bullish and bearish) calls together, per horizon."""
    groups: dict[int, list[HorizonOutcome]] = {m: [] for m in HORIZONS_MONTHS}
    for v in verdicts:
        if v.stance in ("bullish", "bearish"):
            for o in v.outcomes:
                groups[o.months].append(o)
    return [_stats("directional", m, groups[m]) for m in HORIZONS_MONTHS]


def calibration(verdicts: Iterable[ScoredVerdict]) -> list[CalibrationRow]:
    """Hit rate by confidence bucket and horizon, over every judged verdict."""
    counts: dict[tuple[int, int], list[int]] = {(i, m): [0, 0] for i in range(len(CONFIDENCE_BUCKETS)) for m in HORIZONS_MONTHS}
    for v in verdicts:
        if v.confidence_score is None:
            continue
        bucket = next((i for i, (lo, hi) in enumerate(CONFIDENCE_BUCKETS) if lo <= v.confidence_score <= hi), None)
        if bucket is None:
            continue
        for o in v.outcomes:
            if o.correct is not None:
                counts[(bucket, o.months)][0] += 1
                counts[(bucket, o.months)][1] += int(o.correct)
    rows = []
    for i, (lo, hi) in enumerate(CONFIDENCE_BUCKETS):
        for m in HORIZONS_MONTHS:
            n, hits = counts[(i, m)]
            rows.append(CalibrationRow(low=lo, high=hi, months=m, scored=n, hits=hits, hit_rate=round(hits / n, 4) if n else None))
    return rows


def latest_per_day(rows: Iterable[RecommendationLogModel]) -> list[RecommendationLogModel]:
    """One verdict per ticker per day: a rerun the same day replaces the earlier call."""
    kept: dict[tuple[str, date], RecommendationLogModel] = {}
    for row in rows:
        key = (row.ticker, row.recommended_on)
        if key not in kept or row.created_at > kept[key].created_at:
            kept[key] = row
    return sorted(kept.values(), key=lambda r: (r.recommended_on, r.ticker), reverse=True)


def history_period(oldest: date, as_of: date) -> str:
    """Smallest yfinance period that reaches a week before the oldest verdict."""
    days = (as_of - oldest).days + 7
    return next((p for p, covers in _PERIODS if covers >= days), "max")


# ── Loading ──────────────────────────────────────────────────────────────────


async def _history(ticker: str, period: str) -> list[HistoricalBar] | None:
    try:
        hist = await market_data().get_historical(ticker, period=period, interval="1d")
    except Exception as exc:  # one missing series must not sink the whole record
        logger.warning("No history for %s while scoring track record: %s", ticker, exc)
        return None
    return sorted(hist.bars, key=lambda b: b.date)


async def score_rows(rows: Sequence[RecommendationLogModel], as_of: date) -> list[ScoredVerdict]:
    """Fetch history for every ticker plus the benchmark, then score each verdict."""
    if not rows:
        return []
    # Only verdicts at least one horizon old need prices.
    due = [r for r in rows if add_months(r.recommended_on, HORIZONS_MONTHS[0]) <= as_of]
    histories: dict[str, list[HistoricalBar] | None] = {}
    if due:
        period = history_period(min(r.recommended_on for r in due), as_of)
        symbols = sorted({r.ticker for r in due} | {BENCHMARK})
        fetched = await asyncio.gather(*(_history(s, period) for s in symbols))
        histories = dict(zip(symbols, fetched))
    bench = histories.get(BENCHMARK)
    due_ids = {r.id for r in due}
    return [
        score_verdict(r, histories.get(r.ticker), bench, as_of) if r.id in due_ids else score_verdict(r, [], [], as_of)
        for r in rows
    ]


async def load_rows(session: AsyncSession, ticker: str | None = None) -> list[RecommendationLogModel]:
    stmt = select(RecommendationLogModel)
    if ticker:
        stmt = stmt.where(RecommendationLogModel.ticker == ticker)
    return latest_per_day((await session.execute(stmt)).scalars().all())


def _ticker_summaries(rows: Sequence[RecommendationLogModel]) -> list[TickerRecordSummary]:
    by_ticker: dict[str, list[RecommendationLogModel]] = defaultdict(list)
    for r in rows:
        by_ticker[r.ticker].append(r)
    out = []
    for ticker, items in by_ticker.items():
        latest = max(items, key=lambda r: (r.recommended_on, r.created_at))
        out.append(TickerRecordSummary(ticker=ticker, verdicts=len(items), latest_recommendation=latest.recommendation, latest_on=latest.recommended_on))
    return sorted(out, key=lambda t: (-t.latest_on.toordinal(), t.ticker))


async def build_summary(session: AsyncSession, as_of: date | None = None) -> TrackRecordSummary:
    as_of = as_of or date.today()
    rows = await load_rows(session)
    scored = await score_rows(rows, as_of)
    return TrackRecordSummary(
        as_of=as_of,
        benchmark=BENCHMARK,
        horizons=list(HORIZONS_MONTHS),
        total_verdicts=len(rows),
        by_verdict=aggregate_by_verdict(scored),
        overall=aggregate_overall(scored),
        calibration=calibration(scored),
        tickers=_ticker_summaries(rows),
    )


async def build_ticker_record(session: AsyncSession, ticker: str, as_of: date | None = None) -> TickerTrackRecord | None:
    as_of = as_of or date.today()
    rows = await load_rows(session, ticker)
    if not rows:
        return None
    scored = await score_rows(rows, as_of)
    return TickerTrackRecord(ticker=ticker, as_of=as_of, benchmark=BENCHMARK, verdicts=scored, by_verdict=aggregate_by_verdict(scored))
