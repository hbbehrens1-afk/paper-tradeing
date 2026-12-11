# Phase 3 backtest of Rulebook v2.1 (swing book), 2026-12-06

**Verdict: FAIL. v2.1 does not go live.**
- The holdout produced 3 trades against the pre-registered minimum of 30, so the gate fails on sample size.
- The 3 trades all won (+$412.56), but 3 trades are not evidence of an edge.
- The day book was not tested (no intraday history on free data), so it cannot go live under v2 either.

The live cloud runs still trade on the old CLAUDE.md rules. Nothing in trades.csv, daytrades.csv or CLAUDE.md was changed.

## What was run

`python3 research/backtest_v2.py dev`, then `python3 research/backtest_v2.py holdout`. The holdout was run once and no code or rule was changed after it.

| | Window | Use |
|---|---|---|
| Development | 2023-12-01 → 2025-11-30 | code check only (signals fire, exits behave) |
| Holdout | 2025-12-01 → 2026-11-30 | the test, reported once |

**Sources**
- yfinance daily OHLCV for the 20-ticker universe, SPY, ^VIX, ^VXN and ^VXD, 2022-01-03 → 2026-12-04 (`research/data/yf_daily_2026-12-06.csv`).
- yfinance split history (`research/data/splits_2026-12-06.csv`): NVDA, AVGO, NFLX and XLE splits fall in the test period. Contracts are priced at the as-traded price, not the split-adjusted one.
- Alpha Vantage EARNINGS report dates for the 14 stocks (`research/data/earnings_dates.csv`). The 6 ETFs have no earnings.
- Henry chose yfinance daily data on 2026-12-06, because Alpha Vantage's full daily history is premium on the free key.

**Rules.** Every number comes from `rules/rules_v2.json` (v2.1) through `rules/rules_v2.py`. That covers the signals, the guards, the contract filters, the exits and the risk gate. The v2.1 expiry fix was made before any result.

## Option prices are modeled, not observed

There are no historical option quotes on free data, so every price below is Black-Scholes:

| Item | Model |
|---|---|
| IV, SPY/QQQ/DIA | VIX/VXN/VXD close ÷ 100. IV rank = position in its 252-day range |
| IV, everything else | 60-day realized vol × (VIX ÷ SPY 60-day realized vol), the ratio clipped to 0.8–2.5. Flat across strikes (**no skew**) and expiries |
| Entry | next session's **open** after the signal close, at mid × 1.025 (half the 5% max spread) |
| Exit | checked once a day at the **close**, filled at mid × 0.975 |
| Fees | $0.65 per contract per side ($1.30 a round trip) |
| Expiry | the latest Friday with DTE ≤ 42 (always 36–42 DTE). Holiday Fridays were not moved to Thursday (one holdout trade: NFLX 12/25/2026) |
| Strike | $1 / $2.50 / $5 grid. The strike with \|delta\| closest to 0.50 within 0.40–0.60 and ask ≤ $3.50 |
| Same-day signals | taken in alphabetical ticker order. One position per ticker. Days with two signals on one ticker (rule says exactly one) are skipped: 4 in dev, 1 in holdout |

**Not tested (no data):**
- OI and volume filters;
- the quote-sanity checks (a model quote always passes);
- the macro calendar (FOMC/CPI/NFP);
- the daily loss halt (entries are modeled at the open, before any P&L that day);
- intraday target and stop touches (the live desk checks every ~30 min; the model checks at the close);
- earnings dates are used with full knowledge, while the live desk sees only announced dates. This is a small look-ahead [uncertain size].

## Holdout results (2025-12-01 → 2026-11-30)

| Measure | v2.1 portfolio | Random-direction baseline (200 seeds) | SPY buy-and-hold |
|---|---|---|---|
| Trades | **3** | 3.0 avg | — |
| Win rate | 3 of 3 | — | — |
| Avg win / avg loss | +$137.52 / none | — | — |
| Expectancy per trade, after costs | **+$137.52** | mean +$23.70, median +$1.75, 5–95%: −$82.53 to +$137.52 | — |
| Total | +$412.56 | mean +$71.09 | +$797.13 on $10,000 (+7.97%, price only) |
| Max drawdown | $66.97 (0.7%) | — | — |
| Kill switch | never | — | — |

The strategy's expectancy sits at the 88th percentile of the random baseline. With 3 trades, that is about as informative as three coin flips.

**The 3 holdout trades** (`research/data/backtest_v2_trades_holdout.csv`):

