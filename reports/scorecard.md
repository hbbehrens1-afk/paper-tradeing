# Scorecard

Updated 2026-12-01 19:43 UTC by scorecard.py. Paper trading only.

| Book | Closed | Win rate | Avg win | Avg loss | Win/loss | Expectancy | Total P&L | Same $ in SPY |
|---|---|---|---|---|---|---|---|---|
| Swing | 8 | 38% | +$124.67 | −$163.00 | 0.76 | −$55.12 | −$441.00 | −$56.78 |
| Day | 7 | 71% | +$125.20 | −$46.00 | 2.72 | +$76.29 | +$534.00 | +$0.00 |
| Hedges | 0 | — | — | — | — | — | +$0.00 | +$0.00 |
| All | 15 | 53% | +$125.00 | −$129.57 | 0.96 | +$6.20 | +$93.00 | −$56.78 |

- Open swing P&L at the last mark: +$0.00 (marks.csv)
- Book equity: $10093.00 on a $10000 paper book; peak $10180.00
- Max drawdown: 3.4%; current drawdown: 0.9%
- Kill switch: not triggered (limit 15%)
- Sample: 15 closed trades. Do not judge the strategy before 20.

## Book limits

- Open swing positions: 0 of 5
- Open hedge structures: 0 (net debit $0.00, counted in premium at risk)
- Premium at risk: $525.00 of $2000 (room $1475.00)
- Max risk per trade: $350 (3.5% of the book; the $350 cap is the ceiling)
