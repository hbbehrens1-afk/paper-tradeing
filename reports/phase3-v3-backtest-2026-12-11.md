# Phase 3 backtest of Rulebook v3 (M1 RSI(2) mean reversion, ETFs), 2026-12-11

**Verdict: FAIL, on every gate check, for both calls and puts. v3 does not go live, and the live pause stays on.**

This is not just a small sample or the kill switch cutting the test short. With every portfolio halt switched off (report-only), M1 made 1,264 modeled trades from 2016 to 2026. It lost money in every window, on both sides: −$7 to −$21 per trade after costs.

## What was run

- **Rules:** `rules/rules_v3.json`, frozen and pushed before any result (commit 37f38de, sha256 8896790…). No rule changed after that.
- **Commands:** `python3 research/backtest_v3.py dev`, then `holdout_a` and `holdout_b`, each run once.
- **Data:** yfinance daily bars for the 16 ETFs and ^VIX, ^VXN, ^VXD, ^GVZ, ^OVX, ^VXTLT, 2014-01-02 → 2026-12-10, plus yfinance split history (USO 1:8 in 2020, XLF 2016, XLE and XLU 2:1 in 2025). Files: `research/data/yf_daily_v3_2026-12-11.csv`, `splits_v3_2026-12-11.csv`.
- **Option prices are modeled, not fills.**
  - IV: real vol indexes for SPY, QQQ, DIA, GLD, USO and TLT. For the other ten ETFs, 60-day realized vol scaled by VIX ÷ SPY realized vol. No skew.
  - Entry at the next open at mid × 1.025. Exits at the daily close at mid × 0.975. Fees $1.30 per round trip.
  - Strike grid: $0.50 below $25, otherwise $1.

## Results as registered (full portfolio rules, kill switch included)

| | Development 2016–2020 | **Holdout A 2021-01 → 2023-11 (the gate)** | Holdout B 2023-12 → 2026-11 |
|---|---|---|---|
| Signal events (call / put) | 925 / 762 | 530 / 495 | 785 / 260 |
| Trades taken | 39 | **17** | 88 |
| Win rate | 44% | 18% | 53% |
| Avg win / avg loss | +$23 / −$65 | +$40 / −$82 | +$37 / −$56 |
| Expectancy after costs | −$26.28 | **−$60.89** | −$6.00 |
| Total | −$1,025 | −$1,035 | −$528 |
| Max drawdown | $1,033 | $1,214 (12.0%) | $1,125 (10.8%) |
| Kill switch (10% drawdown) fired | 2016-04-29 | **2021-03-18** | 2024-09-20 |
| SPY buy-and-hold on $10,000 (price only) | +$8,648 | +$2,161 | +$6,081 |

The kill switch fired in every window, within 4 to 10 months. Under the rules ("no entries until Henry reviews"), that ended trading for the rest of each window. Most of the signals in the "blocked" counts were stopped by it.

## Gate, by side

| Check | Calls | Puts |
|---|---|---|
| Holdout A: ≥ 30 trades | 14: **fail** | 3: **fail** |
| Holdout A: expectancy > $0 | −$50.73: **fail** | −$108.30: **fail** |
| Holdout A: ≥ 90th percentile of random | 0.5th percentile: **fail** | 0th percentile: **fail** |
| Holdout B: expectancy ≥ $0 | −$5.33: **fail** | −$7.42: **fail** |

**Random baseline:** the same tickers, the same number of entries per ticker per year at random dates, the same direction and the same rules, 200 seeds.

| Mean expectancy | Calls | Puts |
|---|---|---|
| Holdout A | −$16.70 | −$10.93 |
| Holdout B | −$6.15 | −$10.99 |

Random entries also lose money. In holdout A, M1 did worse than random. In holdout B it landed near the middle of the random results (calls 50th percentile, puts 63rd).

## Report-only: the same signals with no kill switch and no weekly halt

This was run in memory with the halts lifted. The rules file was untouched. Output: `research/data/backtest_v3_diag_nokill.json`.

| Window | Trades | Win rate | Expectancy | Calls | Puts |
|---|---|---|---|---|---|
| Development | 606 | 43% | −$17.19 | −$18.41 (348) | −$15.54 (258) |
| Holdout A | 342 | 45% | −$11.95 | −$16.50 (171) | −$7.40 (171) |
| Holdout B | 316 | 46% | −$16.07 | −$13.89 (215) | −$20.72 (101) |

Without the halts there are enough trades, and the answer is still no, in every window and on both sides.

## Why it loses

- **The underlying signal is weak at best.** Across the trades taken, the ETF's move in the trade's direction averaged:
  - calls: +0.68% (dev), −1.07% (A), +0.40% (B);
  - puts: −1.30%, −2.97%, −0.02%.

  So puts moved against the position on average, and calls gained only a fraction of a percent over a 1–5 day hold.
- **Costs are larger than that move.** One round trip costs about 5% of premium in spread plus $1.30 in fees. Theta over a few days and the drop in IV after a selloff add to that.
  - Wins average +$23 to +$54, losses −$55 to −$82.
  - At a 43–47% win rate that is negative before any skew effects.
- **Buying options at random also loses, in every window.** That is consistent with option buyers paying the volatility risk premium. A buyer needs a directional edge big enough to cover it, and M1 does not have one on these ETFs.
- **Spread doubled to 10% (report-only):** Holdout A −$66.54 per trade, Holdout B −$9.40. Worse, as expected.

## Where this leaves the project

1. **Three tests, one answer.** The live book (Phase 1, 20 trades), v2.1 (stocks, trend and breakout) and v3 (ETFs, mean reversion) all show no edge after costs for long single-leg options under the $350 cap. Live stays paused.
2. **The test windows are used up.** v3 consumed ETF history from 2016 to 2026. A v4 would need untouched data (for example 2008–2015 for the six ETFs with vol indexes) or a forward paper test. Either way it has to beat a baseline that already loses about $6–17 per trade.
3. **The mandate is what binds.** Long single-leg only, ≤ $350, short holds: this structure pays the spread twice and the volatility premium every time. Changing any of that is Henry's decision, not the desk's.

## Files

- `rules/RULEBOOK_v3.md`, `rules/rules_v3.json`: frozen rules (commit 37f38de).
- `research/backtest_v3.py`: the backtest.
- `research/data/backtest_v3_summary_{dev,holdout_a,holdout_b}.json`, `backtest_v3_trades_*.csv`, `backtest_v3_equity_*.csv`, `backtest_v3_*_stdout.txt`, `backtest_v3_diag_nokill.json`: outputs.
- `research/data/v3_cap_feasibility_2026-12-11.csv`: the cost-only feasibility check behind the universe choice.
