# Rulebook v3 — pre-registered

**Status: PRE-REGISTERED 2026-12-11 (Henry: "Freeze and test v3"), frozen before any backtest result. Not live.**
- Live entries are paused (CLAUDE.md `<live pause>`, 2026-12-11).
- When Henry approves, `rules/rules_v3.json` is frozen *before* any backtest result. After that, any change voids the test and becomes v4.

## Why v3 looks like this

v2.1 failed for two separate reasons (reports/phase3-backtest-2026-12-06.md):

1. **Most of the universe could not be traded under the $350 cap.**
   - 147 of 174 holdout signals had no 0.40–0.60 delta option at 36–42 DTE for $350 or less.
   - Single stocks priced at $150–$600 are out of reach for a $350, near-the-money, 3–6-week option.
2. **The signal had no edge that held out of sample.**
   - With the cap lifted, the S1 trend pullback made +$155 per trade in development and lost −$251 per trade in the holdout.
   - Phase 1 found the same thing in the live book: direction calls at a 50% hit rate, and the worst losses came from buying the end of stretched moves.

v3 changes both pieces, and keeps the locked mandate unchanged (long single-leg, ≤ $350, 1 day–6 weeks, paper only).

**Which instruments fit the cap.** This was checked on cost only, with no trade outcomes (`research/data/v3_cap_feasibility_2026-12-11.csv`, modeled prices, Mondays 2015–2026).
- These ETFs fit at |delta| ≥ 0.40 at 21 DTE on 70–100% of days: GLD, SLV, GDX, USO, TLT, EEM, EWZ, FXI, XLE, XLF, KRE, XLU.
- IWM fits on 44% of days.
- SPY, QQQ and DIA fit on only 20–31% of days, and almost never since 2021.
- So v3 trades **ETFs only**. SPY, QQQ and DIA stay in the universe and simply get blocked when nothing is affordable.
- ETFs also have no earnings dates, and six of them have a real CBOE implied-vol index, which makes the backtest's option prices more trustworthy.

**The signal is taken from published work, not fitted to our data.** M1 is the RSI(2) short-term mean-reversion rule from Connors & Alvarez, *Short Term Trading Strategies That Work* (2008). Its parameters are used as published, with nothing tuned:
- It buys a short, sharp pullback inside a long-term trend, the opposite of the "buy the stretched move" pattern that Phase 1 found losing.
- Holds are short (typically 2–5 days), so theta matters less than in v2.
- The published evidence is mostly on US equity indices. How it does on commodity, rates and EM ETFs is [uncertain], and the backtest reports per group.
- Known risk: entries come after a selloff, when implied volatility is high. A bounce usually lowers IV (vega loss). The backtest captures this for the six ETFs with a vol index; for the rest it is only approximate.

## 0. Mandate (unchanged)

