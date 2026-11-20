# Book loss diagnosis: direction vs theta vs vega vs costs (2026-11-20)

**Anecdotal: 4 closed trades (3 swing, 1 day trade).** Nothing here is statistically meaningful. It is an accounting of where $418 went, not evidence of an edge or the lack of one.

## Question
For every closed trade, how much of the P&L came from direction, theta, vega and the bid-ask spread? Which one is doing the damage, and does that support or undercut the desk rules adopted 2026-11-19?

## Verdict: NEEDS MORE DATA
Theta was the biggest loss: −$269 of −$418 realized. Most of it is one trade, the DIS pre-earnings call (−$153). The desk rules would have blocked the two trades where theta did the most damage (DIS, AAPL). They do nothing about the direction loss on XLF, which would probably pass every rule. Re-run this at 20 closed desk trades.

## Result
Black-Scholes full revaluation, path-free (entry mid → exit mid), r = 4%, no dividends. The order is **theta → direction → vega**: time passes first, then the stock moves at entry IV, then IV changes. Cost = half-spread paid at entry plus half-spread paid at exit. Entry and exit IV are solved from the mids, so the residual is 0 by construction. The real uncertainty is the ordering, so the reverse order (vega → direction → theta) is shown in brackets.

**Closed (realized), $ per contract**

| Trade | Move | Held | IV in→out | Direction | Theta | Vega | Cost | Resid | Total |
|---|---|---|---|---|---|---|---|---|---|
| DIS 120C 11/20 | +0.4% | 5.9d | 49%→40%* | +24 [+25] | **−153** [−127] | −39 [−66] | −20* | 0 | **−188** |
| AAPL 370C 12/11 | −1.6% | 7.9d | 20%→22% | **−101** [−134] | −98 [−85] | +29 [+48] | −12 | 0 | **−182** |
| XLF 59C 12/18 | −3.4% | 6.8d | 15%→19%* | **−62** [−75] | −12 [−11] | +19 [+30] | −4* | 0 | **−60** |
| NOW 92P 11/20 (day) | −0.2% | 0.2d | 62%→68%** | +7 | −6 | +19 | −8** | 0 | **+12** |
| **Sum** | | | | **−133** [−177] | **−269** [−230] | **+27** [+32] | **−44** | 0 | **−418** |
| Swing only | | | | −139 | −263 | +8 | −36 | 0 | −430 |

\* Exit ask not recorded. Assumed equal to the entry spread in dollars (DIS 0.20, XLF 0.04). If the spread were doubled: DIS vega −29, cost −30; XLF vega +21, cost −6. Direction and theta don't change.
\*\* NOW entry bid not recorded. Assumed 1.80 (the exit spread of 0.08). The re-solved entry IV of 62% differs from the logged 48%, probably because the day-trade screener uses a different time convention. It doesn't matter for a $12 trade.

**Open (UNREALIZED, marks.csv 2026-11-19 14:48 ET)**

| Trade | Direction | Theta | Vega | Cost | Total |
|---|---|---|---|---|---|
| XLE 62.5P 12/18 | +103 | −20 | +19 | −8 | +94 |
| IREN 17P 12/18 | +96 | −11 | −5 | −7 | +73 |
| WMT 125P 12/18 | −85 | −1 | +61 | −20 | −44 |
| NFLX 59P 11/27 | +39 | −1 | −2 | −7 | +30 |
| **Sum** | **+153** | −33 | +73 | −41 | **+153** |

Reading:
- **DIS is a theta/IV-crush trade.** It was a 9-DTE call bought at 49% IV, which was 2.16× its 23% 20-day realized vol, with earnings inside the hold. Theta plus vega comes to −$192, more than the whole −$188 loss. Direction was slightly positive. The split between theta and vega depends on the ordering (vega −39 to −66). Either way, the event premium bled out.
- **AAPL is half direction, half theta.** The contract was 0.265 delta and 4% OTM, held 8 days, and the stock fell 1.6%.
- **XLF is direction.** The stock fell 3.4% against the call. Theta was small (37 DTE) and IV rose.
- Costs are about 10% of the loss ($44). The spread is not the problem.
- All three swing losers were calls bought on the same day. Their direction losses came together in the 11/12–11/18 market decline, so they are one correlated bet, not three independent ones.

**Desk rules vs these trades** (checked by hand against the logged entry data):

| Rule | DIS | AAPL | XLF |
|---|---|---|---|
| \|delta\| 0.35–0.60 | pass (0.49) | **fail (0.265)** | pass (0.47) |
| IV rank / proxy ≤ 70% | likely **fail** (IV/RV 2.16) [uncertain: proxy not recomputed] | likely pass (IV < RV) | likely pass |
| No earnings in window | **fail** | pass | pass |
| Expiry ≥ 2× hold | **fail** (9 DTE, 7-day hold) | pass | pass |

The rules would have blocked $370 of the $430 swing loss, but this was fitted in hindsight: the rules were written in the 11/19 post-mortem after looking at these same trades. That is not an out-of-sample test.

## Proposed rule
None. The existing filters already target the theta and IV-crush damage. No rule here addresses direction risk (XLF, and AAPL's direction half), and three trades are too few to design one. Suggested follow-up for desk-md, not a screener change: re-run `research/loss_attribution.py` at 20 closed desk trades and check whether direction becomes the main loss once theta is filtered.

## Caveats
- n = 4. Anecdotal.
- The model is Black-Scholes with flat IV, so it cannot separate an earnings event premium from ordinary theta. For DIS, read theta and vega together.
- The DIS and XLF exit asks and the NOW entry bid are assumed (sensitivity shown above). Exit quote times are taken from the journal and close timestamps, to the minute. Dividends are ignored. All three underlyings were within days of each other and none had an ex-dividend date in the window [uncertain].
- The open-trade split is a snapshot (11/19 14:48 ET) and will change.

## Files
- Code: `/Users/henrybehrens/options-paper-trader/research/loss_attribution.py` (run with `python3 research/loss_attribution.py`; it imports `bs_price`, `implied_vol` and `bs_delta` from screener.py)
- Inputs (quotes with their sources): `/Users/henrybehrens/options-paper-trader/research/data/attribution_inputs.csv`
- Output: `/Users/henrybehrens/options-paper-trader/research/data/attribution_results.csv`
- Sources: trades.csv, daytrades.csv, marks.csv, journal/2026-11-11, -17, -18 and -19.md, data/cache/candidates-2026-11-11.csv
