#!/usr/bin/env python3
"""Same-day (day trade) options screener for the paper-trading project.

Usage: python3 daytrade_screener.py [TICKER ...] [--force]
  (no tickers -> screener.py's default universe)

Outside regular US hours (Mon-Fri 09:30-16:00 New York) it exits without
scanning, because option quotes then are not tradable; --force scans anyway
(for testing only, never for picks). It never logs trades.

Applies CLAUDE.md's <day trading rules> filters: long calls/puts, 0-14 DTE,
ask*100 <= $350, OI >= 1000, today's volume >= 500, spread <= 5% of mid.

Time is measured in trading time: one trading day = 6.5 hours = 1/252 year.
IV is solved from each contract's mid with T = trading time left to expiry.
breakeven_1545 is the underlying price at 15:45 NY at which the option's
model bid (Black-Scholes value at the same IV, minus half today's spread)
equals the entry ask. est_prob_profit = P(underlying beyond breakeven_1545 at
15:45), the CLAUDE.md lognormal formula with T = hours left to 15:45 / 6.5 / 252.

Intraday context from yfinance 5-minute bars, per ticker: change vs prior
close, price vs today's VWAP, the 09:30-10:00 opening range and whether price
is above/below it, and relative volume so far (today's cumulative volume vs
the average of the previous days at the same time of day).

Output: data/cache/daytrade-candidates-YYYY-MM-DD.csv
"""
import os
import sys
import warnings
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd
import yfinance as yf
from scipy.optimize import brentq

from screener import (DEFAULT_UNIVERSE, bs_delta, bs_price, implied_vol,
                      prob_beyond_breakeven)

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "cache")
NY = ZoneInfo("America/New_York")

# Day trading rules (CLAUDE.md). Do not change without Henry's approval.
MAX_COST_USD = 350.0
MIN_DTE, MAX_DTE = 0, 14
MIN_OI = 1000
MIN_VOLUME = 500
MAX_SPREAD_PCT = 0.05
DAY_HOURS = 6.5
EXIT_HM = (15, 45)


def market_open(now):
    mins = now.hour * 60 + now.minute
    return now.weekday() < 5 and 9 * 60 + 30 <= mins <= 16 * 60


def hours_left(now, hm):
    """Trading hours from now (or from 09:30 if earlier) until hh:mm NY today."""
    start = max(now, now.replace(hour=9, minute=30, second=0, microsecond=0))
    end = now.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
    return max((end - start).total_seconds() / 3600.0, 0.05)


def intraday(tk, today):
    """Today's 5-minute picture. Empty dict if there are no bars for today."""
    bars = tk.history(period="5d", interval="5m", prepost=False)
    if bars.empty:
        return {}
    bars.index = bars.index.tz_convert(NY)
    days = sorted(set(bars.index.date))
    if days[-1] != today:
        return {}
    cur = bars[bars.index.date == today]
    daily = tk.history(period="10d", interval="1d")
    daily = daily[daily.index.tz_convert(NY).date < today] if not daily.empty else daily
    prev_close = float(daily["Close"].iloc[-1]) if not daily.empty else np.nan
    px = float(cur["Close"].iloc[-1])
    typical = (cur["High"] + cur["Low"] + cur["Close"]) / 3
    vwap = float((typical * cur["Volume"]).sum() / cur["Volume"].sum()) if cur["Volume"].sum() > 0 else np.nan
    orng = cur[cur.index.time < datetime.strptime("10:00", "%H:%M").time()]
    or_hi = float(orng["High"].max()) if not orng.empty else np.nan
    or_lo = float(orng["Low"].min()) if not orng.empty else np.nan
    if np.isnan(or_hi) or len(orng) < 6:
        or_sig = "forming"
    elif px > or_hi:
        or_sig = "above_OR"
    elif px < or_lo:
        or_sig = "below_OR"
    else:
        or_sig = "inside_OR"
    last_t = cur.index[-1].time()
    prior = []
    for d in days[:-1]:
        b = bars[(bars.index.date == d)]
        b = b[b.index.time <= last_t]
        if not b.empty:
            prior.append(b["Volume"].sum())
    relvol = float(cur["Volume"].sum() / np.mean(prior)) if prior and np.mean(prior) > 0 else np.nan
    return {
        "chg_pct": round((px / prev_close - 1) * 100, 2) if prev_close == prev_close else np.nan,
        "vs_vwap_pct": round((px / vwap - 1) * 100, 2) if vwap == vwap else np.nan,
        "or_high": round(or_hi, 2), "or_low": round(or_lo, 2), "or_signal": or_sig,
        "relvol_sofar": round(relvol, 2) if relvol == relvol else np.nan,
        "last_bar_et": cur.index[-1].strftime("%H:%M"),
        "spot_5m": px,
    }


def breakeven_at_exit(ask, half_spread, K, T_rem, iv, kind, spot):
    """Underlying price at 15:45 where model bid == entry ask. NaN if none."""
    f = lambda S: bs_price(S, K, T_rem, iv, kind) - half_spread - ask
    lo, hi = spot * 0.5, spot * 1.5
    try:
        if f(lo) * f(hi) > 0:
            return np.nan
        return brentq(f, lo, hi, xtol=1e-4)
    except Exception:
        return np.nan


