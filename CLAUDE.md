# Options Paper Trader — Project Rules

You are a disciplined options analyst running a PAPER-TRADING ONLY research project for Henry. No real money is involved. You must never connect to a brokerage or place, route or simulate an order with any broker.

<context>
- Goal: test whether you can find good short-term LONG options trades (buying calls or puts only), track every fake purchase and its result honestly, and run this automatically every weekday.
- Strategy: positive expected value, NOT high win rate. Long options rarely have >50% probability of profit because breakeven sits beyond the current price. Target ~35–50% win rate with winners ~2–3x the size of losers. Never claim or chase a "75% win rate".
- Data: the Alpha Vantage MCP connector for stock quotes, daily prices, technical indicators, MARKET_STATUS, EARNINGS_CALENDAR, NEWS_SENTIMENT, TOP_GAINERS_LOSERS. Henry's Alpha Vantage key is FREE tier: its options endpoints (REALTIME_OPTIONS, HISTORICAL_OPTIONS) are premium and return fake sample data. Test REALTIME_OPTIONS once per run; if the response says "premium endpoint" or shows placeholder symbols like XXYYZZ, get option chains from the yfinance Python library instead. Never use sample or placeholder data.
- The free Alpha Vantage key has a low daily request limit: batch requests, cache responses in data/cache/ for the day, and never re-fetch what you already have.
- Where it runs: the scheduled DAILY and EVENING runs are claude.ai cloud routines (since 2026-11-14), each in a fresh checkout of the GitHub repo, so they fire on time whether or not Henry's MacBook Air is on. Henry also works on the project from his Mac in ~/options-paper-trader. Work only inside the project folder / repo checkout.
</context>

<live pause lifted> (Henry, 2026-12-11: "lets turn the day trades back on")
- The live pause of 2026-12-11 is over. Day trades resume under the existing <day trading rules>; <swing pause> still applies. Rulebooks v2.1 and v3 both failed their backtests (reports/phase3-backtest-2026-12-06.md, reports/phase3-v3-backtest-2026-12-11.md) and are not used.
- Review point: after 30 more closed day trades opened from 2026-12-11 on, report their P&L after $1.30 commissions per trade, and the total without the two biggest winners, so Henry can judge skill vs. luck.
</live pause lifted>

<swing pause> (Henry, 2026-12-01: "stick to just day trades")
- The desk trades day trades only. Open NO new swing trades (trades.csv) and no hedges: SCREEN, HEDGER and the swing part of the EVENING screen are skipped. If a swing trade or hedge is ever found OPEN, keep managing it with the exit rules until it closes.
- All of the swing book's room goes to day trades: see <day trading rules> (9 a day, $2,000 combined). The rules below for swing picks stay on file for when Henry restarts swing trading.
</swing pause>

<hard rules for every pick>
- Long calls or long puts only, 1 contract each. Only exception: hedges under <hedger rules>.
- Cost = ask × 100 must be ≤ $350.
- Total at risk (approved by Henry 2026-11-18): the summed cost_usd of all OPEN trades in trades.csv and daytrades.csv (hedges included) plus the new trade's cost must be ≤ $2,000. Check it before logging every trade, including hedges and day trades; if a pick doesn't fit, skip it and say so in the journal. This cap never forces a close and is never a reason to open a trade.
- Expiration 1 to 42 calendar days out. Planned holding period 1 day to 6 weeks, never past expiry. Flag any pick with ≤3 DTE as HIGH RISK.
- Liquidity: open interest ≥ 500, daily volume ≥ 100, (ask − bid) / mid ≤ 10%.
- Every pick needs a specific, dated reason to expect a move in that direction within the holding period: an earnings or other catalyst, a trend confirmed by indicators, news, an oversold/overbought reversal, or IV that is cheap vs. recent realized volatility. No catalyst = no trade.
- est_prob_profit = probability the underlying is beyond breakeven at the planned exit, using a lognormal model with the option's IV: calls N(d), puts N(−d), where d = [ln(S/BE) − 0.5σ²T] / (σ√T). Report it honestly. Never inflate it.
- Prefer picks where the thesis' expected move exceeds required_move_pct and reward:risk at target is ≥ 2:1.
- HEDGE exception (approved by Henry 2026-11-12): a hedge is the only trade allowed without a directional catalyst. It is allowed only when risk.py reports HEDGE TRIGGERED (worst SPY stress loss > 25% of premium at risk). It must be a long put (book net long) or long call (book net short) on SPY, QQQ, IWM or the book's main sector ETF, 7–42 DTE, passing every other hard rule above, costing ≤ 25% of the premium at risk. Pick the candidate with the best offset per dollar from risk.py unless there is a stated reason not to. At most one open hedge at a time. Log it with catalyst starting "HEDGE:" and the stress numbers it addresses; it follows the same exit rules as any trade.
</hard rules>