- Paper only.
- Long single-leg calls and puts, 1 contract.
- Max premium $350.
- Swing hold 1 day–6 weeks.
- Data:
  - Alpha Vantage for prices and market status;
  - yfinance for live option chains (Henry's exception of 2026-12-03);
  - yfinance daily history for the backtest (Henry, 2026-12-06).
- No fabricated prices.

## 1. Universe

- 16 liquid option ETFs: SPY, QQQ, IWM, DIA, GLD, SLV, GDX, USO, TLT, EEM, EWZ, FXI, XLE, XLF, KRE, XLU.
- Each must have 20-day average dollar volume ≥ $50M.
- The list is fixed now. Choosing them today brings some survivorship bias, which is small for these long-lived ETFs [uncertain].

## 2. Signal M1 (on the last completed daily bar)

| | Call | Put |
|---|---|---|
| Trend | close > SMA200 | close < SMA200 |
| Trigger | RSI(2) ≤ 10 | RSI(2) ≥ 90 |
| Signal exit | close > SMA5 | close < SMA5 |

- Entry: the next session, 10:00–15:30 ET live (modeled at the next open).
- Calls and puts are **two separate hypotheses**. Each must pass the gate on its own. The published evidence is stronger for the call side.
- Nothing discretionary: no news or catalyst requirement, and no extra filters.

## 3. Contract

- Expiry: the first Friday with DTE ≥ 21 (21–27 DTE). That is at least 3 times the 5-day maximum hold (the theta rule from Phase 1).
- Delta 0.40–0.60. Pick the strike with |delta| closest to 0.50 whose ask is ≤ $3.50. If no strike qualifies, there is no trade.
- Live liquidity: OI ≥ 500, volume ≥ 100, spread ≤ 5% of mid.
- The quote-sanity checks from v2 §1 still apply live. They cannot be backtested.

## 4. Exits (set at entry)

1. **Signal exit:** at the close when the exit condition above is true, filled at the bid.
2. **Target:** bid ≥ 2.0 × entry.
3. **Time:** close at the end of the 5th trading day after entry.
4. **No price stop.** The maximum loss is the premium, ≤ $350 (3.5% of the book).
   - Connors & Alvarez report that stops hurt this kind of mean-reversion system.
   - Phase 1 found that stops checked every ~30 minutes fill past their level anyway.
   - The 5-day time limit caps how long a losing trade stays open.

## 5. Risk

| Limit | Value |
|---|---|
| Max open positions | 4 |
| One position per ticker | yes |
| Max total open premium | $2,000 |
| Same group, same direction | max 2 (groups: US equity, US sectors, metals, oil, rates, EM) |
| Weekly circuit breaker | −$500 net since Monday → no entries until next Monday |
| Drawdown kill switch | ≥ 10% from peak → no entries until Henry reviews |
| Macro filter (FOMC/CPI/NFP) | **dropped**: there is no dated history to test it. A live rule that was never tested is not allowed in v3 |
| Day book | **off** under v3: there is no intraday history on free data to test it (yfinance keeps only ~60 days of 5-minute bars) |

## 6. Validation (Phase 3 for v3)

**Price model.** Same as v2's, with three changes:
- Real IV indexes for SPY (^VIX), QQQ (^VXN), DIA (^VXD), GLD (^GVZ), USO (^OVX) and TLT (^VXTLT). They are available on yfinance from 2014.
- For the other ten ETFs: RV60 × (VIX ÷ SPY RV60), clipped to 0.8–2.5, flat across strikes.
- Strike grid: $0.50 below $25, otherwise $1.

**Fills and costs.** Entry at the next open at mid × 1.025; exits at the daily close at mid × 0.975; fees $1.30 per round trip.

**Windows:**

| Window | Dates | Use |
|---|---|---|
| Development | 2016-01 → 2020-12 | code check and reporting. No parameter may change because of it |
| **Holdout A** | 2021-01 → 2023-11 | **the gate**. No strategy has been evaluated on it in this project |
| Holdout B | 2023-12 → 2026-11 | secondary. The v2 tests used these dates, but on stocks and other signals; M1 was not designed from them |

**Gate, for each side (calls and puts) separately:**
1. Holdout A: ≥ 30 trades.
2. Holdout A: expectancy after costs > $0.
3. Holdout A: at or above the 90th percentile of the random baseline. The baseline uses the same tickers, the same number of entries per ticker and year at random dates, the same direction, and the same contract, exit and risk rules, over 200 seeds.
4. Holdout B: expectancy after costs ≥ $0.

**Report only (not part of the gate):**
- results with the spread doubled to 10% of mid;
- SPY buy-and-hold;
- per-group and per-ticker results;
- the calibration of est_prob_profit.

**After a pass:** Henry decides on go-live. If he says go, live trading is paper only, with the live screener built from the same rules file. Review at 30 closed trades, and stop if expectancy after costs is below $0 at that point.

**If it fails:** report it and keep live paused.
- The Holdout A window is then used up.
- Any v4 needs a window that no test has touched, or a forward paper test.

## Known limits (to be stated in the report)

- Option prices are modeled, not observed fills.
- There is no skew model, so put prices on the ten ETFs without a vol index are probably understated [uncertain].
- Exits are checked only at the daily close.
- The universe was chosen today.
- Published mean-reversion edges have weakened since 2008 [uncertain how much]. A pass on 2021–2023 does not guarantee 2027.
