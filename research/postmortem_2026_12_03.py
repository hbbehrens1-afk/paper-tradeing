"""Phase 1 forensic post-mortem (2026-12-03): every closed trade, entry -> exit.

Same method as research/loss_attribution.py (2026-11-20), extended to all 20 closed trades.
Per contract, in dollars:
  cost      = -(entry_ask - entry_mid) - (exit_mid - exit_bid)       spread paid both ways
  theta     = BS(S0,T1,s0) - BS(S0,T0,s0)
  direction = BS(S1,T1,s0) - BS(S0,T1,s0)                           underlying move (delta+gamma)
  vega      = BS(S1,T1,s1) - BS(S1,T1,s0)                           IV change
s0/s1 are solved from the entry/exit mids. A missing exit ask is set to the entry's absolute
spread (flagged). Commissions are NOT in the log; shown separately at an assumed $0.65/contract/side.
T = calendar time to 16:00 ET on expiry, r = 4% (screener.py), no dividends.
Rerun: python3 research/postmortem_2026_12_03.py
"""
import os, sys, math
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from screener import bs_price, implied_vol, bs_delta  # noqa: E402

inp = pd.read_csv(os.path.join(HERE, "data", "postmortem_inputs_2026-12-03.csv"))
YEAR = 365.0 * 24 * 3600
COMM = 0.65 * 2  # $ per round trip, 1 contract [assumption, not logged]
T = lambda now, exp: max((pd.Timestamp(exp + " 16:00") - pd.Timestamp(now)).total_seconds() / YEAR, 1e-6)

rows = []
for _, r in inp.iterrows():
    assumed = pd.isna(r.exit_ask)
    ea = r.exit_bid + (r.entry_ask - r.entry_bid) if assumed else r.exit_ask
    m0, m1 = (r.entry_bid + r.entry_ask) / 2, (r.exit_bid + ea) / 2
    T0, T1 = T(r.entry_time_et, r.expiry), T(r.exit_time_et, r.expiry)
    K, k = r.strike, r.kind
    s0, s1 = implied_vol(m0, r.S0, K, T0, k), implied_vol(m1, r.S1, K, T1, k)
    V = lambda S, t, s: bs_price(S, K, t, s, k)
    theta = V(r.S0, T1, s0) - V(r.S0, T0, s0)
    dirn = V(r.S1, T1, s0) - V(r.S0, T1, s0)
    vega = V(r.S1, T1, s1) - V(r.S1, T1, s0)
    cost = -(r.entry_ask - m0) - (m1 - r.exit_bid)
    total = (r.exit_bid - r.entry_ask) * 100
    parts = {"direction": dirn * 100, "theta": theta * 100, "vega": vega * 100, "spread": cost * 100}
    resid = total - sum(parts.values())
    right_dir = (r.S1 > r.S0) == (k == "call")
    # primary driver of a loss: the most negative component, with labels from the memo
    if total < 0:
        worst = min(parts, key=parts.get)
        driver = {"direction": "wrong direction", "theta": "right direction, not enough move (theta)" if right_dir else "theta",
                  "vega": "IV crush", "spread": "costs (spread)"}[worst]
        if r.earnings_in_hold.startswith("yes"):
            driver += "; held through earnings"
    else:
        driver = ""
    rows.append(dict(trade_id=r.trade_id, book=r.book, contract=f"{r.ticker} {K:g}{k[0].upper()} {r.expiry[5:]}",
        open=r.entry_time_et, close=r.exit_time_et, dte0=round(T0 * 365, 1), days_held=round((T0 - T1) * 365, 2),
        premium=round(r.entry_ask * 100, 2), exit_bid=r.exit_bid, pnl=round(total, 2), pnl_pct=round(100 * total / (r.entry_ask * 100), 1),
        iv0=round(s0, 3), iv1=round(s1, 3), iv_logged=r.iv_logged, delta0=round(bs_delta(r.S0, K, T0, s0, k), 3),
        S0=r.S0, S1=r.S1, move_pct=round(100 * (r.S1 / r.S0 - 1), 2), right_direction=right_dir,
        earnings_in_hold=r.earnings_in_hold, exit_reason=r.exit_reason,
        direction=round(parts["direction"], 2), theta=round(parts["theta"], 2), vega=round(parts["vega"], 2),
        spread=round(parts["spread"], 2), residual=round(resid, 2), commission_est=-COMM,
        exit_ask_assumed=assumed, driver=driver))

out = pd.DataFrame(rows)
out.to_csv(os.path.join(HERE, "data", "postmortem_results_2026-12-03.csv"), index=False)
pd.set_option("display.width", 300); pd.set_option("display.max_columns", 40); pd.set_option("display.max_colwidth", 60)
print(out[["trade_id", "contract", "dte0", "days_held", "premium", "pnl", "pnl_pct", "iv0", "iv1", "delta0", "move_pct",
           "direction", "theta", "vega", "spread", "residual", "driver"]].to_string(index=False))
comp = ["direction", "theta", "vega", "spread", "residual", "pnl"]
print("\nBY BOOK\n", out.groupby("book")[comp].sum().round(2))
print("ALL", out[comp].sum().round(2).to_dict(), "commissions est", round(-COMM * len(out), 2))
L = out[out.pnl < 0]
print("\nLOSSES BY DRIVER ($ lost)\n", L.groupby("driver").pnl.agg(["count", "sum"]).sort_values("sum"))
print("\nLOSS COMPONENTS (losers only)", L[comp].sum().round(2).to_dict())
W = out[out.pnl > 0]
print("WIN COMPONENTS (winners only)", W[comp].sum().round(2).to_dict())
print("\nright-direction rate:", out.right_direction.mean().round(2), "| by book", out.groupby("book").right_direction.mean().round(2).to_dict())
print("IV logged vs re-solved max diff:", (out.iv_logged - out.iv0).abs().max().round(3))
