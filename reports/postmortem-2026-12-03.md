# Phase 1 forensic post-mortem, 2026-12-03

Written for the investment committee memo of 2026-12-03. Nothing in the strategy, screener, agents or logs was changed. It covers all 20 closed trades (8 swing, 12 day) from 2026-11-11 to 2026-12-02. No trade is open.

**Sources**
- Trade rows: trades.csv and daytrades.csv.
- Entry and exit bid/ask and underlying prices: the dated journal lines listed in `research/data/postmortem_inputs_2026-12-03.csv`.
- Underlying prices missing from the journals, and a cross-check of the SPY trade: yfinance 5-minute bars.
- IREN earnings date: Alpha Vantage EARNINGS (reported 2026-11-05).
- Method: `python3 research/postmortem_2026_12_03.py`. It is the 2026-11-20 attribution method extended to every trade. Black-Scholes full revaluation runs in order: theta, then direction, then vega. Spread is counted on both legs, and IV is solved from the mids.

**Caveats**
- Six exit asks were never logged (DIS, XLF, SMCI, INTC 12/01, MARA, CRWV). For these, the exit spread is set equal to the entry spread.
- For intraday trades, the theta/vega split depends on quote timing, so treat it as [uncertain].
- Commissions were never booked. Below they are estimated at $0.65 per contract per side, which is an assumption, not a logged fee.

## Every trade

| Trade | Contract | Open → close | DTE | Premium | P&L | IV in → out | Δ in | Underlying | Earnings in hold | Direction | Theta | Vega | Spread | Main driver (losses) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-11-11-01 | DIS 120C 11/20 | 11/11 → 11/17 | 9 | $350 | **−$188** (−54%) | 49% → 40% | 0.49 | +0.4% | **yes 11/17** | +24 | −153 | −39 | −20 | right direction, not enough move (theta) + earnings IV crush |
| 2026-11-11-02 | AAPL 370C 12/11 | 11/11 → 11/19 | 30 | $325 | **−$182** (−56%) | 20% → 22% | 0.27 | −1.6% | no | −101 | −98 | +29 | −12 | wrong direction (low-delta call, theta as large as direction) |
| 2026-11-11-03 | XLF 59C 12/18 | 11/11 → 11/18 | 37 | $99 | **−$60** (−61%) | 15% → 19% | 0.47 | −3.4% | ETF | −62 | −12 | +19 | −4 | wrong direction |
| 2026-11-11-04 | XLE 62.5P 12/18 | 11/11 → 11/23 | 37 | $165 | +$135 (+82%) | 25% → 28% | −0.42 | −4.6% | ETF | +159 | −32 | +16 | −9 | |
| 2026-11-16-01 | IREN 17P 12/18 | 11/16 → 11/24 | 32 | $267 | +$208 (+78%) | 119% → 121% | −0.47 | −23.1% | no (11/05) | +243 | −30 | +2 | −7 | |
| 2026-11-19-01 | WMT 125P 12/18 | 11/19 → 11/20 | 29 | $335 | **−$171** (−51%) | 22% → 27% | −0.50 | +4.7% | no (before entry) | −208 | −5 | +59 | −18 | wrong direction (faded a post-earnings move) |
| 2026-11-19-02 | NFLX 59P 11/27 | 11/19 → 11/23 | 8 | $106 | +$31 (+29%) | 34% → 28% | −0.44 | −2.5% | no | +83 | −32 | −13 | −7 | |
| 2026-11-25-01 | INTC 47P 12/18 | 11/25 → 11/27 | 23 | $340 | **−$214** (−63%) | 95% → 88% | −0.36 | +10.9% | no | −150 | −19 | −28 | −18 | wrong direction (put bought after −9% day, −48% month) |
| D-2026-11-17-01 | NOW 92P 11/20 | 11:18 → 15:33 | 3 | $188 | +$12 (+6%) | 62% → 68% | −0.44 | −0.2% | no | +7 | −6 | +19 | −8 | |
| D-2026-11-20-01 | NVDA 130P 11/27 | 11:16 → 14:27 | 7 | $259 | +$306 (+118%) | 74% → 79% | −0.28 | −5.4% | no | +275 | −4 | +38 | −4 | |
| D-2026-11-23-01 | SMCI 25P 11/27 | 11:39 → 15:38 | 4 | $125 | **−$3** (−2%) | 97% → 108% | −0.54 | +0.5% | no | −7 | −2 | +12 | −6 | wrong direction (spread ≈ the loss) |
| D-2026-11-24-01 | NVDA 145P 11/27 | 11:23 → 12:31 | 3 | $252 | **−$89** (−35%) | 96% → 84% | −0.28 | +0.7% | no | −30 | −3 | −53 | −3 | IV crush, plus wrong direction |
| D-2026-11-24-02 | HPE 41P 11/27 | 12:17 → 15:42 | 3 | $207 | +$1 (0%) | 96% → 91% | −0.60 | −1.0% | no (11/23 pm) | +25 | −3 | −7 | −15 | |
| D-2026-11-25-01 | SPY 710C 11/27 | 12:18 → 12:31 | 2 | $287 | +$223 (+78%) | **13% → 21%** | 0.51 | +0.1% | ETF | +42 | −1 | **+185** | −3 | **probable stale entry quote, see finding 5** |
| D-2026-11-30-01 | GOOGL 300C 12/04 | 11:17 → 13:00 | 4 | $169 | +$84 (+50%) | 42% → 44% | 0.22 | +1.0% | no | +75 | −3 | +18 | −6 | |
| D-2026-12-01-01 | INTC 61C 12/04 | 11:19 → 15:37 | 3 | $208 | +$67 (+32%) | 80% → 79% | 0.55 | +2.1% | no | +79 | −5 | −2 | −5 | |
| D-2026-12-01-02 | MARA 6C 12/11 | 11:19 → 15:37 | 10 | $70 | **−$18** (−26%) | 111% → 104% | 0.67 | −3.1% | no | −13 | 0 | −3 | −2 | wrong direction |
| D-2026-12-01-03 | CRWV 52C 12/04 | 12:20 → 15:37 | 3 | $247 | **−$60** (−24%) | 129% → 109% | 0.52 | −0.4% | no | −11 | −5 | −37 | −6 | IV crush (breakout stalled, IV bled) |
| D-2026-12-02-01 | NVDA 152.5P 12/02 | 10:20 → 11:31 | 0 | $242 | **−$69** (−29%) | 58% → 91% | −0.84 | +0.9% | no | −103 | −6 | +42 | −3 | wrong direction (0DTE) |
| D-2026-12-02-02 | INTC 61P 12/04 | 10:20 → 13:17 | 2 | $212 | **−$63** (−30%) | 56% → 82% | −0.73 | +2.8% | no | −103 | −2 | +49 | −7 | wrong direction |

