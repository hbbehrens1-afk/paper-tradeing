# Post-mortem, 2026-11-19

Written before the desk rules took effect on 2026-11-19. It covers every trade logged from 2026-11-11 to 2026-11-19. Sources: trades.csv, daytrades.csv, pnl_history.csv, the journals, yfinance prices, and Alpha Vantage EARNINGS for AAPL. DIS's earnings date comes from the 2026-11-17 journal (an 8-K and news), because Alpha Vantage rate-limited that request.

## Closed trades

| Trade | Book | Contract | Entry → exit | P&L | Days held | Delta | IV | Earnings in window | Underlying move | Expiry ÷ planned hold | Exit |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-11-11-01 | swing | DIS 120C 11/20 | 3.50 → 1.62 | **−$188.00** (−53.7%) | 6 | 0.489 | 49.4% | **yes, 11/17** | 119.27 → 119.78 (+0.4%) | 9 / 7 = 1.3× | stop |
| 2026-11-11-02 | swing | AAPL 370C 12/11 | 3.25 → 1.43 | **−$182.00** (−56.0%) | 8 | **0.265** | 20.1% | no (reported 11/02) | 355.09 → 349.47 (−1.6%) | 30 / 23 = 1.3× | stop |
| 2026-11-11-03 | swing | XLF 59C 12/18 | 0.99 → 0.39 | **−$60.00** (−60.6%) | 7 | 0.472 | 14.7% | n/a (ETF) | 58.51 → 56.50 (−3.4%) | 37 / 30 = 1.2× | stop |
| D-2026-11-17-01 | day | NOW 92P 11/20 | 1.88 → 2.00 | **+$12.00** (+6.4%) | 0 | −0.440 | 48.0% | no | intraday | n/a | eod |

Still open (not scored): XLE 62.5P (+$83 at the 16:19 UTC mark), IREN 17P (+$43), WMT 125P (−$35, opened today).

## Scorecard (closed trades, both books)

| Metric | Value |
|---|---|
| Closed trades | 4 (3 swing, 1 day) |
| Win rate | 25% (1 of 4) |
| Average win | +$12.00 |
| Average loss | −$143.33 |
| Win/loss ratio | 0.08 |
| Expectancy per trade | −$104.50 |
| Total realized P&L | −$418.00 |
| Total incl. open marks | −$327.00 |
| Max drawdown | −$347 from the +$9 peak (11/12) to −$338 (11/17), **3.5%** of an assumed $10,000 book. Rows with unpriced trades are skipped. |
| Same dollars in SPY, closed trades | −$32.13 |

## Top 3 causes of the losses

1. **One correlated bet on a rising market, with about 13× leverage.** All three losers were calls opened on the same day (11/11) on large caps or financials. Over the same windows, the same $774 in SPY would have lost $32; the options lost $430. The market drift did the damage, and the book had no offset (risk.py and the correlation check started on 11/12).
2. **Expiry too close to the planned exit, so time decay ate the premium.** Every swing trade was planned to be held to within 7 days of expiry: expiry ÷ planned hold of 1.2–1.3×. AAPL fell only 1.6% but the option lost 56% in 8 days. XLF fell 3.4% and the option lost 61%. With so little time left over, theta and gamma made normal pullbacks hit the −50% stop.
3. **Weak entries that the new filters reject.** AAPL had delta 0.265 and a 15.5% estimated chance of profit, a lottery ticket. DIS was held through earnings at 49% IV: the stock rose 0.4% after a beat, yet the call lost 54% to IV crush. Under the new desk rules, AAPL fails the delta filter, DIS fails the earnings filter, and all three fail the expiry ≥ 2× hold filter.

Caveat: 4 closed trades is far too few to judge any strategy. These causes are what the data shows, not proof of skill or the lack of it.
