#!/usr/bin/env python3
"""Portfolio risk and hedge finder for the open paper trades.

Usage: python3 risk.py

1. Greeks per open trade (Black-Scholes, IV solved from the current mid):
   delta, gamma, vega ($ per 1 vol point), theta ($ per day).
2. Beta of each underlying to SPY (120 trading days of daily log returns) and
   beta-weighted delta: the SPY-equivalent dollars the book is long or short.
3. Stress test: book P&L if SPY moves -3%, -1%, +1%, +3% right now
   (delta-gamma, each underlying moved by beta x SPY move).
4. Concentration: pairs of positions whose underlyings are >0.7 correlated
   (60 days) AND that bet the same way, so they would lose together.
5. Hedge check (rule in CLAUDE.md): if the worst stress loss exceeds
   HEDGE_TRIGGER of the premium at risk, look for ONE long put (book net long)
   or long call (book net short) on SPY, QQQ, IWM or the book's main sector
   ETF that passes every hard rule, costs at most HEDGE_BUDGET of the premium
   at risk, and offsets the most stress loss per dollar.

Writes data/cache/risk-YYYY-MM-DD.json and prints a summary. It never logs a
trade: the DAILY run decides, under the hedge rule, whether to log one.
"""
import csv
import json
import os
import sys
import warnings
from datetime import date, datetime

warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd
import yfinance as yf
from scipy.stats import norm

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from screener import RISK_FREE, implied_vol  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "cache")
TRADES = os.path.join(HERE, "trades.csv")
HEDGES = os.path.join(HERE, "hedges.csv")  # open hedge legs count in the book's Greeks (short legs negative)

SCENARIOS = [-0.03, -0.01, 0.01, 0.03]
HEDGE_TRIGGER = 0.25   # worst stress loss > 25% of premium at risk -> hedge
HEDGE_BUDGET = 0.25    # hedge may cost at most 25% of premium at risk
HEDGE_UNDERLYINGS = ["SPY", "QQQ", "IWM"]
SECTOR_ETF = {"Technology": "XLK", "Financial Services": "XLF", "Energy": "XLE",
              "Communication Services": "XLC", "Consumer Cyclical": "XLY",
              "Consumer Defensive": "XLP", "Healthcare": "XLV", "Industrials": "XLI",
              "Basic Materials": "XLB", "Utilities": "XLU", "Real Estate": "XLRE"}
MIN_OI, MIN_VOL, MAX_SPREAD, MAX_COST = 500, 100, 0.10, 350.0

_hist = {}


def closes(sym, period="1y"):
    if sym not in _hist:
        _hist[sym] = yf.Ticker(sym).history(period=period, auto_adjust=True)["Close"].dropna()
    return _hist[sym]


def greeks(S, K, T, sigma, kind):
    T = max(T, 0.5 / 365)
    d1 = (np.log(S / K) + (RISK_FREE + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))
    d2 = d1 - sigma * np.sqrt(T)
    pdf = norm.pdf(d1)
    delta = norm.cdf(d1) if kind == "call" else norm.cdf(d1) - 1
    gamma = pdf / (S * sigma * np.sqrt(T))
    vega = S * pdf * np.sqrt(T) / 100            # per 1 vol point, per share
    if kind == "call":
        theta = (-S * pdf * sigma / (2 * np.sqrt(T)) - RISK_FREE * K * np.exp(-RISK_FREE * T) * norm.cdf(d2)) / 365
    else:
        theta = (-S * pdf * sigma / (2 * np.sqrt(T)) + RISK_FREE * K * np.exp(-RISK_FREE * T) * norm.cdf(-d2)) / 365
    return delta, gamma, vega, theta


def beta_to_spy(sym, days=120):
    if sym == "SPY":
        return 1.0
    a = np.log(closes(sym)).diff().dropna().tail(days)
    b = np.log(closes("SPY")).diff().dropna().tail(days)
    j = pd.concat([a, b], axis=1, join="inner").dropna()
    if len(j) < 30:
        return np.nan
    return float(np.cov(j.iloc[:, 0], j.iloc[:, 1])[0, 1] / np.var(j.iloc[:, 1], ddof=1))


