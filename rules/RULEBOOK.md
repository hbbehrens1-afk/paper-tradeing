# Rulebook v2 — paper options desk

**Status: PRE-REGISTERED 2026-12-03 (v2.1 correction 2026-12-06, made before any backtest result), NOT LIVE.**
- Live runs keep the rules in CLAUDE.md until v2 passes the Phase 3 out-of-sample test and Henry approves the cutover.
- Every number below also lives in `rules/rules_v2.json`. `rules/rules_v2.py` reads that file, and both the Phase 3 backtest and the live screeners must use the same file.
- Changing any number after the backtest has been run voids the test, and the change becomes a new pre-registered version (v3).

Each rule cites the Phase 1 finding it answers (reports/postmortem-2026-12-03.md, findings F1–F5).

## 0. Mandate (locked)

- Paper trading only. No broker, no orders, no real money.
- Long single-leg calls and puts only, 1 contract each. No selling, no spreads, no calendars. Hedges are also long single-leg.
- Max premium per position $350 (ask × 100, all contracts).
- Holding period:
  - swing book 1 day to 6 weeks;
  - day book same-day, by Henry's amendment of 2026-12-03 ("Keep day trades too").
- Data:
  - Alpha Vantage for stock prices, indicators, market status, earnings, news.
  - yfinance for live option chains. This exception was approved by Henry on 2026-12-03 because the free Alpha Vantage key has no real option data.
- No fabricated prices. If data is missing, there is no trade.

## 1. Fills, costs and quote checks (F3, F5)

| Item | Rule |
|---|---|
| Entry fill | the ask at the time of the check |
| Exit fill | the bid at the time of the check; the rule level that fired is also logged |
| Fees | $0.65 per contract per side, booked in `fees_usd`; P&L is reported net of fees |
| Quote sync | the underlying is fetched just before and just after the chain; it must move ≤ 0.15% between the two |
| Freshness | the contract's last trade must be ≤ 15 min old (day book) or from today's session (swing) |
| Sanity: intrinsic | ask ≥ intrinsic value at the synced underlying price |
| Sanity: IV vs realized | IV from the mid must be within 0.5–2.0 × the 20-day realized vol |
| Sanity: IV vs index | for SPY/QQQ/DIA, IV from the mid must be within 0.6–1.6 × VIX/VXN/VXD ÷ 100 |
| Sanity: smile | IV from the mid within ±20% (relative) of the median IV of the two neighbouring strikes, same type and expiry |

Any failed check means no fill, logged as `quote rejected: <reason>`. The SPY 710C of 2026-11-25 would have failed the index check: 13% IV against a VIX near 25.

## 2. Swing book (1–10 trading-day hold)

### Universe
- Stocks and ETFs priced ≥ $10, with 20-day average dollar volume ≥ $50M.
- Signals use the last *completed* daily bar. Entries are 10:00–15:30 ET on the next session.

### Signals (exactly one must fire; nothing discretionary)

**S1 Trend pullback.** For a call:
- close > SMA50, and SMA50 > SMA50 ten sessions ago;
- ADX14 ≥ 20;
- the lowest low of the last 3 sessions ≤ SMA20 + 0.25·ATR14 (a real pullback to the 20-day average);
- trigger: close > the prior session's high;
- 45 ≤ RSI14 ≤ 65.

A put is the mirror image:
- close < SMA50, and SMA50 falling;
- ADX14 ≥ 20;
- the highest high of the last 3 sessions ≥ SMA20 − 0.25·ATR14;
- trigger: close < the prior session's low;
- 35 ≤ RSI14 ≤ 55.

**S2 Squeeze breakout.** For a call:
- Bollinger bandwidth (4·σ20 / SMA20) on the prior session is in the lowest 20% of its last 120 sessions;
- trigger: close > the highest close of the prior 20 sessions;
- volume ≥ 1.5 × the 20-day average;
- close > SMA50.

A put mirrors it with the lowest close of the prior 20 sessions, and close < SMA50.

### Guards (F1: stop buying the end of a move)
- **Shock day:** no entry if the signal session's return is beyond ±2.5 × ATR14%.
- **Over-extension:**
  - no entry if the 10-session move in the trade's direction is more than 3 × ATR14;
  - no entry if the close is more than 1.5 × ATR14 beyond SMA20 in the trade's direction.
- **Market regime:**
  - calls only if SPY's close is above SPY's SMA50;
  - puts only if SPY's close is below its SMA50, or the stock's 20-day return trails SPY's by ≥ 5 points.