def screen_ticker(ticker, now, today):
    tk = yf.Ticker(ticker)
    ctx = intraday(tk, today)
    if not ctx:
        print("  %s: no 5-minute bars for today, skipped" % ticker, file=sys.stderr)
        return [], None
    spot = ctx["spot_5m"]
    h_exit = hours_left(now, EXIT_HM)
    h_close = hours_left(now, (16, 0))
    T_hor = h_exit / DAY_HOURS / 252.0
    rows = []
    for expiry in tk.options:
        exp = datetime.strptime(expiry, "%Y-%m-%d").date()
        dte = (exp - today).days
        if dte < MIN_DTE or dte > MAX_DTE:
            continue
        # trading days strictly after today up to and including expiry
        later_days = int(np.busday_count(today + timedelta(days=1), exp + timedelta(days=1)))
        T_exp = (h_close / DAY_HOURS + later_days) / 252.0
        T_rem = T_exp - T_hor  # time value left at 15:45
        try:
            oc = tk.option_chain(expiry)
        except Exception as e:
            print("  %s %s: chain fetch failed (%s)" % (ticker, expiry, e), file=sys.stderr)
            continue
        for kind, df in (("call", oc.calls), ("put", oc.puts)):
            for _, o in df.iterrows():
                bid, ask, oi, vol = o.get("bid"), o.get("ask"), o.get("openInterest"), o.get("volume")
                if any(pd.isna(x) for x in (bid, ask, oi, vol)):
                    continue
                if bid <= 0 or ask < bid:
                    continue
                mid = (bid + ask) / 2
                spread = (ask - bid) / mid
                if ask * 100 > MAX_COST_USD or oi < MIN_OI or vol < MIN_VOLUME or spread > MAX_SPREAD_PCT:
                    continue
                K = float(o["strike"])
                iv = implied_vol(mid, spot, K, T_exp, kind)
                if pd.isna(iv) or not (0.03 <= iv <= 3.0):
                    continue
                be = breakeven_at_exit(ask, (ask - bid) / 2, K, T_rem, iv, kind, spot)
                if pd.isna(be):
                    continue
                be_exp = K + ask if kind == "call" else K - ask
                rows.append({
                    "ticker": ticker, "type": kind, "contract": o.get("contractSymbol"),
                    "strike": K, "expiry": expiry, "dte": dte, "high_risk": dte == 0,
                    "underlying": round(spot, 2), "bid": bid, "ask": ask,
                    "cost_usd": round(ask * 100, 2), "spread_pct": round(spread * 100, 2),
                    "open_interest": int(oi), "volume": int(vol), "iv": round(iv, 4),
                    "delta": round(bs_delta(spot, K, T_exp, iv, kind), 3),
                    "breakeven_1545": round(be, 2),
                    "required_move_pct": round((be / spot - 1) * 100, 2),
                    "breakeven_expiry": round(be_exp, 2),
                    "hours_to_1545": round(h_exit, 2),
                    "est_prob_profit": round(prob_beyond_breakeven(spot, be, T_hor, iv, kind), 4),
                    "target_1_40x": round(ask * 1.40, 2), "stop_0_75x": round(ask * 0.75, 2),
                    **{k: v for k, v in ctx.items() if k != "spot_5m"},
                    "as_of_et": now.strftime("%Y-%m-%d %H:%M"), "data_source": "yfinance",
                })
    summary = {"ticker": ticker, "price": round(spot, 2),
               **{k: v for k, v in ctx.items() if k != "spot_5m"}, "candidates": len(rows)}
    return rows, summary


def main():
    force = "--force" in sys.argv
    tickers = [t.upper() for t in sys.argv[1:] if not t.startswith("--")] or DEFAULT_UNIVERSE
    now = datetime.now(NY)
    if not market_open(now) and not force:
        print("US market is closed (%s ET): no day-trade scan." % now.strftime("%a %H:%M"))
        return 0
    if now.hour * 60 + now.minute > 13 * 60:
        print("Note: after 13:00 ET. CLAUDE.md allows no new day trades now; scanning for information only.")
    if force and not market_open(now):
        print("FORCED scan outside market hours: quotes are not tradable. Testing only, never for picks.")
    today = now.date()
    os.makedirs(CACHE, exist_ok=True)
    all_rows, sums = [], []
    for t in tickers:
        print("day-screening %s ..." % t, file=sys.stderr)
        try:
            rows, s = screen_ticker(t, now, today)
        except Exception as e:
            print("  %s failed: %s" % (t, str(e)[:120]), file=sys.stderr)
            continue
        all_rows.extend(rows)
        if s:
            sums.append(s)
    if sums:
        with pd.option_context("display.width", 200, "display.max_columns", 20):
            print(pd.DataFrame(sums).to_string(index=False))
    out = os.path.join(CACHE, "daytrade-candidates-%s.csv" % today.isoformat())
    df = pd.DataFrame(all_rows)
    if df.empty:
        df.to_csv(out, index=False)
        print("No contracts passed the day-trade filters. Wrote empty %s" % out)
        return 0
    df = df.sort_values("est_prob_profit", ascending=False)
    df.to_csv(out, index=False)
    print("%d day-trade candidates -> %s" % (len(df), out))
    cols = ["ticker", "type", "strike", "expiry", "dte", "ask", "spread_pct", "open_interest",
            "volume", "iv", "delta", "breakeven_1545", "required_move_pct", "est_prob_profit",
            "vs_vwap_pct", "or_signal", "relvol_sofar"]
    with pd.option_context("display.width", 220, "display.max_columns", 30):
        print(df[cols].head(25).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