def position_risk(sym, kind, K, expiry, contracts, today):
    tk = yf.Ticker(sym)
    S = float(closes(sym).iloc[-1])
    oc = tk.option_chain(expiry)
    side = oc.calls if kind == "call" else oc.puts
    hit = side[abs(side["strike"] - K) < 1e-6]
    if hit.empty:
        raise ValueError("contract not in chain")
    bid, ask = float(hit.iloc[0]["bid"]), float(hit.iloc[0]["ask"])
    dte = (datetime.strptime(expiry, "%Y-%m-%d").date() - today).days
    T = max(dte, 0.5) / 365
    iv = implied_vol((bid + ask) / 2, S, K, T, kind)
    if np.isnan(iv):
        raise ValueError("no implied vol from mid")
    d, g, v, th = greeks(S, K, T, iv, kind)
    beta = beta_to_spy(sym)
    m = 100 * contracts
    return {"S": S, "bid": bid, "ask": ask, "iv": iv, "dte": dte, "beta": beta,
            "delta": d, "gamma": g, "delta_usd": d * S * m, "bw_delta_usd": d * S * m * beta,
            "vega_usd": v * m, "theta_usd": th * m,
            "stress": {str(s): (d * S * beta * s + 0.5 * g * (S * beta * s) ** 2) * m for s in SCENARIOS}}


