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
calls N(d), puts N(-d). Breakeven is the at-expiry breakeven strike +/- ask.

Desk rules (CLAUDE.md <desk rules>, Henry 2026-11-19). Every contract that
passes the hard-rule filters is also checked against the desk filters and
scored 0-100; desk_pass is True only if every filter passes and score >= 70.
  - planned hold = floor(DTE / 2) days, so expiry >= 2x the planned hold;
    time stop at ceil(hold / 2) days; est_prob_profit is at the planned hold
  - |delta| 0.35-0.60
  - IV rank <= 70% of its 1-year range. SPY/QQQ/DIA use their CBOE
    volatility index (^VIX/^VXN/^VXD) vs its 1-year range, a real IV rank.
    Other names have no free IV history, so the rank is a PROXY: the expiry's
    ATM IV placed in the 1-year range of 30-day realized volatility. Implied
    usually sits above realized, so the proxy reads high and is strict.
    iv_rank_source says which was used on every row
  - no earnings between today and the planned exit (yfinance calendar, or
    data/cache/av/earnings-calendar.csv from Alpha Vantage if present);
    unknown earnings for a stock fails the filter
  - calls: price > SMA50 and 45 <= RSI14 <= 70; puts: price < SMA50 and
    30 <= RSI14 <= 55
  - score = trend (25) + IV cheapness (25) + liquidity (25) + room to the
    nearest resistance/support vs the required move (25)
