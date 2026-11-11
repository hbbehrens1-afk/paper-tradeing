#!/usr/bin/env python3
"""Options screener for the paper-trading project (see CLAUDE.md).

Usage:  python3 screener.py [TICKER ...]   (no tickers -> default universe)

Pulls option chains from yfinance, applies the hard-rule filters, computes
Black-Scholes delta and est_prob_profit, and writes the survivors to
data/cache/candidates-YYYY-MM-DD.csv. It never logs trades: picks are chosen
by judgment and written to trades.csv separately.

IV is solved from each contract's bid/ask mid (Black-Scholes, r=4%), not
taken from yfinance, whose IV field is often wrong for ITM contracts.
est_prob_profit: P(underlying beyond breakeven at the planned exit), lognormal
with the option's IV:  d = [ln(S/BE) - 0.5*sig^2*T] / (sig*sqrt(T)),
calls N(d), puts N(-d). The default planned exit is DTE-1 days (UPDATE closes
anything at <=1 DTE), and breakeven is the at-expiry breakeven strike +/- ask.
"""
import os
import sys
import warnings
from datetime import date, datetime

warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
import yfinance as yf
from scipy.optimize import brentq
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "cache")

DEFAULT_UNIVERSE = [
    "SPY", "QQQ", "IWM", "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL",
    "TSLA", "AMD", "JPM", "XLE", "XLF", "AVGO", "NFLX", "BAC", "XOM",
    "COST", "DIA",
]

# Hard rules (CLAUDE.md). Do not change without Henry's approval.
MAX_COST_USD = 350.0
MIN_DTE, MAX_DTE = 1, 42
MIN_OI = 500
MIN_VOLUME = 100
MAX_SPREAD_PCT = 0.10
HIGH_RISK_DTE = 3

RISK_FREE = 0.04  # approximate annual risk-free rate for delta only


def bs_delta(S, K, T, sigma, kind):
    if T <= 0 or sigma <= 0:
        return np.nan
    d1 = (np.log(S / K) + (RISK_FREE + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))
    return norm.cdf(d1) if kind == "call" else norm.cdf(d1) - 1.0


def bs_price(S, K, T, sigma, kind):
    d1 = (np.log(S / K) + (RISK_FREE + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))
    d2 = d1 - sigma * np.sqrt(T)
    if kind == "call":
        return S * norm.cdf(d1) - K * np.exp(-RISK_FREE * T) * norm.cdf(d2)
    return K * np.exp(-RISK_FREE * T) * norm.cdf(-d2) - S * norm.cdf(-d1)


def implied_vol(price, S, K, T, kind):
    """IV solved from the contract's own mid price. NaN if no solution
    (e.g. mid below intrinsic), so the contract is dropped, never guessed."""
    try:
        f = lambda v: bs_price(S, K, T, v, kind) - price
        if f(0.01) > 0 or f(5.0) < 0:
            return np.nan
        return brentq(f, 0.01, 5.0, xtol=1e-6)
    except Exception:
        return np.nan


def prob_beyond_breakeven(S, BE, T, sigma, kind):
    if T <= 0 or sigma <= 0 or BE <= 0:
        return np.nan
    d = (np.log(S / BE) - 0.5 * sigma ** 2 * T) / (sigma * np.sqrt(T))
    return norm.cdf(d) if kind == "call" else norm.cdf(-d)


def cached_chain(tk, ticker, expiry, today):
    """Fetch one expiry's chain once per day; reuse the cached copy after that."""
    path = os.path.join(CACHE, "chain-%s-%s-%s.csv" % (ticker, expiry, today))
    if os.path.exists(path):
        return pd.read_csv(path)
    oc = tk.option_chain(expiry)
    calls = oc.calls.assign(type="call")
    puts = oc.puts.assign(type="put")
    df = pd.concat([calls, puts], ignore_index=True)
    df.to_csv(path, index=False)
    return df


def underlying_info(tk):
    hist = tk.history(period="3mo", auto_adjust=False)
    if hist.empty:
        return None, None, None
    closes = hist["Close"].dropna()
    spot = float(closes.iloc[-1])
    rets = np.log(closes / closes.shift(1)).dropna()
    rv20 = float(rets.tail(20).std() * np.sqrt(252)) if len(rets) >= 20 else np.nan
    return spot, rv20, closes.index[-1]