| Signal | Contract | Entry → exit | Ask → exit bid | Exit | Net P&L |
|---|---|---|---|---|---|
| S2 call | XLF 53C 7/17/26 | 6/05 → 6/16 | 0.98 → 1.89 | target | +$89.32 |
| S1 call | BAC 63C 9/11/26 | 8/03 → 8/17 | 1.77 → 1.91 | time | +$12.88 |
| S1 put | NFLX 62P 12/25/26 | 11/13 → 11/19 | 3.14 → 6.25 | target | +$310.36 |

**Gate:**

| Requirement | Result | Pass |
|---|---|---|
| Expectancy after costs > $0 | +$137.52 | yes |
| ≥ 30 trades | 3 | **no** |
| Beats the random baseline | +$137.52 vs mean +$23.70 | yes |
| **Overall** | | **FAIL** |

## Why so few trades: the $350 cap

Signals fired often. Almost none could be traded within the cap:

| Holdout funnel | Count |
|---|---|
| Single-signal events after the guards | 174 (S1 call 96, S1 put 70, S2 call 6, S2 put 2) |
| Blocked: no strike with \|delta\| 0.40–0.60 under $350 | **147** |
| Blocked: IV/RV > 1.15 | 21 |
| Blocked: earnings in hold or unknown | 1 |
| Blocked: ticker already open | 2 |
| Traded | 3 |

- A 36–42-DTE option with delta ≥ 0.40 costs more than $3.50 on almost every name above about $60–80.
- The only names that traded in either window were BAC, XLF, XLE, XOM, NFLX (after its 10:1 split) and once AAPL.
- The rulebook asks for 21–42 DTE, delta 0.40–0.60 and ≤ $350 at the same time. On this universe those three rules leave almost nothing.
- The risk gate never blocked a trade, because there were never enough trades for it to bind.

## Diagnostic only, not the gate: the same signals with the $350 cap lifted

This answers "do the signals themselves have an edge?" It is **not** a tradable result: premiums run up to several thousand dollars, and there are no portfolio limits. Because it uses holdout data, any v3 built from it needs a new holdout.

| Window | Trades | Win rate | Expectancy | Total |
|---|---|---|---|---|
| Development | 115 | 40% | **+$154.74** | +$17,795.61 |
| Holdout | 40 | 28% | **−$251.02** | −$10,040.93 |

Holdout by signal, cap lifted:

| Signal | Trades | Expectancy |
|---|---|---|
| S1 call | 25 | −$216.37 |
| S1 put | 10 | −$542.68 |
| S2 call | 4 | +$326.52 |
| S2 put | 1 | −$510.87 |

The signals made money in development and lost heavily in the holdout. That flip is what an edge that does not hold up out of sample looks like. **So even with the cap lifted, v2.1's S1 trend-pullback signal would have failed the gate.** S2 fired too rarely (5 times) to judge.

## Development window (code check, for reference only)

13 trades, 23% win rate, expectancy −$25.79, total −$335.21, max drawdown $517.76 (5.2%). The random baseline mean was +$22.99, and the strategy sat at the 13th percentile. SPY buy-and-hold made +$4,994 (+49.9%).

The code check found signals firing, exits firing in the expected order (target, stop, time stop, time) and the risk gate working. No bug was found that needed a fix.

## What this means

1. **v2.1 is not traded.** It fails the pre-registered gate.
2. The live desk keeps trading on the CLAUDE.md rules unless Henry pauses it. The Phase 1 post-mortem showed no evidence of edge in those rules either.
3. The quant researcher's next hypothesis (v3) has to solve the cap problem first. The options are:
   - a universe of lower-priced, liquid names;
   - shorter expiries;
   - lower delta;
   - or Henry raising the $350 mandate cap.
   Each needs a new pre-registration and a fresh holdout (data after 2026-11-30, or a window not used here). The cap-lifted diagnostic above already used this holdout.

## Files

- `research/backtest_v2.py`: the backtest (modeled prices, no trade logging).
- `research/data/yf_daily_2026-12-06.csv`, `research/data/splits_2026-12-06.csv`, `research/data/earnings_dates.csv`: inputs.
- `research/data/backtest_v2_summary_{dev,holdout}.json`, `backtest_v2_trades_{dev,holdout}.csv`, `backtest_v2_equity_{dev,holdout}.csv`, `backtest_v2_diag_nocap_{dev,holdout}.csv`: outputs.