def main():
    today = date.today()
    with open(TRADES) as f:
        open_trades = [r for r in csv.DictReader(f) if r["status"] == "OPEN"]
    legs = []
    if os.path.exists(HEDGES):
        with open(HEDGES) as f:
            legs = [r for r in csv.DictReader(f) if r["status"] == "OPEN"]
    if not open_trades and not legs:
        print("No open trades: nothing to measure or hedge.")
        return
    pos, errors = [], []
    for t in open_trades:
        try:
            r = position_risk(t["ticker"], t["type"], float(t["strike"]), t["expiry"],
                              int(t["contracts"] or 1), today)
            r.update(trade_id=t["trade_id"], ticker=t["ticker"], type=t["type"],
                     catalyst=t["catalyst"], cost=float(t["cost_usd"]))
            pos.append(r)
        except Exception as e:
            errors.append("%s: %s" % (t["trade_id"], str(e)[:100]))
    for h in legs:  # a short leg is a negative quantity
        q = int(h["qty"] or 1) * (-1 if h["side"] == "short" else 1)
        try:
            r = position_risk(h["ticker"], h["type"], float(h["strike"]), h["expiry"], q, today)
            r.update(trade_id=h["leg_id"], ticker=h["ticker"], type=h["type"],
                     catalyst="HEDGE leg (%s) of %s" % (h["side"], h["parent_id"]), cost=0.0)
            pos.append(r)
        except Exception as e:
            errors.append("%s: %s" % (h["leg_id"], str(e)[:100]))
    # premium at risk: open trades plus each hedge structure's net debit (a credit counts as zero)
    net = {}
    for h in legs:
        sgn = -1 if h["side"] == "short" else 1
        net[h["hedge_id"]] = net.get(h["hedge_id"], 0.0) + sgn * float(h["entry_price"]) * 100 * int(h["qty"] or 1)
    premium = sum(float(t["cost_usd"]) for t in open_trades) + sum(max(v, 0.0) for v in net.values())
    book = {
        "premium_at_risk": premium,
        "bw_delta_usd": sum(p["bw_delta_usd"] for p in pos),
        "vega_usd": sum(p["vega_usd"] for p in pos),
        "theta_usd_per_day": sum(p["theta_usd"] for p in pos),
        "stress": {str(s): sum(p["stress"][str(s)] for p in pos) for s in SCENARIOS},
    }
    # concentration: same-direction bets on highly correlated underlyings
    pairs = []
    pos_c = [p for p in pos if not str(p["trade_id"]).startswith("H-")]
    for i in range(len(pos_c)):
        for j in range(i + 1, len(pos_c)):
            a = np.log(closes(pos_c[i]["ticker"])).diff().tail(60)
            b = np.log(closes(pos_c[j]["ticker"])).diff().tail(60)
            c = pd.concat([a, b], axis=1, join="inner").dropna().corr().iloc[0, 1]
            same_way = np.sign(pos_c[i]["delta"]) == np.sign(pos_c[j]["delta"])
            if c > 0.7 and same_way:
                pairs.append({"a": pos_c[i]["trade_id"], "b": pos_c[j]["trade_id"], "corr": round(float(c), 2)})
    worst_key = min(book["stress"], key=lambda k: book["stress"][k])
    worst = book["stress"][worst_key]
    need = worst < -HEDGE_TRIGGER * premium
    hedge = {"triggered": bool(need), "worst_scenario_spy": float(worst_key), "worst_loss_usd": worst,
             "trigger_usd": -HEDGE_TRIGGER * premium, "budget_usd": HEDGE_BUDGET * premium, "candidates": []}
    if need:
        kind = "put" if book["bw_delta_usd"] > 0 else "call"
        unders = list(HEDGE_UNDERLYINGS)
        try:  # main sector of the book, by absolute beta-weighted delta
            top = max(pos, key=lambda p: abs(p["bw_delta_usd"]))
            sec = yf.Ticker(top["ticker"]).info.get("sector")
            if sec in SECTOR_ETF and SECTOR_ETF[sec] not in unders:
                unders.append(SECTOR_ETF[sec])
        except Exception:
            pass
        s = float(worst_key)
        for u in unders:
            try:
                tk = yf.Ticker(u)
                S = float(closes(u).iloc[-1])
                beta = beta_to_spy(u)
                for e in tk.options:
                    dte = (datetime.strptime(e, "%Y-%m-%d").date() - today).days
                    if not (7 <= dte <= 42):
                        continue
                    ch = (tk.option_chain(e).puts if kind == "put" else tk.option_chain(e).calls).fillna(0)
                    for _, o in ch.iterrows():
                        bid, ask = o["bid"], o["ask"]
                        if bid <= 0 or ask < bid or ask * 100 > min(MAX_COST, hedge["budget_usd"]):
                            continue
                        mid = (bid + ask) / 2
                        if o["openInterest"] < MIN_OI or o["volume"] < MIN_VOL or (ask - bid) / mid > MAX_SPREAD:
                            continue
                        T = dte / 365
                        iv = implied_vol(mid, S, o["strike"], T, kind)
                        if np.isnan(iv):
                            continue
                        d, g, _, th = greeks(S, o["strike"], T, iv, kind)
                        dS = S * beta * s
                        payoff = (d * dS + 0.5 * g * dS ** 2) * 100
                        hedge["candidates"].append({
                            "underlying": u, "type": kind, "strike": float(o["strike"]), "expiry": e, "dte": dte,
                            "ask": float(ask), "cost_usd": round(float(ask) * 100, 2), "iv": round(iv, 4),
                            "delta": round(d, 3), "oi": int(o["openInterest"]), "volume": int(o["volume"]),
                            "offset_usd": round(payoff, 2), "offset_per_dollar": round(payoff / (ask * 100), 3),
                            "loss_after_hedge_usd": round(worst + payoff, 2),
                            "theta_usd_per_day": round(th * 100, 2),
                        })
            except Exception as ex:
                errors.append("hedge %s: %s" % (u, str(ex)[:80]))
        hedge["candidates"].sort(key=lambda c: -c["offset_per_dollar"])
        hedge["candidates"] = hedge["candidates"][:5]
    out = {"as_of": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "book": book,
           "positions": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in p.items() if k != "stress"}
                         | {"stress": {k: round(v, 2) for k, v in p["stress"].items()}} for p in pos],
           "concentration": pairs, "hedge": hedge, "errors": errors}
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, "risk-%s.json" % today.isoformat())
    with open(path, "w") as f:
        json.dump(out, f, indent=2, default=float)

    print("RISK %s  (%d open trades, %d open hedge legs, %d priced)" % (out["as_of"], len(open_trades), len(legs), len(pos)))
    print("%-14s %-5s %6s %9s %10s %8s %8s %6s" % ("trade", "tick", "beta", "delta$", "bw-delta$", "vega$", "theta$", "iv"))
    for p in pos:
        print("%-14s %-5s %6.2f %9.0f %10.0f %8.2f %8.2f %6.1f%%" % (
            p["trade_id"], p["ticker"], p["beta"], p["delta_usd"], p["bw_delta_usd"],
            p["vega_usd"], p["theta_usd"], p["iv"] * 100))
    print("BOOK: premium $%.0f | SPY-equivalent delta $%.0f | vega $%.2f/vol pt | theta $%.2f/day" % (
        premium, book["bw_delta_usd"], book["vega_usd"], book["theta_usd_per_day"]))
    print("STRESS (SPY move now): " + "  ".join("%+.0f%%: $%.0f" % (float(k) * 100, v) for k, v in book["stress"].items()))
    for c in pairs:
        print("CONCENTRATION: %s & %s, corr %.2f, same direction" % (c["a"], c["b"], c["corr"]))
    if need:
        print("HEDGE TRIGGERED: worst loss $%.0f at SPY %+.0f%% exceeds $%.0f (%.0f%% of premium). Budget $%.0f." % (
            worst, float(worst_key) * 100, HEDGE_TRIGGER * premium, HEDGE_TRIGGER * 100, hedge["budget_usd"]))
        for c in hedge["candidates"]:
            print("  %s %s%s %s  ask %.2f ($%.0f)  delta %.2f  offsets $%.0f (%.2f per $)  loss after $%.0f" % (
                c["underlying"], c["strike"], "P" if c["type"] == "put" else "C", c["expiry"], c["ask"],
                c["cost_usd"], c["delta"], c["offset_usd"], c["offset_per_dollar"], c["loss_after_hedge_usd"]))
        if not hedge["candidates"]:
            print("  No hedge contract passes the hard rules within budget.")
    else:
        print("No hedge needed: worst stress loss $%.0f is within $%.0f." % (worst, HEDGE_TRIGGER * premium))
    for e in errors:
        print("ERROR " + e)
    print("-> %s" % path)


if __name__ == "__main__":
    main()
