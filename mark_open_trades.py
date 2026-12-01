#!/usr/bin/env python3
"""Snapshot the current BID of every OPEN trade, for the dashboard.

Usage: python3 mark_open_trades.py [--force]
Outside regular US market hours it does nothing (after-hours option quotes are
not tradable) unless --force is given.
Writes marks.csv: trade_id, as_of, bid, ask, underlying, unrealized_pnl_usd,
unrealized_pnl_pct, status_note. Open day trades from daytrades.csv get a row
too (status_note "day trade"), so the board can show them at the bid; they are
left out of pnl_history.csv, which tracks the swing book and hedges (closed day
trades are added on the board and by scorecard.py). Open hedge legs from hedges.csv get a row too,
keyed by leg_id: a long leg is marked at the bid, a short leg at the ask (what
buying it back costs), so its P&L is (entry - ask) x 100 x qty. Read-only with respect to trades.csv: it never
edits a logged trade. Also appends a P&L snapshot to pnl_history.csv
(append-only). If a price can't be fetched the row says so; nothing is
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
DAYTRADES = os.path.join(HERE, "daytrades.csv")
HEDGES = os.path.join(HERE, "hedges.csv")
OUT = os.path.join(HERE, "marks.csv")
HISTORY = os.path.join(HERE, "pnl_history.csv")
HIST_COLS = ["as_of", "realized_pnl", "unrealized_pnl", "total_pnl", "open_count",
             "priced_open", "source"]
COLS = ["trade_id", "as_of", "bid", "ask", "underlying",
        "unrealized_pnl_usd", "unrealized_pnl_pct", "status_note"]


def market_open_now():
    """Regular NYSE hours, Mon-Fri 09:30-16:00 New York (holidays not checked)."""
    from zoneinfo import ZoneInfo
    ny = datetime.now(ZoneInfo("America/New_York"))
    mins = ny.hour * 60 + ny.minute
    return ny.weekday() < 5 and 9 * 60 + 30 <= mins <= 16 * 60


def main():
    if not market_open_now() and "--force" not in sys.argv:
        # Option quotes outside regular hours are wide and not tradable, so
        # they would put prices on the board that nobody could have got.
        print("US market is closed: kept the previous marks.csv and pnl_history.csv unchanged.")
        return 0
    with open(TRADES) as f:
        open_trades = [r for r in csv.DictReader(f) if r["status"] == "OPEN"]
    if os.path.exists(DAYTRADES):
        with open(DAYTRADES) as f:
            open_trades += [dict(r, _day=True) for r in csv.DictReader(f) if r["status"] == "OPEN"]
    legs = []
    if os.path.exists(HEDGES):
        with open(HEDGES) as f:
            legs = [r for r in csv.DictReader(f) if r["status"] == "OPEN"]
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
                       status_note="day trade" if t.get("_day") else "ok")
        except Exception as e:
            row["status_note"] = "%sprice unavailable: %s" % ("day trade " if t.get("_day") else "", str(e)[:110])
        rows.append(row)
    for h in legs:
        row = {c: "" for c in COLS}
        row.update(trade_id=h["leg_id"], as_of=now)
        try:
            tk = yf.Ticker(h["ticker"])
            key = (h["ticker"], h["expiry"])
            if key not in chains:
                chains[key] = tk.option_chain(h["expiry"])
            side = chains[key].calls if h["type"] == "call" else chains[key].puts
            hit = side[abs(side["strike"] - float(h["strike"])) < 1e-6]
            if hit.empty:
                raise ValueError("contract not in chain")
            bid, ask = float(hit.iloc[0]["bid"]), float(hit.iloc[0]["ask"])
            hist = tk.history(period="1d")
            under = float(hist["Close"].iloc[-1]) if not hist.empty else ""
            entry, q = float(h["entry_price"]), int(h["qty"] or 1)
            short = h["side"] == "short"
            pnl = (entry - ask) * 100 * q if short else (bid - entry) * 100 * q
            row.update(bid=bid, ask=ask, underlying=round(under, 2) if under != "" else "",
                       unrealized_pnl_usd=round(pnl, 2),
                       unrealized_pnl_pct=round(pnl / (entry * 100 * q) * 100, 2) if entry else "",
                       status_note="hedge leg (%s)" % h["side"])
        except Exception as e:
            row["status_note"] = "hedge leg price unavailable: %s" % str(e)[:110]
        rows.append(row)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    print("wrote %d marks -> %s" % (len(rows), OUT))
    append_history(now, [r for r in rows if not r["status_note"].startswith("day trade")])
    for r in rows:
        print(r["trade_id"], r["bid"], r["unrealized_pnl_usd"], r["status_note"])


def append_history(now, marks):
    """Append one P&L snapshot to pnl_history.csv. Never rewrites old rows."""
    with open(TRADES) as f:
        trades = list(csv.DictReader(f))
    realized = sum(float(t["pnl_usd"]) for t in trades
                   if t["status"] == "CLOSED" and t["pnl_usd"] not in ("", None))
    if os.path.exists(HEDGES):  # closed hedge legs count as realized P&L too
        with open(HEDGES) as f:
            realized += sum(float(h["pnl_usd"]) for h in csv.DictReader(f)
                            if h["status"] == "CLOSED" and h["pnl_usd"] not in ("", None))
    priced = [m for m in marks if m["unrealized_pnl_usd"] != ""]
    unreal = sum(float(m["unrealized_pnl_usd"]) for m in priced)
    new = not os.path.exists(HISTORY)
    with open(HISTORY, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HIST_COLS)
        if new:
            w.writeheader()
        w.writerow({"as_of": now, "realized_pnl": round(realized, 2),
                    "unrealized_pnl": round(unreal, 2),
                    "total_pnl": round(realized + unreal, 2),
                    "open_count": len(marks), "priced_open": len(priced),
                    "source": "mark_open_trades.py"})
    print("history: total %.2f (%d of %d open trades priced)" % (realized + unreal, len(priced), len(marks)))


if __name__ == "__main__":
    sys.exit(main())