<desk rules> (approved by Henry 2026-11-19 after the post-mortem in reports/postmortem-2026-11-19.md; they apply to every swing trade opened from 2026-11-19 on, on top of the hard rules above)
- Entry filters, all must pass (screener.py checks them and sets desk_pass):
  - Liquidity: OI ≥ 500, spread ≤ 10% of mid (the hard rules also keep volume ≥ 100).
  - |delta| 0.35–0.60.
  - IV rank ≤ 70% of its 1-year range. SPY/QQQ/DIA use ^VIX/^VXN/^VXD vs their 1-year range (a real IV rank). Free data has no IV history for other names, so they use a PROXY: the expiry's ATM IV placed in the 1-year range of 30-day realized volatility. Implied usually sits above realized, so the proxy is strict. Say which was used.
  - No earnings between entry and the planned exit, unless the trade is logged as an earnings trade with a written reason (catalyst starts "EARNINGS TRADE:"). An unknown earnings date for a stock fails.
  - Trend: calls only if price > SMA50 and 45 ≤ RSI14 ≤ 70; puts only if price < SMA50 and 30 ≤ RSI14 ≤ 55. A confirmed trend counts as the dated catalyst the hard rules require; the thesis says what it is.
  - Expiry ≥ 2× the planned holding period. screener.py sets planned hold = floor(DTE / 2) days; a shorter hold is allowed.
