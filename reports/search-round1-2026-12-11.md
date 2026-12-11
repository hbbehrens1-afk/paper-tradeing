# Strategy search, round 1 (day and swing), 2026-12-11

**Result: no candidate passed, so nothing went to the holdout and nothing changes on the live desk.**
- All 4 swing ideas lost money, and most did worse than random entries.
- Two day ideas (gap-and-go, gap-fade) look positive or negative depending on one thing the free data cannot tell us: how expensive the options already are at the open after a gap.

## How it was run

- **Pre-registration.** The candidates, windows and pass rules were written in `rules/search_round1.json` and pushed (commit 2af4fcd) before any result.
- **Selection window:** 2008-01 → 2015-12. **Holdout:** 2016-01 → 2026-11, used once and only by a candidate that passed selection. None did, so the holdout is still unused by these 8 ideas.
- **Data:** yfinance daily bars for 16 ETFs, 14 large stocks and 6 CBOE vol indexes, 2007–2026 (`research/data/yf_daily_search_2026-12-11.csv`).
- **Prices are modeled, not fills:**
  - Black-Scholes, with real vol indexes where they exist and a realized-vol model elsewhere;
  - 0.40–0.60 delta at ≤ $350;
  - 5% spread and $1.30 fees per round trip.
- **Book types:**
  - Day trades enter at the open, exit at the close, and use the first Friday ≥ 2 days out.
  - Swing trades enter at the next open and exit on target (+100%), stop (−50%), the candidate's exit signal, or time.
- **Selection gate:** ≥ 100 trades, expectancy after costs > $0, t-stat ≥ 2.0, above the 95th percentile of 100 random-entry runs.

## A model flaw found and fixed before any holdout (amendment 1b, commit 14f4453)

**The flaw:**
- The first selection run priced each entry at the open using the *previous close's* implied volatility.
- After a gap, real options at the open already carry the new volatility. So that model let the strategy buy stale, too-cheap options, the same problem as the suspect SPY 710C quote from Phase 1.
- It showed up as D1's put side making +$8.37 per trade while the stock moved *against* the puts on average (−0.02% open to close).
- The vol indexes' own opening prints on yfinance can't fix it: VXN, VXD, GVZ and OVX repeat the prior close on 25–98% of days.

**The fix.** Entry IV became the *higher* of the prior-close IV and the entry day's close IV. The buyer always pays the worse of the two, which is conservative. No strategy rule, threshold or gate changed, and all 8 candidates were rerun.

**The invalid first run is kept, not hidden:** `research/data/*_run1_invalid*`.

## Results on 2008–2015 (the gate run, conservative entry IV)

| Candidate | Book | Trades | Win rate | Expectancy | t-stat | Random mean | Pct vs random | Pass |
|---|---|---|---|---|---|---|---|---|
| S1 Donchian 20-day breakout | swing | 1,774 | 24% | −$22.85 | −7.86 | −$14.73 | 0% | no |
| S2 Turn of the month | swing | 725 | 33% | −$22.16 | −7.36 | −$19.19 | 12% | no |
| S3 Cheap IV + trend | swing | 639 | 33% | −$25.42 | −4.87 | −$22.22 | 20% | no |
| S4 Event drift (gap + volume) | swing | 50 | 24% | −$24.83 | −1.28 | −$18.48 | 43% | no |
| D1 Gap and go | day | 3,943 | 42% | −$1.62 | −1.57 | −$4.61 | 100% | no |
| D2 Gap fade | day | 728 | 36% | +$1.97 | 0.57 | −$5.25 | 99% | no |
| D3 Index after a big down day | day | 130 | 36% | −$14.28 | −3.95 | −$5.33 | 1% | no |
| D4 Event gap continuation | day | 87 | 44% | −$14.53 | −1.00 | −$2.20 | 14% | no |

**Report-only, not the gate:** the same run with entry IV set to the *average* of the two.

| Candidate | Expectancy | t-stat |
|---|---|---|
| D1 | +$2.68 | 2.40 |
| D2 | +$7.57 | 2.10 |

Under that assumption, both day ideas would pass. Every swing idea still loses (−$17.56 to −$23.16).

## What this means

1. **Swing: no edge found.**
   - Seven swing-type rules have now been tested in total: v2.1's two, v3's M1 and these four.
   - Every one loses after costs, and so do random entries (−$10 to −$22 per trade).
   - Buying 3–6-week options under $350 and holding for days pays the spread and the volatility premium, and none of these signals earns that back.
2. **Day: gap trades are the only thing that is consistently better than random,** but whether they make money depends entirely on the price at the open, which a daily-bar model cannot know.
   - Pricing at the open the conservative way, they lose a little (D1) or make a little that isn't significant (D2).
   - Pricing at the midpoint, they pass.
   - Only real option quotes taken at the open can settle this.
3. **Why I stopped after one round instead of trying more.**
   - Testing idea after idea on the same history until one "wins" finds luck, not skill.
   - With 20 ideas tested, about one will pass a 95% test by chance.
   - The selection window is now used by these 8, and v3 already used 2016–2026 for ETFs. More historical rounds would mostly produce false winners.
4. **The honest next step is a forward paper test with real quotes.**
   - The live day desk already buys at the real yfinance ask, so there is no IV model to get wrong.
   - Running D1 and/or D2 as a fixed, mechanical rule next to the current day trades would answer point 2 within a few weeks: D1 fires on about 2 names a day, D2 on about 1 every 3 days.
   - That needs Henry's go-ahead, because it adds a new day-trade rule to CLAUDE.md.

## Files

- `rules/search_round1.json`: the pre-registration and amendment 1b.
- `research/search_round1.py`: the engine (modeled prices, logs no trades).
- `research/data/search1_select_summary.json`, `search1_select_stdout.txt`, `search1_select_trades_*.csv`: the gate run.
- `research/data/search1_select_*_reportonly_avg_iv*`: the average-IV run.
- `research/data/*_run1_invalid*`: the flawed first run, kept for the record.
