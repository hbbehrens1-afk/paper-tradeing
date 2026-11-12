#!/usr/bin/env python3
"""Find niche, fast-moving names that are still tradable with long options.

Usage: python3 discover.py [--extra T1,T2,...]

Sources (all free, no key):
  - Yahoo's live screens: most actives, day gainers, day losers
  - a fixed watchlist of liquid mid-caps across sectors (WATCH below)
  - --extra: tickers you add, e.g. from Alpha Vantage TOP_GAINERS_LOSERS or news

For each name it measures what is unusual today: price move, relative volume
(today vs 20-day average), options volume vs open interest in the nearest
expiries, and call/put volume skew. Names with no contract that could pass the
hard rules (OI >= 500, vol >= 100, spread <= 10%, cost <= $350, 1-42 DTE) are
dropped. Output: data/cache/discovery-YYYY-MM-DD.csv, sorted by signal score.
This is a list of leads, not picks: every pick still needs a specific, dated
catalyst confirmed from news or filings.
"""
import os
import sys
import warnings
from datetime import date, datetime

warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd
import yfinance as yf

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "cache")

CORE = {"SPY", "QQQ", "IWM", "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL",
        "TSLA", "AMD", "JPM", "XLE", "XLF", "AVGO", "NFLX", "BAC", "XOM", "COST", "DIA"}

WATCH = [
    # software / internet
    "PLTR", "SNOW", "CRWD", "NET", "SHOP", "DDOG", "MDB", "ZS", "RBLX", "U", "ROKU", "PINS", "SNAP",
    # fintech / crypto-linked
    "SOFI", "HOOD", "AFRM", "UPST", "COIN", "MSTR", "MARA", "RIOT", "PYPL",
    # semis / hardware / AI infra
    "SMCI", "ARM", "MU", "INTC", "MRVL", "ON", "DELL", "CRWV", "NBIS", "VRT",
    # EV / autos / mobility
    "RIVN", "LCID", "NIO", "F", "GM", "UBER", "LYFT",
    # space / quantum / speculative tech
    "RKLB", "LUNR", "ASTS", "IONQ", "RGTI",
    # travel / consumer
    "CCL", "NCLH", "AAL", "UAL", "DAL", "ABNB", "DKNG", "CVNA", "LULU", "NKE", "CMG",
    # energy / materials / clean energy
    "OXY", "DVN", "FCX", "CLF", "CCJ", "ENPH", "FSLR",
    # health / biotech
    "MRNA", "HIMS", "PFE", "NVO",
    # China ADRs
    "BABA", "JD", "PDD", "BIDU",
]

MIN_OI, MIN_VOL, MAX_SPREAD, MAX_COST = 500, 100, 0.10, 350.0
MIN_MCAP = 1.5e9


def live_screens():
    out = {}
    for q in ("most_actives", "day_gainers", "day_losers"):
        try:
            for x in yf.screen(q, count=50).get("quotes", []):
                sym = x.get("symbol")
                if not sym or "." in sym or "-" in sym:
                    continue
                if (x.get("marketCap") or 0) < MIN_MCAP:
                    continue
                out.setdefault(sym, set()).add(q)
        except Exception as e:
            print("screen %s failed: %s" % (q, e), file=sys.stderr)
    return out


def rsi(closes, n=14):
    d = closes.diff().dropna()
    up = d.clip(lower=0).rolling(n).mean()
    dn = (-d.clip(upper=0)).rolling(n).mean()
    rs = up / dn
    return float((100 - 100 / (1 + rs)).iloc[-1]) if len(rs.dropna()) else np.nan


def measure(sym, today):
    tk = yf.Ticker(sym)
    h = tk.history(period="3mo", auto_adjust=False)
    if len(h) < 25:
        return None
    c, v = h["Close"], h["Volume"]
    px = float(c.iloc[-1])
    chg = float(c.iloc[-1] / c.iloc[-2] - 1) * 100
    relvol = float(v.iloc[-1] / v.iloc[-21:-1].mean()) if v.iloc[-21:-1].mean() > 0 else np.nan
    ret20 = float(c.iloc[-1] / c.iloc[-21] - 1) * 100
    sma20 = float(c.tail(20).mean())
    exps = []
    for e in tk.options:
        dte = (datetime.strptime(e, "%Y-%m-%d").date() - today).days
        if 1 <= dte <= 42:
            exps.append(e)
    exps = exps[:2]
    cvol = pvol = oi = 0.0
    tradable = 0
    for e in exps:
        oc = tk.option_chain(e)
        for side, df in (("call", oc.calls), ("put", oc.puts)):
            df = df.fillna(0)
            if side == "call":
                cvol += df["volume"].sum()
            else:
                pvol += df["volume"].sum()
            oi += df["openInterest"].sum()
            ok = df[(df["bid"] > 0) & (df["ask"] >= df["bid"]) & (df["ask"] * 100 <= MAX_COST)
                    & (df["openInterest"] >= MIN_OI) & (df["volume"] >= MIN_VOL)]
            if not ok.empty:
                mid = (ok["bid"] + ok["ask"]) / 2
                tradable += int((((ok["ask"] - ok["bid"]) / mid) <= MAX_SPREAD).sum())
    if tradable == 0:
        return None
    vol_oi = (cvol + pvol) / oi if oi else np.nan
    cp = cvol / pvol if pvol else np.nan
    # Signal score: how unusual today is. Each term is capped so no single
    # input dominates.
    score = (min(abs(chg) / 5, 2)
             + min((relvol or 0) / 2, 2)
             + min((vol_oi or 0) / 0.5, 2)
             + (0.5 if not np.isnan(cp) and (cp > 3 or cp < 0.33) else 0))
    return {
        "ticker": sym, "price": round(px, 2), "chg_pct": round(chg, 2),
        "rel_volume": round(relvol, 2), "ret20_pct": round(ret20, 2),
        "vs_sma20_pct": round((px / sma20 - 1) * 100, 2), "rsi14": round(rsi(c), 1),
        "opt_vol_oi": round(vol_oi, 2), "call_put_vol": round(cp, 2) if not np.isnan(cp) else "",
        "tradable_contracts": tradable, "score": round(score, 2),
    }


def main():
    extra = []
    if "--extra" in sys.argv:
        i = sys.argv.index("--extra")
        extra = [t.strip().upper() for t in sys.argv[i + 1].split(",") if t.strip()]
    today = date.today()
    found = live_screens()
    names = {}
    for s, why in found.items():
        names[s] = set(why)
    for s in WATCH:
        names.setdefault(s, set()).add("watchlist")
    for s in extra:
        names.setdefault(s, set()).add("extra")
    rows = []
    for s in sorted(names):
        if s in CORE:
            continue
        try:
            r = measure(s, today)
        except Exception as e:
            print("  %s failed: %s" % (s, str(e)[:80]), file=sys.stderr)
            continue
        if r:
            r["found_by"] = "+".join(sorted(names[s]))
            rows.append(r)
    df = pd.DataFrame(rows)
    os.makedirs(CACHE, exist_ok=True)
    out = os.path.join(CACHE, "discovery-%s.csv" % today.isoformat())
    if df.empty:
        df.to_csv(out, index=False)
        print("No tradable leads. Wrote empty %s" % out)
        return
    df = df.sort_values("score", ascending=False)
    df.to_csv(out, index=False)
    print("%d tradable leads (of %d names checked) -> %s" % (len(df), len(names), out))
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(df.head(20).to_string(index=False))


if __name__ == "__main__":
    main()