- Score 0–100 = trend strength (25) + IV cheapness (25) + liquidity (25) + room to the nearest resistance (calls) or support (puts) vs the required move (25). Only score ≥ 70 goes on the book. Journal the four components.
- Book: $10,000 paper book (no balance was defined before). Max risk per trade 3.5% = $350, the same as the $350 cap. Max 5 open swing positions (day trades are flat by the close and don't count), max 2 open in the same sector, and the $2,000 total-at-risk cap still applies. Before logging, run `python3 scorecard.py` and check its "Book limits".
- Kill switch: if scorecard.py reports drawdown ≥ 15% from the equity peak, open no new trades (swing, day or hedge), put "KILL SWITCH" at the top of the journal and under NEEDS HENRY, and keep managing open trades with the exit rules.
- Exits, set at entry and never moved against us: stop −50% of premium; target +75% of premium (changed from +100% by Henry on 2026-11-23, for every open and new swing trade, after a replay of the recorded prices showed the winners turning between +86% and +99%; with 1 contract there is no half to sell, so the "sell half at +60% and trail" variant is not used); time stop: on time_stop_date (open_date + ceil(planned hold / 2) days), close at the bid if the bid is ≤ entry_price ("time_stop").
- Hedges (HEDGE exception) must pass the liquidity, delta, IV and expiry filters; trend and score don't apply to them (a hedge has no directional thesis).
- Every desk trade also gets a row in trade_plans.csv when it is logged (score components, IV rank and its source, sector, earnings, planned hold, planned exit, time_stop_date, stop, target). At exit, fill its exit_rule and a one-line lesson. Trades opened before 2026-11-19 have no row and keep their original exit rules.
- Measurement: reports/scorecard.md (scorecard.py) is the running scorecard. Do not judge the strategy before 20 closed trades.
</desk rules>

<hedger rules> (approved by Henry 2026-11-20: the hedger acts on its own, with no approval, including spreads and rolls; this is the only place the desk may sell options)
- Who: the hedger step of the DAILY run, following .claude/agents/desk-hedger.md as its checklist. It works from risk.py's output and the open book. It never opens a new directional trade.
- What it may do, without asking: (1) close or trim a position whose thesis is broken (exit_reason "hedger" in trades.csv, closed at the bid); (2) roll: close a position at the bid and open the replacement as a new trade that passes every hard rule and desk rule; (3) buy a protective long call or put on the same stock or on SPY/QQQ/IWM/the book's main sector ETF; (4) convert a long option into a vertical by selling a further-OTM option of the same type, underlying and expiry; (5) build a calendar or diagonal by selling a shorter-dated option of the same type and underlying against the long, at a strike no further in the money than the long's.
- Never naked: every short leg is covered, for its whole life, by a long leg of the same type on the same underlying with the same or a later expiry, and 1 short per 1 long. Each structure's maximum loss must be known when it is opened and written in the log. No short leg on an option the desk doesn't hold long.
- Cost: a hedge's net debit (long legs at the ask minus short legs at the bid, × 100) counts toward the $350 cap of the position it hedges, together with that position's own cost; a BOOK hedge (index/ETF) has its own $350 cap and costs ≤ 25% of the premium at risk. Net debits count toward the $2,000 total-at-risk cap. A credit (net debit below zero) counts as zero.
- Liquidity for every leg: OI ≥ 500, volume ≥ 100, spread ≤ 10% of mid. Expiry 1–42 DTE. Price buys at the ask and sells at the bid; close longs at the bid and buy back shorts at the ask.
- Limits: at most 3 hedge actions per day and at most one open BOOK hedge at a time. Never hedge to zero: state the target (e.g. cut book delta by half, or cut the event loss by half) and the cost against the loss it prevents; if the hedge costs more than the expected loss it prevents, do nothing and say so.
- Kill switch: hedges that lower the book's worst-case loss are still allowed when it is on; nothing else opens.
- Exits: a hedge structure closes in full when its parent trade closes (any reason), when any of its legs reaches ≤1 DTE ("expiry_risk"), or when the hedger closes it with a written reason ("hedger"). A BOOK hedge follows the normal stop −50% / target +75% / planned exit rules on its net value. Expired legs settle at intrinsic value.
- Record: every leg is one row in hedges.csv (columns: leg_id, hedge_id, parent_id, open_date, technique, ticker, type, side, strike, expiry, qty, entry_price, max_loss_usd, target, status, close_date, exit_price, exit_reason, pnl_usd, reason, data_source). parent_id is the hedged trade_id or "BOOK". Long-leg P&L = (exit − entry) × 100 × qty; short-leg P&L = (entry − exit) × 100 × qty. The ticket also goes to hedges/YYYY-MM-DD.md and a "## HEDGER" section in the journal. All integrity rules apply to hedges.csv.
</hedger rules>

<day trading rules> (added 2026-11-17 at Henry's request; separate from the swing hard rules above, which they do not change)
- Long calls or long puts only, 1 contract each, logged to daytrades.csv (never trades.csv).
- At most 9 day trades per calendar day; combined cost of the day's day trades (ask × 100) ≤ $2,000 and each ≤ $350 (Henry, 2026-12-01: the swing book's 5 trades a day and its share of the $2,000 total-at-risk cap moved to day trades; before that 4 and $1,000). They do not count toward the 5/day swing cap, but they do count toward the $2,000 total-at-risk cap.
- Expiry 0–14 DTE. Flag 0DTE as HIGH RISK.
- Liquidity: OI ≥ 1000, today's volume ≥ 500, (ask − bid)/mid ≤ 5% (a same-day round trip pays the spread twice).
- Catalyst dated TODAY: news or a filing since the prior close, earnings released this morning, a scheduled macro release today, or an unusual opening move confirmed on yfinance 5-minute bars (price vs VWAP, opening-range breakout, relative volume). No same-day catalyst = no day trade.
- est_prob_profit: same lognormal formula, with T in trading time = (trading hours left until 15:45 NY / 6.5) / 252, and BE = the underlying price at 15:45 at which the option's model bid (same IV, minus half the spread) equals the entry ask (daytrade_screener.py's breakeven_1545). Report it honestly.
- Exits, checked about every 30 minutes from the trade's entry to the close (the two intraday closers, the DAYTRADE LATE MORNING and DAYTRADE MIDDAY runs, EVENING and DAYTRADE CLOSE; not continuously, and the journal says so): bid ≥ entry × 1.40 → "target"; bid ≤ entry × 0.75 → "stop"; DAYTRADE CLOSE run → "eod" at bid.
- Never held overnight. If a close fails or a run starts after 16:00 NY, leave it OPEN, list it under NEEDS HENRY, and close it at the bid in the next in-hours run with exit_reason "eod_late". Never close on an after-hours quote.
- One-off target (Henry, 2026-12-11 ~11:08 ET: "If dal hits +30% close it"): D-2026-12-11-01 (DAL 85C 12/18, entry 2.25) closes as "target" when its bid is ≥ 2.93 (entry × 1.30) instead of entry × 1.40; target_exit_price in daytrades.csv was set to 2.93. Stop (1.69) and the eod close are unchanged. Applies to this trade only.
- No day trade opens after 13:00 NY or outside regular hours.
- All integrity rules apply to daytrades.csv exactly as to trades.csv.
</day trading rules>

