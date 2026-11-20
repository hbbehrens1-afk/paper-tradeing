"""Path-free Black-Scholes P&L attribution of the paper book (entry state -> exit state).

Per contract (x100, 1 contract), all in dollars:
  cost      = -(entry_ask - entry_mid) - (exit_mid - exit_bid)        spread paid both ways
  mid P&L   = exit_mid - entry_mid, split by sequential full revaluation, order
              theta -> direction -> vega:
    theta     = BS(S0, T1, s0) - BS(S0, T0, s0)       time passes, nothing else moves
    direction = BS(S1, T1, s0) - BS(S0, T1, s0)       underlying move (delta + gamma)
    vega      = BS(S1, T1, s1) - BS(S1, T1, s0)       IV change (incl. cross terms)
  residual  = actual P&L - (cost + theta + direction + vega)
s0 is solved from the entry mid, s1 from the exit mid (bid + half the exit spread; the exit
ask is observed for AAPL/NOW/open trades and assumed for DIS/XLF, see inputs file).
Because s0/s1 are solved from the mids, the BS residual is ~0 by construction; the real
uncertainty is ordering, so a reverse-order run (vega -> direction -> theta) is also printed.
r = 4% (screener.py), no dividends. T in calendar time to 16:00 ET on expiry.
Rerun: python3 research/loss_attribution.py
"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from screener import bs_price, implied_vol, bs_delta  # noqa: E402

inp = pd.read_csv(os.path.join(HERE, "data", "attribution_inputs.csv"))
YEAR = 365.0 * 24 * 3600

def T(now, exp):
    t = (pd.Timestamp(exp + " 16:00") - pd.Timestamp(now)).total_seconds() / YEAR
    return max(t, 1e-6)

DIS_ASSUMED_EXIT_SPREAD = 0.20   # = entry abs spread (3.30/3.50)
XLF_ASSUMED_EXIT_SPREAD = 0.04   # = entry abs spread (0.95/0.99)

rows = []
for _, r in inp.iterrows():
    ea = r.exit_ask
    if pd.isna(ea):
        ea = r.exit_bid + (DIS_ASSUMED_EXIT_SPREAD if r.ticker == "DIS" else XLF_ASSUMED_EXIT_SPREAD)
    m0 = (r.entry_bid + r.entry_ask) / 2; m1 = (r.exit_bid + ea) / 2
    T0 = T(r.entry_time_et, r.expiry); T1 = T(r.exit_time_et, r.expiry)
    K, k = r.strike, r.kind
    s0 = implied_vol(m0, r.S0, K, T0, k); s1 = implied_vol(m1, r.S1, K, T1, k)
    V = lambda S, t, s: bs_price(S, K, t, s, k)
    v00 = V(r.S0, T0, s0)
    theta = V(r.S0, T1, s0) - v00
    dirn = V(r.S1, T1, s0) - V(r.S0, T1, s0)
    vega = V(r.S1, T1, s1) - V(r.S1, T1, s0)
    # reverse order: vega -> direction -> theta
    vega_r = V(r.S0, T0, s1) - v00
    dir_r = V(r.S1, T0, s1) - V(r.S0, T0, s1)
    theta_r = V(r.S1, T1, s1) - V(r.S1, T0, s1)
    cost = -(r.entry_ask - m0) - (m1 - r.exit_bid)
    actual = r.exit_bid - r.entry_ask
    x = 100
    rows.append(dict(trade_id=r.trade_id, book=r.book, status=r.realized, contract=f"{r.ticker} {K:g}{k[0].upper()} {r.expiry[5:]}",
        S0=r.S0, S1=r.S1, move_pct=round(100 * (r.S1 / r.S0 - 1), 2), days_held=round((T0 - T1) * 365, 2),
        iv0=round(s0, 4), iv1=round(s1, 4), iv_logged=r.iv_logged, delta0=round(bs_delta(r.S0, K, T0, s0, k), 3),
        direction=round(dirn * x, 2), theta=round(theta * x, 2), vega=round(vega * x, 2), cost=round(cost * x, 2),
        residual=round((actual - cost - theta - dirn - vega) * x, 2), total=round(actual * x, 2),
        dir_rev=round(dir_r * x, 2), theta_rev=round(theta_r * x, 2), vega_rev=round(vega_r * x, 2),
        exit_ask_used=round(ea, 2), exit_ask_source=r.exit_ask_source))

out = pd.DataFrame(rows)
out.to_csv(os.path.join(HERE, "data", "attribution_results.csv"), index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
cols = ["trade_id", "contract", "move_pct", "days_held", "iv0", "iv1", "direction", "theta", "vega", "cost", "residual", "total", "dir_rev", "theta_rev", "vega_rev"]
for st in ["closed", "open"]:
    d = out[out.status == st]
    print(f"\n== {st.upper()} ({'realized' if st=='closed' else 'UNREALIZED, marks.csv 2026-11-19 14:48 ET'}) ==")
    print(d[cols].to_string(index=False))
    print("SUM", d[["direction", "theta", "vega", "cost", "residual", "total", "dir_rev", "theta_rev", "vega_rev"]].sum().round(2).to_dict())
    sw = d[d.book == "swing"]
    if st == "closed":
        print("SWING ONLY", sw[["direction", "theta", "vega", "cost", "residual", "total"]].sum().round(2).to_dict())
# sensitivity: exit spread for DIS/XLF at 2x assumed
print("\nIV logged vs re-solved:", out[["trade_id", "iv_logged", "iv0"]].to_string(index=False))

# Sensitivity: DIS/XLF exit ask unobserved. Re-run those two with the exit spread doubled.
print("\nSensitivity, exit spread x2 for DIS/XLF:")
for tid, sp in [("2026-11-11-01", 0.40), ("2026-11-11-03", 0.08)]:
    r = inp[inp.trade_id == tid].iloc[0]; K, k = r.strike, r.kind
    m0 = (r.entry_bid + r.entry_ask) / 2; m1 = r.exit_bid + sp / 2
    T0 = T(r.entry_time_et, r.expiry); T1 = T(r.exit_time_et, r.expiry)
    s0 = implied_vol(m0, r.S0, K, T0, k); s1 = implied_vol(m1, r.S1, K, T1, k)
    V = lambda S, t, s: bs_price(S, K, t, s, k)
    print(tid, "iv1=%.4f" % s1, "dir=%.2f theta=%.2f vega=%.2f cost=%.2f" % (
        100 * (V(r.S1, T1, s0) - V(r.S0, T1, s0)), 100 * (V(r.S0, T1, s0) - V(r.S0, T0, s0)),
        100 * (V(r.S1, T1, s1) - V(r.S1, T1, s0)), -100 * ((r.entry_ask - m0) + (m1 - r.exit_bid))))
