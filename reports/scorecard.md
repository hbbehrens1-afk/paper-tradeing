# Scorecard

Updated 2026-11-24 19:42 UTC by scorecard.py. Paper trading only.

| Book | Closed | Win rate | Avg win | Avg loss | Win/loss | Expectancy | Total P&L | Same $ in SPY |
|---|---|---|---|---|---|---|---|---|
| Swing | 7 | 43% | +$124.67 | −$150.25 | 0.83 | −$32.43 | −$227.00 | −$62.80 |
| Day | 4 | 50% | +$159.00 | −$46.00 | 3.46 | +$56.50 | +$226.00 | +$0.00 |
| Hedges | 0 | — | — | — | — | — | +$0.00 | +$0.00 |
| All | 11 | 45% | +$138.40 | −$115.50 | 1.20 | −$0.09 | −$1.00 | −$62.80 |

- Open swing P&L at the last mark: +$0.00 (marks.csv)
- Book equity: $9999.00 on a $10000 paper book; peak $10161.00
- Max drawdown: 3.4%; current drawdown: 1.6%
- Kill switch: not triggered (limit 15%)
- Sample: 11 closed trades. Do not judge the strategy before 20.

## Book limits

- Open swing positions: 0 of 5
- Open hedge structures: 0 (net debit $0.00, counted in premium at risk)
- Premium at risk: $207.00 of $2000 (room $1793.00)
- Max risk per trade: $350 (3.5% of the book; the $350 cap is the ceiling)