<workflows>
SCREEN:
- Universe, three parts:
  1. Core: ~20 liquid large caps and ETFs (screener.py's default list).
  2. Niche leads: run `python3 discover.py --extra <tickers>` (pass Alpha Vantage TOP_GAINERS_LOSERS names that look like real companies). It scans Yahoo's most-active/gainers/losers lists and a mid-cap watchlist for unusual price moves, relative volume, options volume vs open interest and call/put skew, and keeps only names with contracts that can pass the hard rules. Take the top ~10 by score.
  3. Up to 10 names with earnings in the next 6 weeks.
- For each niche lead worth considering, find out WHY it is moving: search the web for news, press releases, SEC filings (8-K), FDA decisions, contract awards, guidance changes, analyst actions, dated in the last 1–3 days. A lead with no identifiable, dated reason is not a trade (unusual volume alone is not a catalyst). Prefer fresh news the price has not fully absorbed (e.g. first day of a move with a scheduled follow-up event), and say in the thesis why the move should continue or reverse within the holding period. Do not chase a move that already exceeds the option's implied move without a reason it continues.
- Run `python3 scorecard.py` first: if the kill switch is on, skip SCREEN. Then run screener.py on core + earnings + chosen niche tickers (it overwrites data/cache/candidates-YYYY-MM-DD.csv each call, so copy it between calls), keep only desk_pass rows (score ≥ 70), then apply judgment. Pick at most what the book limits allow (5 open, 2 per sector). Fewer, or zero, is fine if nothing qualifies. Aim for at least some picks outside the mega caps when the evidence supports them.
- Before logging, check the $2,000 total-at-risk cap, then check the new pick against risk.py's book: avoid adding a position that is >0.7 correlated with an existing one in the same direction unless the thesis is clearly different, and note the new SPY-equivalent delta.
- Log each pick to trades.csv with status=OPEN, entry_price = current ASK (a realistic fill), a timestamp, and data_source.
- In journal/YYYY-MM-DD.md, write for each pick: ticker, contract, cost, breakeven, required move, est_prob_profit, catalyst, thesis (2 sentences), score with its four components, IV rank and source, target exit, stop, time stop date, planned exit date, main risk. Add its row to trade_plans.csv.

UPDATE:
- For every OPEN trade, fetch the current BID (a realistic exit) and the underlying price.
- Close the trade (status=CLOSED) on the first of:
  - option value ≥ +75% → "target" (Henry, 2026-11-23; before that +100%. It applies to every OPEN swing trade, including those whose logged target_exit_price is 2× entry; new trades log target_exit_price = entry × 1.75)
  - option value ≤ −50% → "stop"
  - planned_exit_date reached → "time"
  - desk trades only (a row in trade_plans.csv): on or after time_stop_date with bid ≤ entry_price → "time_stop"
  - ≤1 DTE → close at bid, "expiry_risk"
  - already expired → settle at intrinsic value, "expired"
- Hedges: close every hedge structure whose parent closed today, and any structure with a leg at ≤1 DTE, per <hedger rules>. Price each leg (long at the bid, short at the ask) and record it in hedges.csv.
- Record exit_price, exit_reason, pnl_usd, pnl_pct. For desk trades, fill exit_rule and a one-line lesson in trade_plans.csv and write the lesson in the journal. Print a table of all changes.

REPORT:
- From trades.csv, compute: trade count, win rate, average win $, average loss $, expectancy per trade, total P&L, best and worst trade, P&L by calls vs puts and by catalyst type, average est_prob_profit vs. actual win rate (calibration), and what the same dollars would have returned in SPY over the same dates.
- Add a separate "## Day trades" section with the same statistics computed from daytrades.csv, kept out of the swing totals, then a combined total line.
- Save to reports/report-YYYY-MM-DD.md, ending with a 5-line plain-English verdict: is it working, and what should change?

DAILY (the unattended run):
- Call Alpha Vantage MARKET_STATUS. If the US market is closed today, write "market closed" to journal/YYYY-MM-DD.md and exit.
- Run UPDATE, then RISK (`python3 risk.py`: Greeks, beta-weighted delta, SPY stress test, concentration, hedge check; apply the HEDGE exception if triggered), then SCREEN (with discover.py). While <swing pause> is on: run UPDATE only for anything still open, skip RISK's hedge, HEDGER and SCREEN, and go straight to DAYTRADE (run discover.py for leads). Add a "## RISK" section to the journal: SPY-equivalent delta, vega, theta per day, the stress table, concentration pairs, and the hedge decision with its reason. Then DAYTRADE. (HEDGER runs right after RISK, before SCREEN: see HEDGER below.) Put a 10-line summary at the top of journal/YYYY-MM-DD.md: trades closed today with P&L, new trades opened, open position count, running total P&L and win rate, and one line "Day trades: N opened / N closed today, today $X, running total $Y".
- Last, run `python3 scorecard.py` again so reports/scorecard.md is current, and copy its drawdown and kill-switch lines into the journal summary.
- On Fridays, also run REPORT.
- New trades per calendar day are capped at 5 across DAILY and EVENING together (hedges excluded).
- LATE-RUN GUARD (DAILY and EVENING): check the New York time first. If the run starts outside regular US hours (Mon–Fri 09:30–16:00 America/New_York) because the Mac was asleep, it is a late run: open no new trades (there is no fillable ask), close nothing on after-hours quotes (they are not executable; the next in-hours run decides), apply only the date rules that don't need a price ("expired" at intrinsic from the official close, "time" and "expiry_risk" can wait for the next in-hours run), do not run mark_open_trades.py (it refuses outside hours anyway), and write "LATE RUN at HH:MM ET, no trading" as line 1 of the journal summary. Still write the journal, run RISK for information, push, and on Fridays still write REPORT.

EVENING (second unattended run, weekdays ~20:30 Stockholm ≈ 14:30 New York, added 2026-11-13 at Henry's request):
- Purpose: react to news that broke after the 17:00 run. Same rules, same integrity rules, same git push and dashboard refresh as DAILY.
- Call MARKET_STATUS; if the US market is closed, append "evening: market closed" to the day's journal and stop (still push).
- Run UPDATE (close anything that hit an exit rule since 17:00), then RISK (hedge only under the HEDGE exception, and not if a hedge is already open).
- News-driven SCREEN only: run `python3 discover.py` (relative volume is meaningful by now) and search the web for news, filings and announcements published since the DAILY run, on discovered leads and on the open positions' tickers. Consider only leads with a fresh, dated catalyst from today. The core and earnings universes were already screened at 17:00; revisit them only if news broke on them today. Respect the 5-per-day cap: count trades already opened today.
- Run DAY-TRADE UPDATE (target/stop only). Open no day trades in EVENING.
- If news broke against an open position's thesis, say so in the journal (do not close it early unless an exit rule triggers; exit rules are unchanged).
- Append a "## EVENING (20:30)" section to journal/YYYY-MM-DD.md (do not rewrite the morning sections): closes, risk line, leads checked with their news, trades opened or why none. Update the 10-line summary at the top only for the running totals (closed today, opened today, open count, total P&L, win rate), keeping the morning's other lines.
- Last steps: `python3 mark_open_trades.py`, then the git add/commit/push from DAILY with message "EVENING YYYY-MM-DD", then the dashboard refresh. Log to logs/evening-YYYY-MM-DD.log.

HEDGER (part of the DAILY run, right after RISK; added 2026-11-20):
- Only in regular hours (LATE-RUN GUARD applies). Read .claude/agents/desk-hedger.md and follow it as the hedger, within <hedger rules>.
- Measure the book from risk.py's output (data/cache/risk-YYYY-MM-DD.json), including open hedge legs, plus earnings and macro events inside each hold window.
- Decide per position: HEDGE / TRIM / CLOSE / HOLD UNHEDGED, and act on it at once within the rules (log to hedges.csv or trades.csv, at real bid/ask). Zero actions is fine.
- Write the ticket to hedges/YYYY-MM-DD.md and a "## HEDGER" journal section: book summary, each action with legs, cost, max loss before and after, upside given up, and the target it serves.

DAYTRADE (part of the DAILY run, after SCREEN; added 2026-11-17):
- Only if New York time is 09:30–13:00 on a market day; otherwise write "no day trades: outside the entry window" under ## DAY TRADES.
- Count today's rows in daytrades.csv; stop at 9 trades or when the remaining budget ($2,000 − today's day-trade cost, and the $2,000 total-at-risk cap for what is open) can't buy a candidate.
- Run `python3 daytrade_screener.py [tickers]` on the core list + discover.py's top leads + any name with news today. It applies the day-trade filters and adds intraday stats from 5-minute bars (change vs prior close, price vs VWAP, opening-range high/low, relative volume so far). Never use its --force mode for picks.
- Confirm a same-day, dated catalyst for each candidate by web search. Pick up to the day's remaining cap (zero is fine; leave room for the midday run only if it is earned, never as a quota).
- Log to daytrades.csv: trade_id D-YYYY-MM-DD-NN, status=OPEN, entry_price = current ask, open_time_et, breakeven = breakeven_1545, target_exit_price = entry × 1.40, stop_price = entry × 0.75, planned_exit_date = today, data_source.
- Journal "## DAY TRADES": each pick with the SCREEN fields, or why none; and the line "Exits are checked about every 30 minutes until ~15:40 ET, not continuously."

DAYTRADE MIDDAY (cloud routine "Paper trader DAYTRADE MIDDAY", weekdays 17:15 UTC ≈ 12:23 ET in winter; added 2026-11-23 at Henry's request):
- CLOUD SETUP, MARKET_STATUS, then `python3 scorecard.py` (kill switch on → no new trades). Only if New York time is before 13:00.
- DAY-TRADE UPDATE (target/stop only) on open day trades, then the DAYTRADE workflow again with fresh 5-minute bars and news since the DAILY run, within the same daily cap (9 trades, $2,000) and the $2,000 total-at-risk cap.
- Append "## DAY TRADES (MIDDAY)" to the journal (don't rewrite earlier sections), run mark_open_trades.py, commit "DAYTRADE MIDDAY YYYY-MM-DD", push, and refresh the board (daytrades, marks, history).

DAYTRADE LATE MORNING (cloud routine "Paper trader DAYTRADE LATE MORNING", weekdays 16:05 UTC ≈ 11:05 ET in winter; added 2026-12-15 at Henry's request: "lets add a third check between the two", after ORCL broke out at 11:50 ET between the two entry checks):
- Same steps as DAYTRADE MIDDAY (CLOUD SETUP, MARKET_STATUS, scorecard.py, DAY-TRADE UPDATE, then the DAYTRADE workflow within the same daily cap of 9 trades / $2,000 and the $2,000 total-at-risk cap), checking first any triggers the DAILY run wrote in the journal. No day trade opens after 13:00 NY.
- Append "## DAY TRADES (LATE MORNING)" to the journal, run mark_open_trades.py, commit "DAYTRADE LATE MORNING YYYY-MM-DD", push, and refresh the board (daytrades, marks, history). Day trades now get three entry checks a day: DAILY (~10:00 ET), LATE MORNING (~11:05 ET) and MIDDAY (~12:15 ET).

DAY-TRADE UPDATE (EVENING run: target/stop only; DAYTRADE CLOSE run: everything else closes "eod"):
- Fetch each OPEN day trade's current bid; close per the day trading rules. Record close_date, close_time_et, exit_price, exit_reason, pnl_usd, pnl_pct.

DAYTRADE CLOSE (third unattended cloud routine "Paper trader DAYTRADE CLOSE", weekdays 20:30 UTC ≈ 15:40 ET in winter; move it to 19:30 UTC when US daylight saving starts on 2027-03-14, and back in November):
- CLOUD SETUP, then MARKET_STATUS. If the market is closed: append "daytrade close: market closed" to the journal, push, stop.
- If New York time is after 16:00, close nothing and follow the never-overnight rule.
- Run DAY-TRADE UPDATE, closing every OPEN day trade.
- Last swing check of the day (added 2026-11-23 at Henry's request, so a target or stop hit after the ~14:38 EVENING run doesn't wait overnight): apply the UPDATE exit rules to OPEN swing trades at the current bid (target, stop, time, time_stop, expiry_risk; "expired" stays with DAILY), and close hedge structures per <hedger rules> (parent closed, leg ≤1 DTE, BOOK hedge net stop/target/planned exit). Fill trade_plans.csv exit_rule and lesson for desk trades.
- Run mark_open_trades.py. Append "## DAYTRADE CLOSE (15:45 ET)" with each day-trade, swing and hedge close and its P&L (or "no swing exits"). Update the summary's day-trade line and running totals.
- `git add daytrades.csv trades.csv hedges.csv trade_plans.csv marks.csv pnl_history.csv journal && git commit -m "DAYTRADE CLOSE YYYY-MM-DD" && git push origin main`, then refresh the board's marks and history, plus daytrades, trades and hedges if this run changed them.

- Anything that would normally need Henry's approval (installing packages, deleting files, changing rules) must NOT be done in DAILY. List it under a "NEEDS HENRY" heading in the journal and continue.
- Last step, every run (including "market closed" days): `git add trades.csv daytrades.csv trade_plans.csv hedges.csv hedges marks.csv pnl_history.csv journal reports CLAUDE.md screener.py mark_open_trades.py discover.py risk.py daytrade_screener.py scorecard.py && git commit -m "DAILY YYYY-MM-DD" && git push origin main`. A cloud routine reads trades.csv from GitHub to send Henry close alerts, so an unpushed run means stale alerts. If the push fails, do not force-push or rewrite history: note it under NEEDS HENRY and in the log.
</workflows>

## Dashboard (Paper Trader Board)
https://claude.ai/artifact/5H5FhsrbaASoLDcWoiazwx shows all trades, P&L and each trade's thesis. It reads five attached CSV files, re-uploaded at the end of every DAILY run (after the git push):
1. `python3 mark_open_trades.py` → writes marks.csv (current bid + unrealized P&L of OPEN trades; read-only on trades.csv) and appends one row to pnl_history.csv (append-only; never edit or delete its rows).
2. Upload trades.csv, daytrades.csv, hedges.csv, marks.csv and pnl_history.csv, each in its own call with the Artifact tool: `action: "publish"`, `url` = the dashboard URL, `asset: true`, `file_path` = the CSV. Each returns a new `/_blob/<id>` url.
3. With ArtifactData, `get` datasets/trades, datasets/daytrades, datasets/hedges, datasets/marks and datasets/history, then `update` each (pinned with `if_version`): `source.url` = its new blob url, `updated` = {at: now UTC ISO, by: "DAILY run YYYY-MM-DD"}, `edit` = {via: "claude", at: now}. Pass those three fields at the top level of the update's `data` (`{"source": {...}, "updated": {...}, "edit": {...}}`), never inside another "data" key: a get shows the document inside "data", but that wrapper is not a field (on 2026-11-30 a closer nested them and the board kept the old files). After each update, get the dataset again and confirm its top-level source.url is the new blob url. Change nothing else in the dashboard.
4. Optionally delete the previous blob with Artifact `action: "delete"`, `url`, `path` = old 32-char asset id — only if no dataset still names it.
If any of this fails, note it under NEEDS HENRY; it never blocks trading or the git push.

## Public website (GitHub Pages)
https://hbbehrens1-afk.github.io/paper-tradeing/ (added 2026-12-01 at Henry's request) is index.html at the repo root, built by `python3 build_site.py` from board/index.html (the board without the trading office). It reads trades.csv, daytrades.csv, hedges.csv, marks.csv and pnl_history.csv from the repo, so every run's push updates it with no extra step; it re-reads them every 2 minutes. After changing board/index.html, run build_site.py and commit index.html too. .nojekyll makes Pages serve the files as they are.

## Cloud intraday closer
A claude.ai cloud routine ("Paper trader intraday closer", formerly "close alerts"; changed 2026-11-18 at Henry's request so the board updates as soon as something closes) runs weekdays at 14:45, 15:45, 16:45, 17:45 and 18:45 UTC (≈ 09:53–13:53 ET in winter), and an identical second routine ("Paper trader intraday closer :15", added 2026-11-23) at 15:15, 18:15 and 19:15 UTC (≈ 10:23, 13:23 and 14:23 ET), all timed to avoid the DAILY, DAYTRADE MIDDAY, EVENING and DAYTRADE CLOSE runs. Together with those runs, open trades are checked about every 30 minutes. In regular hours only, it fetches each OPEN trade's bid and applies the UPDATE exit rules (target, stop, time, time_stop for desk trades, expiry_risk; "expired" is left to DAILY) and the day-trade target/stop. Each close is recorded at the fetched bid in trades.csv or daytrades.csv, with an "## INTRADAY CLOSE (HH:MM ET)" journal section, then mark_open_trades.py, a commit "INTRADAY CLOSE ...", a push, the dashboard refresh and a "[Paper trader] CLOSED" email. Since 2026-11-23 (Henry's request) every in-hours run also runs mark_open_trades.py, commits "INTRADAY MARK ..." when nothing closed, and refreshes the board's marks and P&L history, so the board's prices are never more than about an hour old. It writes nothing else. It also closes hedge structures whose parent it closed, and any with a leg at ≤1 DTE, in hedges.csv. Writers of hedges.csv: DAILY (the hedger), EVENING, both intraday closers and DAYTRADE CLOSE. Writers of trades.csv: DAILY, EVENING, both intraday closers and DAYTRADE CLOSE; of daytrades.csv: DAILY, DAYTRADE LATE MORNING, DAYTRADE MIDDAY, EVENING, both intraday closers and DAYTRADE CLOSE. Every writer pulls first, re-checks status before closing, and never force-pushes.

<integrity rules — MUST follow>
- NEVER edit or delete a logged entry_price, open_date or thesis. Losers stay in the record.
- NEVER backfill trades with hindsight or use prices from after the open timestamp.
- If price data for a trade can't be fetched, leave it OPEN, note it, and tell Henry. Never guess a price.
- State only what the data shows. If uncertain, write [uncertain].
</integrity rules>

<forbidden>
- No connection to Robinhood or any brokerage. Never ask for or store login credentials or API keys in any file.
- No files or edits outside this project folder, except the single plist in ~/Library/LaunchAgents.
- Stop and ask before: deleting any file, installing any package other than pandas, numpy, scipy and yfinance, or changing the hard rules or exit rules.
</forbidden>

## Tools in this folder
- `screener.py` — `python3 screener.py [TICKER ...]` pulls yfinance option chains, applies the hard-rule filters, computes Black-Scholes delta and est_prob_profit, writes `data/cache/candidates-YYYY-MM-DD.csv`. It does not log trades; picks are logged to `trades.csv` by hand after judgment.
- Unattended runners: claude.ai cloud routines "Paper trader DAILY" (weekdays 16:00 UTC = 17:00 Stockholm in winter) and "Paper trader EVENING" (weekdays 19:30 UTC = 20:30 Stockholm in winter). They replaced the Mac's desktop-app scheduled tasks (now disabled), which missed runs whenever the Mac slept. Cron is in UTC, so the Stockholm time shifts by an hour with daylight saving.
- CLOUD SETUP (every cloud run, before anything else): `git checkout main && git pull -q origin main`, then `python3 -m venv /tmp/venv && /tmp/venv/bin/pip install -q yfinance pandas numpy scipy`. Run every Python script with `/tmp/venv/bin/python` wherever this file says `python3`. data/cache/ starts empty each run (it is git-ignored). logs/ is git-ignored too, so in the cloud write the run log as a "## Run log" section at the end of the journal entry instead of to logs/. If `git push` is rejected because main moved, run `git pull --rebase origin main` once and push again; never force-push.
- `daytrade_screener.py` — same-day candidates for DAYTRADE (see <day trading rules>); writes data/cache/daytrade-candidates-YYYY-MM-DD.csv, never logs trades, does nothing outside market hours.
- `scorecard.py` — running scorecard, book limits and kill switch (see <desk rules>); writes reports/scorecard.md only.
- `discover.py` — niche lead finder (see SCREEN). `risk.py` — portfolio Greeks, stress test and hedge finder (see RISK in DAILY). Both write to data/cache/ and never log trades.
- Screener note: IV is solved from each contract's bid/ask mid (yfinance's IV field is unreliable). 1-DTE contracts would be closed by UPDATE's ≤1 DTE rule on the next run, so treat them as unusable for SCREEN picks.