IV in/out and Δ are re-solved from the mids. Days held for swing trades are 1–12, with a median of 7.

## Totals

| | Trades | Win rate | Avg win | Avg loss | Direction | Theta | Vega | Spread | P&L | Est. commissions |
|---|---|---|---|---|---|---|---|---|---|---|
| Swing | 8 | 38% (est. 28%) | +$125 | −$163 | −$12 | **−$379** | +$44 | −$93 | **−$441** | −$10 |
| Day | 12 | 50% (est. 41%) | +$116 | −$50 | +$237 | −$42 | +$262 | −$66 | **+$391** | −$16 |
| All | 20 | 45% | +$119 | −$102 | +$224 | **−$421** | +$306 | −$159 | **−$50** | −$26 |

- **After estimated commissions the book is −$76.** Without the suspect SPY trade it is −$299, or −$15.67 per trade.
- **Direction calls:** 10 of 20 trades had the underlying move the right way (50%: 4 of 8 swing, 6 of 12 day).
- **Same dollars in SPY** over the swing windows: −$57 (scorecard.md).

## Diagnosis: why the book loses money, ranked by $ lost

1. **No directional edge: wrong-direction trades lost $929.** Exactly half the trades had the underlying move the wrong way. That is a coin flip, not a signal.
   - The 10 wrong-direction trades lost $929. The 10 right-direction trades made $879.
   - The worst losers share one pattern: each bought in the direction of a move that was already stretched, then got the snap-back:
     - WMT put after a post-earnings drop (stock +4.7%)
     - INTC put after a −9% day and −48% month (+10.9%)
     - NVDA and INTC puts on 12/02 after −4% and −5% opens (+0.9% and +2.8%)
   - The "trend" and "opening-range breakdown" triggers caught the end of moves, not the start.
