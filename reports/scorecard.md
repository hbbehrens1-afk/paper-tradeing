# Scorecard

Updated 2026-11-26 16:10 UTC by scorecard.py. Paper trading only.

| Book | Closed | Win rate | Avg win | Avg loss | Win/loss | Expectancy | Total P&L | Same $ in SPY |
|---|---|---|---|---|---|---|---|---|
| Swing | 7 | 43% | +$124.67 | −$150.25 | 0.83 | −$32.43 | −$227.00 | −$62.29 |
| Day | 6 | 67% | +$135.50 | −$46.00 | 2.95 | +$75.00 | +$450.00 | +$0.00 |
| Hedges | 0 | — | — | — | — | — | +$0.00 | +$0.00 |
| All | 13 | 54% | +$130.86 | −$115.50 | 1.13 | +$17.15 | +$223.00 | −$62.29 |

- Open swing P&L at the last mark: −$135.00 (marks.csv)
- Book equity: $10088.00 on a $10000 paper book; peak $10180.00
- Max drawdown: 3.4%; current drawdown: 0.9%
- Kill switch: not triggered (limit 15%)
- Sample: 13 closed trades. Do not judge the strategy before 20.

## Book limits

- Open swing positions: 1 of 5
- Open hedge structures: 0 (net debit $0.00, counted in premium at risk)
- Premium at risk: $340.00 of $2000 (room $1660.00)
- Max risk per trade: $350 (3.5% of the book; the $350 cap is the ceiling)
- Sector Technology: 1 of 2 (INTC)