### Contract filters (F2: theta)
- Expiry: the latest Friday expiry with 21 ≤ DTE ≤ 42. Planned hold = the shorter of 10 trading days and floor(DTE ÷ 3) calendar days, so DTE ≥ 3 × the hold. (v2.1: v2 required DTE ≥ 3 × 14 = 42 together with DTE ≤ 42, which left only 42-DTE contracts.)
- Delta 0.40–0.60.
- OI ≥ 500, volume ≥ 100, spread ≤ 5% of mid.
- IV is cheap:
  - SPY/QQQ/DIA: true IV rank ≤ 50%;
  - everything else: ATM IV ÷ 20-day realized vol ≤ 1.15.
- Theta per day ≤ 2.0% of the premium at entry.
- est_prob_profit at the planned exit ≥ 0.30 (lognormal, the option's own IV).

### Exits (set at entry, never moved against us)
- **Target:** bid ≥ entry × 1.80 (+80%).
- **Stop:** bid ≤ entry × 0.60 (−40%).
  - Reward:risk is 2:1, so the breakeven win rate is 33% before costs.
  - The old desk used +75/−50, which gave a 0.76 win/loss ratio (F4).
- **Time stop:** after 5 trading days, close if bid < entry × 1.10.
- **Hard exit:** at 10 trading days, or when DTE ≤ 14, whichever comes first.
- **Events:** close at the bid on the session before any earnings date that comes to fall inside the hold.

## 3. Day book (same day)

- **Contract:**
  - expiry 2–7 DTE (no 0DTE or 1DTE);
  - delta 0.40–0.60;
  - OI ≥ 1,000, volume ≥ 500, spread ≤ 3% of mid;
  - ATM IV ≤ 1.3 × 20-day realized vol and ≤ 120% absolute (F1: IV crush cost $90).
- **Signal D1, opening-range breakout with trend.** Entries 10:00–12:30 ET. The opening range is the 09:30–10:00 high and low. For a call:
  - two consecutive 5-minute closes above the opening-range high;
  - price above VWAP;
  - relative volume (cumulative since the open ÷ the 20-day average to the same time) ≥ 1.5;
  - SPY above its own VWAP;
  - the stock's prior daily close is above its SMA20.

  A put is the mirror image.
- **Stretch guard:** the move from the prior close in the trade's direction is ≤ 1.5 × daily ATR14% at entry.
- **Catalyst:** a dated same-day catalyst is still logged for the audit trail. It is necessary but not sufficient; the trigger is D1.
- **Exits:**
  - target: bid ≥ entry × 1.40;
  - stop: bid ≤ entry × 0.80 (−20%, so reward:risk is 2:1);
  - time stop: 90 minutes after entry, close if bid < entry;
  - end of day: close at the bid at ~15:40 ET;
  - never held overnight.
- **Check frequency:** exits are checked about every 30 minutes and fill at the bid seen at the check (F4). The backtest samples the same way, so it does not get perfect fills at the rule levels.

## 4. Event rules

- **Earnings:**
  - no swing position may be open on an earnings date, and an unknown date fails the filter;
  - v2 has no earnings-trade signal, so there are no earnings trades.
- **Macro:**
  - no new swing entries on the session before an FOMC decision, CPI or NFP;
  - day book: on FOMC days, no entries after 12:00 ET and all day trades closed by 13:55 ET.

## 5. Sizing and risk

| Limit | Value |
|---|---|
| Paper book | $10,000 |
| Max premium per position | $350 (3.5%) |
| Max open swing positions | 4 |
| Max open day trades at once / per day | 3 / 5 |
| Max total open premium, both books | $2,000 (20%) |
| Same sector, same direction (both books) | max 2 |
| Net beta-weighted delta | within ±$10,000 SPY-equivalent |
| Daily circuit breaker | net P&L (realized + marked, after fees) ≤ −$250 that day → no new entries in either book for the rest of the day |
| Weekly circuit breaker | net P&L ≤ −$500 since Monday → no new entries until next Monday |
| Drawdown kill switch | ≥ 10% from the equity peak → no new entries until Henry reviews (was 15%) |
| Day-book losing streak | 4 losing day trades in a row → no day trades the next session |

## 6. Validation gate (Phase 3)

- **Windows:**
  - development: 2023-12-01 to 2025-11-30, used only to check that each signal fires and the code runs;
  - holdout: 2025-12-01 to 2026-11-30.
- **The holdout is reported once, with no changes after.**
- **Option prices are modeled, not observed fills:**
  - Black-Scholes, with IV from VIX/VXN/VXD for index ETFs and the 20-day realized vol × the listed IV/RV ratio for single names;
  - fills at mid ± half the maximum allowed spread (worst case), plus fees.
- **Go-live requires all of these in the holdout:**
  - expectancy per trade after costs > $0;
  - ≥ 30 trades per book;
  - expectancy above a "random entry, same rules" baseline (same dates and contract rules, random direction).

  Results are reported against buy-and-hold SPY. A book that fails is not traded, and the quant researcher proposes the next hypothesis.