2. **Theta: −$421, all of it paid for nothing on the swing side.**
   - The swing book lost 19% of its premium to time decay, about $8 per day held, while its net direction P&L was −$12. So time decay alone is the swing book's loss.
   - DIS lost $153 of theta in 6 days on a 9-DTE option held through earnings, even though the stock went the right way.
   - AAPL was a 0.27-delta call (est. 16% chance) where decay cost as much as the wrong move.
3. **Costs: −$185 (spread −$159 plus about −$26 of unbooked commissions), 3.6% of premium per round trip.**
   - That is 3.7 times the book's net loss.
   - The log never counted commissions, so every P&L figure so far is overstated by about $1.30 per trade.
4. **Exits fill past their levels because they are checked every ~30 minutes: stops cost −$136 beyond the rule.**
   - Losers' fills: INTC swing −63% against a −50% stop (−$44 extra); NVDA 11/24 −35% against a −25% stop (−$26 extra).
   - The same gaps *helped* two winners by +$311: NVDA 11/20 closed at +118% against a +40% target, and SPY at +78%.
   - So the day book's profit leans on check-timing luck, not on the rule.
   - Without NVDA 11/20 and SPY, the other 10 day trades net **−$138**.
5. **Data integrity: the book's second-biggest "win" is probably a bad quote.**
   - D-2026-11-25-01 SPY 710C made +$223 (+78%) while SPY rose only 0.11% in 13 minutes. Vega accounts for $185 of that.
   - The entry ask of 2.87 implies IV of 13% (9.5% logged), against 21% at the exit. 5-minute bars show SPY at 703.81 at 12:00 and 707–710 from 12:15 to 12:45.
   - The 2.87 price fits SPY near 704, which suggests yfinance served an option quote 10–20 minutes older than the underlying price it was paired with [uncertain: the option quote timestamp was not logged].
   - Nothing checks that the option quote and the underlying price are from the same time. Every fill in the log carries this risk.

Smaller items:
- **IV crush cost two day trades $90.** That is the vega on NVDA 11/24 and CRWV, out of their combined $149 loss.
- **Only one trade was held through earnings:** DIS, which was before the desk rules.
- **Oversizing did not drive losses.** Every trade was within the $350 cap. But swing losers averaged −$163 against +$125 winners, because the −50% stop and +75% target with gap-through fills give a 0.76 win/loss ratio, too low for a 38% win rate.

**Verdict:** At 20 trades this cannot prove or disprove an edge. What the data does show is direction calls at 50% (a coin flip), steady theta and spread costs, and a day-book profit that depends on two trades, one of which probably rests on a stale quote. There is no evidence yet of positive expected value after costs.

## Mandate conflicts to decide before Phase 2

1. **Holding period "1 day to 6 weeks" against day trades.** All 12 day trades were opened and closed the same day, so the mandate as written forbids the current day-trade-only desk.
2. **"Data source: Alpha Vantage" only.**
   - Henry's Alpha Vantage key is free tier, so REALTIME_OPTIONS and HISTORICAL_OPTIONS return sample data. Every option quote in the log came from yfinance (allowed by CLAUDE.md).
   - Applied literally, the mandate means no trades and no option backtest.
   - The options are:
     - a premium Alpha Vantage plan (a paid service)
     - an explicit yfinance exception for live chains
     - a backtest on Alpha Vantage daily prices with *modeled* option prices, clearly labeled as a model and not as fills
3. **Long single-leg only.** The current hedger rules allow selling options (verticals, calendars). No hedge was ever opened (hedges.csv is empty), so no history is affected. Phase 2 removes the selling, as the mandate requires.
4. **Agents.** desk-md, quant-researcher and desk-hedger already exist in .claude/agents/. A risk/compliance agent does not exist yet.
