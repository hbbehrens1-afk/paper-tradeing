#!/usr/bin/env python3
"""Running scorecard, book limits and kill switch (CLAUDE.md <desk rules>).

Usage: python3 scorecard.py
Reads trades.csv, daytrades.csv, marks.csv, pnl_history.csv and
trade_plans.csv; never writes any of them. Writes reports/scorecard.md and
prints it.

- Scorecard (closed trades, swing and day books separately and together):
  count, win rate, average win/loss, win/loss ratio, expectancy, total P&L,
  max drawdown, and the same dollars held in SPY over each trade's dates.
- Book: paper book size $10,000 (no balance was defined before 2026-11-19),
  open swing positions vs the max of 5, open positions per sector vs the max
  of 2, premium at risk vs the $2,000 cap.
- Kill switch: equity = $10,000 + total P&L (pnl_history.csv, rows where every
  open trade was priced) + realized day-trade P&L closed by then. If equity is
  15% or more below its peak, it prints KILL SWITCH: no new trades.
"""
import csv
import os
import sys
import warnings
from datetime import datetime, timezone

warnings.filterwarnings("ignore")
import pandas as pd
import yfinance as yf

from screener import ETF_SECTOR

HERE = os.path.dirname(os.path.abspath(__file__))
BOOK = 10_000.0
MAX_OPEN, MAX_PER_SECTOR, MAX_AT_RISK, KILL_DD = 5, 2, 2000.0, 0.15
MIN_TRADES_TO_JUDGE = 20


def load(name):
    p = os.path.join(HERE, name)
    if not os.path.exists(p):
        return []
    with open(p) as f:
        return list(csv.DictReader(f))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def stats(rows):
    pnl = [num(r["pnl_usd"]) for r in rows if num(r["pnl_usd"]) is not None]
    wins = [p for p in pnl if p > 0]
    losses = [p for p in pnl if p <= 0]
    n = len(pnl)
    aw = sum(wins) / len(wins) if wins else None
    al = sum(losses) / len(losses) if losses else None
    return {
        "n": n, "win_rate": len(wins) / n if n else None, "avg_win": aw, "avg_loss": al,
        "ratio": (aw / abs(al)) if wins and losses and al else None,
        "expectancy": sum(pnl) / n if n else None, "total": sum(pnl),
        "best": max(pnl) if pnl else None, "worst": min(pnl) if pnl else None,
    }


def spy_same_dollars(rows, spy):
    out = 0.0
    for r in rows:
        o = pd.Timestamp(r["open_date"][:10])
        c = pd.Timestamp(r["close_date"][:10]) if r.get("close_date") else spy.index[-1]
        a, b = spy[spy.index <= o], spy[spy.index <= c]
        if a.empty or b.empty:
            continue
        out += float(r["cost_usd"]) * (float(b.iloc[-1]) / float(a.iloc[-1]) - 1)
    return out


def to_utc(v):
    """Timestamp in UTC; a time without an offset is taken as New York time."""
    t = pd.Timestamp(v)
    return t.tz_convert("UTC") if t.tzinfo else t.tz_localize("America/New_York").tz_convert("UTC")


def equity_curve(history, day_closed):
    pts = []
    for h in history:
        if h["open_count"] and h["priced_open"] and int(h["priced_open"]) < int(h["open_count"]):
            continue  # a row with unpriced trades is not a real mark
        t = to_utc(h["as_of"])
        day = sum(num(d["pnl_usd"]) or 0 for d in day_closed if to_utc(d["close_date"]) <= t)
        pts.append((t, BOOK + float(h["total_pnl"]) + day))
    pts.sort()
    peak, mdd, cur_dd = BOOK, 0.0, 0.0
    for _, eq in pts:
        peak = max(peak, eq)
        dd = (peak - eq) / peak
        mdd = max(mdd, dd)
        cur_dd = dd
    return pts, peak, mdd, cur_dd


def sector_of(ticker, plans):
    for p in plans:
        if p.get("ticker") == ticker and p.get("sector"):
            return p["sector"]
    if ticker in ETF_SECTOR:
        return ETF_SECTOR[ticker]
    try:
        return yf.Ticker(ticker).info.get("sector") or "unknown"
    except Exception:
        return "unknown"


def money(v):
    return "—" if v is None else ("−$%.2f" % abs(v) if v < 0 else "+$%.2f" % v)


def pct(v):
    return "—" if v is None else "%.0f%%" % (v * 100)


