# Scorecard

Updated 2026-11-23 16:39 UTC by scorecard.py. Paper trading only.

| Book | Closed | Win rate | Avg win | Avg loss | Win/loss | Expectancy | Total P&L | Same $ in SPY |
|---|---|---|---|---|---|---|---|---|
| Swing | 5 | 20% | +$31.00 | −$150.25 | 0.21 | −$114.00 | −$570.00 | −$46.68 |
| Day | 2 | 100% | +$159.00 | — | — | +$159.00 | +$318.00 | +$0.00 |
| Hedges | 0 | — | — | — | — | — | +$0.00 | +$0.00 |
| All | 7 | 43% | +$116.33 | −$150.25 | 0.77 | −$36.00 | −$252.00 | −$46.68 |

- Open swing P&L at the last mark: +$153.00 (marks.csv)
- Book equity: $9901.00 on a $10000 paper book; peak $10161.00
- Max drawdown: 3.4%; current drawdown: 2.6%
- Kill switch: not triggered (limit 15%)
- Sample: 7 closed trades. Do not judge the strategy before 20.

## Book limits

- Open swing positions: 2 of 5
- Open hedge structures: 0 (net debit $0.00, counted in premium at risk)
- Premium at risk: $557.00 of $2000 (room $1443.00)
- Max risk per trade: $350 (3.5% of the book; the $350 cap is the ceiling)
- Sector Energy: 1 of 2 (XLE)
- Sector Financial Services: 1 of 2 (IREN)
