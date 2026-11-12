#!/usr/bin/env python3
"""Snapshot the current BID of every OPEN trade, for the dashboard.

Usage: python3 mark_open_trades.py
Writes marks.csv: trade_id, as_of, bid, ask, underlying, unrealized_pnl_usd,
unrealized_pnl_pct, status_note. Read-only with respect to trades.csv: it never
edits a logged trade. If a price can't be fetched the row says so; nothing is
guessed.
"""
import csv
import os
import sys
import warnings
from datetime import datetime, timezone

warnings.filterwarnings("ignore")
import yfinance as yf

HERE = os.path.dirname(os.path.abspath(__file__))
TRADES = os.path.join(HERE, "trades.csv")
OUT = os.path.join(HERE, "marks.csv")
COLS = ["trade_id", "as_of", "bid", "ask", "underlying",
        "unrealized_pnl_usd", "unrealized_pnl_pct", "status_note"]


def main():
    with open(TRADES) as f:
        open_trades = [r for r in csv.DictReader(f) if r["status"] == "OPEN"]
    rows, chains = [], {}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for t in open_trades:
        row = {c: "" for c in COLS}
        row.update(trade_id=t["trade_id"], as_of=now)
        try:
            tk = yf.Ticker(t["ticker"])
            key = (t["ticker"], t["expiry"])
            if key not in chains:
                chains[key] = tk.option_chain(t["expiry"])
            side = chains[key].calls if t["type"] == "call" else chains[key].puts
            hit = side[abs(side["strike"] - float(t["strike"])) < 1e-6]
            if hit.empty:
                raise ValueError("contract not in chain")
            bid, ask = float(hit.iloc[0]["bid"]), float(hit.iloc[0]["ask"])
            hist = tk.history(period="1d")
            under = float(hist["Close"].iloc[-1]) if not hist.empty else ""
            entry = float(t["entry_price"])
            n = int(t["contracts"] or 1)
            row.update(bid=bid, ask=ask, underlying=round(under, 2) if under != "" else "",
                       unrealized_pnl_usd=round((bid - entry) * 100 * n, 2),
                       unrealized_pnl_pct=round((bid / entry - 1) * 100, 2),
                       status_note="ok")
        except Exception as e:
            row["status_note"] = "price unavailable: %s" % str(e)[:120]
        rows.append(row)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    print("wrote %d marks -> %s" % (len(rows), OUT))
    for r in rows:
        print(r["trade_id"], r["bid"], r["unrealized_pnl_usd"], r["status_note"])


if __name__ == "__main__":
    sys.exit(main())