Usage: python3 screener.py [TICKER ...] [--all]   (--all also prints the best
rejected contracts with their fail reasons)
"""
import json
import math
import os
import sys
import warnings
from datetime import date, datetime, timedelta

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

# Desk rules (CLAUDE.md <desk rules>). Do not change without Henry's approval.
DELTA_MIN, DELTA_MAX = 0.35, 0.60
IV_RANK_MAX = 0.70
SCORE_MIN = 70
CALL_RSI = (45, 70)
PUT_RSI = (30, 55)
# Real IV rank for index ETFs: their CBOE volatility index's 1-year range.
IV_INDEX = {"SPY": "^VIX", "QQQ": "^VXN", "DIA": "^VXD"}  # ^RVX (IWM) has no Yahoo data
ETF_SECTOR = {
    "SPY": "Broad market", "QQQ": "Broad market", "IWM": "Broad market", "DIA": "Broad market",
    "XLE": "Energy", "XLF": "Financial Services", "XLK": "Technology", "XLV": "Healthcare",
    "XLY": "Consumer Cyclical", "XLP": "Consumer Defensive", "XLI": "Industrials",
    "XLU": "Utilities", "XLB": "Basic Materials", "XLRE": "Real Estate", "XLC": "Communication Services",
    "SMH": "Technology", "KRE": "Financial Services", "XBI": "Healthcare", "GLD": "Commodities",
    "SLV": "Commodities", "USO": "Energy", "TLT": "Bonds",
}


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


def clip01(x):
    return float(min(max(x, 0.0), 1.0))


def next_earnings(tk, ticker, today):
    """(date or None, source). Alpha Vantage cache first, then yfinance."""
    if ticker in ETF_SECTOR:
        return None, "etf"
    av = os.path.join(CACHE, "av", "earnings-calendar.csv")
    if os.path.exists(av):
        try:
            cal = pd.read_csv(av)
            d = pd.to_datetime(cal.loc[cal["symbol"] == ticker, "reportDate"]).dt.date
            d = sorted(x for x in d if x >= today)
            if d:
                return d[0], "alphavantage"
        except Exception:
            pass
    try:
        c = tk.calendar
        ds = c.get("Earnings Date") if isinstance(c, dict) else None
        ds = sorted(ds or [])
        future = [x for x in ds if x >= today]
        if future:
            return future[0], "yfinance"
        if ds and (today - ds[-1]).days <= 75:
            # Yahoo still shows the report that just happened. Quarterly
            # reports come ~91 days apart, so use last + 85 days as the
            # earliest the next one can be (an estimate, flagged as such).
            return ds[-1] + timedelta(days=85), "yfinance estimate (last report %s + 85d)" % ds[-1]
    except Exception:
        pass
    return None, "unknown"


def ticker_context(tk, ticker, today):
    """Trend, RSI, realized-vol range, support/resistance, earnings, sector."""
    h = tk.history(period="1y", auto_adjust=False)["Close"].dropna()
    if len(h) < 60:
        return None
    spot = float(h.iloc[-1])
    d = h.diff()
    up = d.clip(lower=0).rolling(14).mean()
    dn = (-d.clip(upper=0)).rolling(14).mean()
    rsi = float((100 - 100 / (1 + up / dn)).iloc[-1])
    lr = np.log(h / h.shift(1))
    rv30 = (lr.rolling(30).std() * np.sqrt(252)).dropna()
    hi = {n: float(h.tail(n).max()) for n in (20, 60, 252)}
    lo = {n: float(h.tail(n).min()) for n in (20, 60, 252)}
    earn, esrc = next_earnings(tk, ticker, today)
    sector = ETF_SECTOR.get(ticker)
    if sector is None:
        try:
            sector = tk.info.get("sector") or "unknown"
        except Exception:
            sector = "unknown"
    iv_index = None
    if ticker in IV_INDEX:
        try:
            v = yf.Ticker(IV_INDEX[ticker]).history(period="1y")["Close"].dropna()
            if len(v) > 100:
                iv_index = (float(v.iloc[-1]), float(v.min()), float(v.max()), IV_INDEX[ticker])
        except Exception:
            iv_index = None
    return {
        "iv_index": iv_index,
        "spot": spot, "sma20": float(h.tail(20).mean()), "sma50": float(h.tail(50).mean()),
        "rsi14": rsi, "ret20": float(h.iloc[-1] / h.iloc[-21] - 1),
        "rv_lo": float(rv30.min()), "rv_hi": float(rv30.max()),
        "res": sorted(v for v in hi.values() if v > spot * 1.001),
        "sup": sorted((v for v in lo.values() if v < spot * 0.999), reverse=True),
        "earnings": earn, "earnings_source": esrc, "sector": sector,
    }


def desk_check(ctx, kind, delta, atm_iv, oi, spread, req_move, dte, today):
    """Desk filters and 0-100 score for one contract (see module docstring)."""
    fails = []
    hold = dte // 2
    if hold < 1:
        fails.append("expiry < 2x a 1-day hold")
    if not (DELTA_MIN <= abs(delta) <= DELTA_MAX):
        fails.append("delta %.2f outside 0.35-0.60" % abs(delta))
    if ctx.get("iv_index"):
        now, lo, hi, name = ctx["iv_index"]
        rank = (now - lo) / (hi - lo) if hi > lo else np.nan
        rank_src = "IV rank: %s vs its 1y range" % name
    else:
        rng = ctx["rv_hi"] - ctx["rv_lo"]
        rank = (atm_iv - ctx["rv_lo"]) / rng if rng > 0 and not pd.isna(atm_iv) else np.nan
        rank_src = "proxy: ATM IV vs 1y range of 30d realized vol"
    if pd.isna(rank):
        fails.append("IV rank unavailable")
    elif rank > IV_RANK_MAX:
        fails.append("IV rank %.0f%% > 70%%" % (rank * 100))
    exit_day = today + timedelta(days=max(hold, 1))
    e = ctx["earnings"]
    if ctx["earnings_source"] == "unknown":
        fails.append("earnings date unknown")
    elif e is not None and e <= exit_day:
        fails.append("earnings %s in window (only as a flagged earnings trade)" % e)
    spot, sma50, rsi = ctx["spot"], ctx["sma50"], ctx["rsi14"]
    if kind == "call" and not (spot > sma50 and CALL_RSI[0] <= rsi <= CALL_RSI[1]):
        fails.append("trend: call needs price > SMA50 and RSI 45-70")
    if kind == "put" and not (spot < sma50 and PUT_RSI[0] <= rsi <= PUT_RSI[1]):
        fails.append("trend: put needs price < SMA50 and RSI 30-55")
    sgn = 1 if kind == "call" else -1
    s_trend = (10 * clip01(sgn * (spot / sma50 - 1) / 0.05)
               + 8 * (1 if sgn * (ctx["sma20"] - sma50) > 0 else 0)
               + 7 * clip01(sgn * ctx["ret20"] / 0.10))
    s_iv = 25 * (1 - clip01(rank)) if not pd.isna(rank) else 0.0
    s_liq = 12.5 * clip01(1 - spread / MAX_SPREAD_PCT) + 12.5 * clip01(math.log10(max(oi, 1) / 500) / math.log10(20))
    levels = ctx["res"] if kind == "call" else ctx["sup"]
    need = max(abs(req_move) / 100, 0.005)
    if not levels:
        room, s_sr = np.inf, 25.0
    else:
        room = abs(levels[0] / spot - 1)
        s_sr = 25 * clip01(room / (2 * need))
    score = s_trend + s_iv + s_liq + s_sr
    if score < SCORE_MIN:
        fails.append("score %.1f < 70" % score)
    return {
        "desk_pass": not fails, "score": round(score, 1), "score_trend": round(s_trend, 1),
        "score_iv": round(s_iv, 1), "score_liquidity": round(s_liq, 1), "score_sr": round(s_sr, 1),
        "iv_rank": round(rank, 3) if not pd.isna(rank) else np.nan,
        "iv_rank_source": rank_src,
        "atm_iv": round(atm_iv, 4) if not pd.isna(atm_iv) else np.nan,
        "planned_hold_days": hold, "planned_exit": str(exit_day), "time_stop_days": math.ceil(hold / 2),
        "sma50": round(sma50, 2), "rsi14": round(rsi, 1),
        "nearest_level": round(levels[0], 2) if levels else "", "room_pct": round(room * 100, 2) if room != np.inf else "",
        "earnings_next": str(e) if e else "", "earnings_source": ctx["earnings_source"],
        "sector": ctx["sector"], "fail_reasons": "; ".join(fails),
    }


def atm_iv_for(chain, spot, T):
    """Mean IV (solved from mid) of the call and put nearest the money."""
    vals = []
    for kind in ("call", "put"):
        side = chain[chain["type"] == kind].copy()
        side = side[(side["bid"] > 0) & (side["ask"] >= side["bid"])]
        if side.empty:
            continue
        o = side.iloc[(side["strike"] - spot).abs().argsort()[:1]].iloc[0]
        iv = implied_vol((o["bid"] + o["ask"]) / 2, spot, float(o["strike"]), T, kind)
        if not pd.isna(iv):
            vals.append(iv)
    return float(np.mean(vals)) if vals else np.nan


def screen_ticker(ticker, today):
    tk = yf.Ticker(ticker)
    spot, rv20, last_bar = underlying_info(tk)
    if spot is None:
        print("  %s: no price data, skipped" % ticker, file=sys.stderr)
        return []
    ctx = ticker_context(tk, ticker, today)
    if ctx is None:
        print("  %s: under 60 days of history, skipped" % ticker, file=sys.stderr)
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
        atm_iv = atm_iv_for(chain, spot, max(dte, 0.5) / 365.0)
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
            horizon = max(1, dte // 2)  # desk rule: planned hold = floor(DTE/2)
            delta = bs_delta(spot, K, dte / 365.0, iv, kind)
            req = (be / spot - 1) * 100
            desk = desk_check(ctx, kind, delta, atm_iv, oi, spread_pct, req, dte, today)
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
                **desk,
            })
    return rows


def main():
    show_all = "--all" in sys.argv
    tickers = [t.upper() for t in sys.argv[1:] if not t.startswith("--")] or DEFAULT_UNIVERSE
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
    df = df.sort_values(["desk_pass", "score"], ascending=False)
    df.to_csv(out, index=False)
    ok = df[df["desk_pass"]]
    print("%d contracts passed the hard rules, %d also pass the desk rules (score >= 70) -> %s"
          % (len(df), len(ok), out))
    cols = ["ticker", "type", "strike", "expiry", "dte", "ask", "delta", "iv_rank", "score",
            "score_trend", "score_iv", "score_liquidity", "score_sr", "planned_hold_days",
            "time_stop_days", "est_prob_profit", "sector"]
    with pd.option_context("display.width", 240, "display.max_columns", 30):
        if ok.empty:
            print("No contract passes the desk rules.")
        else:
            print(ok[cols].head(25).to_string(index=False))
        if show_all:
            rej = df[~df["desk_pass"]].sort_values("score", ascending=False)
            print("\nBest rejected:")
            print(rej[["ticker", "type", "strike", "expiry", "delta", "iv_rank", "score", "fail_reasons"]]
                  .head(25).to_string(index=False))


if __name__ == "__main__":
    main()