def hedge_structures(legs):
    """Group hedges.csv legs by hedge_id: net debit (a credit counts as zero),
    P&L, status (CLOSED only when every leg is closed) and dates."""
    out = {}
    for h in legs:
        g = out.setdefault(h["hedge_id"], {"hedge_id": h["hedge_id"], "legs": 0, "open": 0, "net": 0.0, "pnl_usd": 0.0,
                                           "open_date": h["open_date"], "close_date": ""})
        q = int(h["qty"] or 1)
        g["legs"] += 1
        g["net"] += (-1 if h["side"] == "short" else 1) * float(h["entry_price"]) * 100 * q
        if h["status"] == "OPEN":
            g["open"] += 1
        else:
            g["pnl_usd"] += num(h["pnl_usd"]) or 0.0
            g["close_date"] = max(g["close_date"], h["close_date"] or "")
    for g in out.values():
        g["status"] = "OPEN" if g["open"] else "CLOSED"
        g["cost_usd"] = max(g["net"], 0.0)
    return list(out.values())


def main():
    swing, day = load("trades.csv"), load("daytrades.csv")
    hedges = hedge_structures(load("hedges.csv"))
    h_closed = [g for g in hedges if g["status"] == "CLOSED"]
    h_open = [g for g in hedges if g["status"] == "OPEN"]
    marks, history, plans = load("marks.csv"), load("pnl_history.csv"), load("trade_plans.csv")
    s_closed = [r for r in swing if r["status"] == "CLOSED"]
    d_closed = [r for r in day if r["status"] == "CLOSED"]
    open_s = [r for r in swing if r["status"] == "OPEN"]
    open_d = [r for r in day if r["status"] == "OPEN"]
    spy = yf.Ticker("SPY").history(period="1y")["Close"]
    spy.index = spy.index.tz_localize(None).normalize()

    lines = ["# Scorecard", "",
             "Updated %s by scorecard.py. Paper trading only." % datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), ""]
    lines += ["| Book | Closed | Win rate | Avg win | Avg loss | Win/loss | Expectancy | Total P&L | Same $ in SPY |",
              "|---|---|---|---|---|---|---|---|---|"]
    for name, rows in (("Swing", s_closed), ("Day", d_closed), ("Hedges", h_closed), ("All", s_closed + d_closed + h_closed)):
        st = stats(rows)
        ratio = "—" if st["ratio"] is None else "%.2f" % st["ratio"]
        lines.append("| %s | %d | %s | %s | %s | %s | %s | %s | %s |" % (
            name, st["n"], pct(st["win_rate"]), money(st["avg_win"]), money(st["avg_loss"]), ratio, money(st["expectancy"]),
            money(st["total"]), money(spy_same_dollars(rows, spy))))
    n_all = len(s_closed) + len(d_closed)  # hedges are insurance, not strategy trades: not counted toward the 20
    unreal = sum(num(m["unrealized_pnl_usd"]) or 0 for m in marks
                 if any(m["trade_id"] == r["trade_id"] for r in open_s))
    pts, peak, mdd, cur_dd = equity_curve(history, d_closed)
    equity = pts[-1][1] if pts else BOOK
    lines += ["", "- Open swing P&L at the last mark: %s (marks.csv)" % money(unreal),
              "- Book equity: $%.2f on a $%.0f paper book; peak $%.2f" % (equity, BOOK, peak),
              "- Max drawdown: %.1f%%; current drawdown: %.1f%%" % (mdd * 100, cur_dd * 100)]
    kill = cur_dd >= KILL_DD
    lines.append("- **KILL SWITCH: drawdown %.1f%% ≥ 15%%. Open no new trades and report to Henry.**" % (cur_dd * 100)
                 if kill else "- Kill switch: not triggered (limit 15%)")
    if n_all < MIN_TRADES_TO_JUDGE:
        lines.append("- Sample: %d closed trades. Do not judge the strategy before %d." % (n_all, MIN_TRADES_TO_JUDGE))

    at_risk = sum(float(r["cost_usd"]) for r in open_s + open_d) + sum(g["cost_usd"] for g in h_open)
    sectors = {}
    for r in open_s:
        sectors.setdefault(sector_of(r["ticker"], plans), []).append(r["ticker"])
    lines += ["", "## Book limits", "",
              "- Open swing positions: %d of %d" % (len(open_s), MAX_OPEN),
              "- Open hedge structures: %d (net debit $%.2f, counted in premium at risk)" % (len(h_open), sum(g["cost_usd"] for g in h_open)),
              "- Premium at risk: $%.2f of $%.0f (room $%.2f)" % (at_risk, MAX_AT_RISK, MAX_AT_RISK - at_risk),
              "- Max risk per trade: $%.0f (3.5%% of the book; the $350 cap is the ceiling)" % min(0.035 * BOOK, 350)]
    for sec, tks in sorted(sectors.items()):
        flag = " **FULL**" if len(tks) >= MAX_PER_SECTOR else ""
        lines.append("- Sector %s: %d of %d (%s)%s" % (sec, len(tks), MAX_PER_SECTOR, ", ".join(tks), flag))
    out = "\n".join(lines) + "\n"
    os.makedirs(os.path.join(HERE, "reports"), exist_ok=True)
    with open(os.path.join(HERE, "reports", "scorecard.md"), "w") as f:
        f.write(out)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