def screen_ticker(ticker, today):
    tk = yf.Ticker(ticker)
    spot, rv20, last_bar = underlying_info(tk)
    if spot is None:
        print("  %s: no price data, skipped" % ticker, file=sys.stderr)
        return []
    rows = []
    for expiry in tk.options:
        dte = (datetime.strptime(expiry, "%Y-%m-%d").date() - today).days
        if dte < MIN_DTE or dte > MAX_DTE:
            continue
        try:
            chain = cached_chain(tk, ticker, expiry, today.isoformat())
        except Exception as e:  # network / parse errors: skip, never guess
            print("  %s %s: chain fetch failed (%s)" % (ticker, expiry, e), file=sys.stderr)
            continue
        for _, o in chain.iterrows():
            bid, ask = o.get("bid"), o.get("ask")
            oi, vol, iv = o.get("openInterest"), o.get("volume"), o.get("impliedVolatility")
            if any(pd.isna(x) for x in (bid, ask, oi, vol, iv)):
                continue
            if bid <= 0 or ask <= 0 or ask < bid:
                continue
            cost = ask * 100
            mid = (bid + ask) / 2
            spread_pct = (ask - bid) / mid
            if cost > MAX_COST_USD or oi < MIN_OI or vol < MIN_VOLUME or spread_pct > MAX_SPREAD_PCT:
                continue
            kind = o["type"]
            K = float(o["strike"])
            yf_iv = iv
            # yfinance IV is unreliable (esp. ITM); solve our own from mid.
            iv = implied_vol(mid, spot, K, max(dte, 0.5) / 365.0, kind)
            if pd.isna(iv) or not (0.03 <= iv <= 3.0):
                continue
            be = K + ask if kind == "call" else K - ask
            horizon = max(1, dte - 1)
            rows.append({
                "ticker": ticker,
                "type": kind,
                "contract": o.get("contractSymbol"),
                "strike": K,
                "expiry": expiry,
                "dte": dte,
                "high_risk": dte <= HIGH_RISK_DTE,
                "underlying": round(spot, 2),
                "bid": bid,
                "ask": ask,
                "cost_usd": round(cost, 2),
                "spread_pct": round(spread_pct * 100, 2),
                "open_interest": int(oi),
                "volume": int(vol),
                "iv": round(iv, 4),
                "yf_iv": round(yf_iv, 4),
                "rv20": round(rv20, 4) if not pd.isna(rv20) else np.nan,
                "iv_rv_ratio": round(iv / rv20, 2) if rv20 and not pd.isna(rv20) else np.nan,
                "delta": round(bs_delta(spot, K, dte / 365.0, iv, kind), 3),
                "breakeven": round(be, 2),
                "required_move_pct": round((be / spot - 1) * 100, 2),
                "horizon_days": horizon,
                "est_prob_profit": round(prob_beyond_breakeven(spot, be, horizon / 365.0, iv, kind), 4),
                "last_trade": o.get("lastTradeDate"),
                "underlying_bar": str(last_bar.date()),
                "data_source": "yfinance",
            })
    return rows


def main():
    tickers = [t.upper() for t in sys.argv[1:]] or DEFAULT_UNIVERSE
    today = date.today()
    os.makedirs(CACHE, exist_ok=True)
    all_rows = []
    for t in tickers:
        print("screening %s ..." % t, file=sys.stderr)
        try:
            all_rows.extend(screen_ticker(t, today))
        except Exception as e:
            print("  %s failed: %s" % (t, e), file=sys.stderr)
    out = os.path.join(CACHE, "candidates-%s.csv" % today.isoformat())
    df = pd.DataFrame(all_rows)
    if df.empty:
        df.to_csv(out, index=False)
        print("No contracts passed the hard-rule filters. Wrote empty %s" % out)
        return
    df = df.sort_values(["est_prob_profit"], ascending=False)
    df.to_csv(out, index=False)
    print("%d candidates passed filters -> %s" % (len(df), out))
    cols = ["ticker", "type", "strike", "expiry", "dte", "ask", "cost_usd", "spread_pct",
            "open_interest", "volume", "iv", "iv_rv_ratio", "delta", "breakeven",
            "required_move_pct", "est_prob_profit"]
    with pd.option_context("display.width", 200, "display.max_columns", 30):
        print(df[cols].head(25).to_string(index=False))


if __name__ == "__main__":
    main()
