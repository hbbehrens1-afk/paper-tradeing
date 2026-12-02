# Scorecard

Updated 2026-12-02 15:21 UTC by scorecard.py. Paper trading only.

| Book | Closed | Win rate | Avg win | Avg loss | Win/loss | Expectancy | Total P&L | Same $ in SPY |
|---|---|---|---|---|---|---|---|---|
| Swing | 8 | 38% | +$124.67 | −$163.00 | 0.76 | −$55.12 | −$441.00 | −$56.78 |
| Day | 10 | 60% | +$115.50 | −$42.50 | 2.72 | +$52.30 | +$523.00 | +$0.00 |
| Hedges | 0 | — | — | — | — | — | +$0.00 | +$0.00 |
| All | 18 | 50% | +$118.56 | −$109.44 | 1.08 | +$4.56 | +$82.00 | −$56.78 |

- Open swing P&L at the last mark: +$0.00 (marks.csv)
- Book equity: $10082.00 on a $10000 paper book; peak $10180.00
- Max drawdown: 3.4%; current drawdown: 1.0%
- Kill switch: not triggered (limit 15%)
- Sample: 18 closed trades. Do not judge the strategy before 20.

## Book limits

- Open swing positions: 0 of 5
- Open hedge structures: 0 (net debit $0.00, counted in premium at risk)
- Premium at risk: $454.00 of $2000 (room $1546.00)
- Max risk per trade: $350 (3.5% of the book; the $350 cap is the ceiling)
