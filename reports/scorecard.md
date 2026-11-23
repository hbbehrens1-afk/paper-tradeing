# Scorecard

Updated 2026-11-23 19:42 UTC by scorecard.py. Paper trading only.

| Book | Closed | Win rate | Avg win | Avg loss | Win/loss | Expectancy | Total P&L | Same $ in SPY |
|---|---|---|---|---|---|---|---|---|
| Swing | 6 | 33% | +$83.00 | −$150.25 | 0.55 | −$72.50 | −$435.00 | −$55.13 |
| Day | 2 | 100% | +$159.00 | — | — | +$159.00 | +$318.00 | +$0.00 |
| Hedges | 0 | — | — | — | — | — | +$0.00 | +$0.00 |
| All | 8 | 50% | +$121.00 | −$150.25 | 0.81 | −$14.62 | −$117.00 | −$55.13 |

- Open swing P&L at the last mark: +$68.00 (marks.csv)
- Book equity: $9951.00 on a $10000 paper book; peak $10161.00
- Max drawdown: 3.4%; current drawdown: 2.1%
- Kill switch: not triggered (limit 15%)
- Sample: 8 closed trades. Do not judge the strategy before 20.

## Book limits

- Open swing positions: 1 of 5
- Open hedge structures: 0 (net debit $0.00, counted in premium at risk)
- Premium at risk: $392.00 of $2000 (room $1608.00)
- Max risk per trade: $350 (3.5% of the book; the $350 cap is the ceiling)
- Sector Financial Services: 1 of 2 (IREN)
