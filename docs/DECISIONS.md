# Decisions

Short records of choices that later work should not have to rediscover.
Each entry: the decision, why, and the date. Newest first.

---

### Track record scoring rule — 2026-12-07

**Decision.** Every verdict in `recommendation_log` is scored against the Nifty 50
(`^NSEI`) at 1, 3 and 6 months, counting only horizons that have fully elapsed.
Return = last close on or before the horizon date ÷ last close on or before the
verdict date − 1, for both the stock and the index, from the same split-adjusted
daily series. Excess = stock return − index return, in percentage points. A
close more than 7 days before either date counts as missing, so stale or
delisted series are skipped rather than scored. Judgement by stance:

| Stance | Verdicts | Right when |
|---|---|---|
| Bullish | buy, add (and any label containing "buy") | excess > 0 |
| Bearish | reduce, sell, strong_sell (and "sell"/"avoid" labels) | excess < 0 |
| Neutral | hold, no_action | \|excess\| ≤ 3% at 1m, 5% at 3m, 7% at 6m |
| Unscored | watch, insufficient_data | returns shown, never judged |

When a ticker has several verdicts on the same day, only the last one counts.
Hit rate = right ÷ judged. Calibration groups judged outcomes by
`confidence_score` into 0–49, 50–59, 60–69, 70–79 and 80–100.

**Why.** These are long-term investing calls, so the relevant question is whether
following the call beat simply owning the index; excess return answers that and
nets out market moves. A hold claims the stock will roughly track the market, so
it is right when it stays within a band; the band grows about 3% × √months
because return dispersion widens with time, and a fixed band would make 1-month
holds too easy to fail and 6-month holds too easy to pass. Scoring holds at all
keeps "do nothing" accountable without biasing the record toward or against it.
Watch and insufficient-data verdicts make no relative claim, so judging them
would only add noise. The logged `price_at_recommendation` is an unadjusted
quote, so a split or bonus issue (common on NSE) would corrupt any return
computed from it; using one adjusted series for both legs avoids that.

**Known limits.** yfinance adjusted closes include dividends but `^NSEI` is a
price index, so excess return is biased upward by roughly the index dividend
yield (about 1–1.5% a year, so ≈0.1% at 1m and ≈0.6% at 6m). The entry is the
verdict day's close, not the intraday price at which the verdict was written.
