"""Strategy search round 1 (rules/search_round1.json, pre-registered 2026-12-11, commit 2af4fcd).

MODELED option prices, not fills. Logs no trades.
  python3 research/search_round1.py select    # all 8 candidates on 2008-2015, picks <= 1 per book
  python3 research/search_round1.py holdout   # the picked candidates on 2016-2026, once
"""
import json, math, os, sys
from datetime import timedelta

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "research", "data")
J = json.load(open(os.path.join(ROOT, "rules", "search_round1.json")))
PR, U, CAND = J["protocol"], J["universe"], J["candidates"]
VOLIDX = {"SPY": "^VIX", "QQQ": "^VXN", "DIA": "^VXD", "GLD": "^GVZ", "USO": "^OVX", "TLT": "^VXTLT"}
RF, HALF, FEE, CAP = 0.04, 0.025, 1.30, 350.0
SEEDS = 100
ENTRY_IV = os.environ.get("ENTRY_IV", "max")  # "avg" = report-only variant
N = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))


def ninv(p):  # inverse normal cdf (Acklam-style via bisection, small use)
    lo, hi = -8.0, 8.0
    for _ in range(60):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if N(m) < p else (lo, m)
    return (lo + hi) / 2


Z40, Z60 = ninv(0.40), ninv(0.60)


def bs(S, K, T, v, kind):
    if T <= 0:
        return max(S - K, 0.0) if kind == "call" else max(K - S, 0.0)
    sq = v * math.sqrt(T)
    d1 = (math.log(S / K) + (RF + 0.5 * v * v) * T) / sq
    if kind == "call":
        return S * N(d1) - K * math.exp(-RF * T) * N(d1 - sq)
    return K * math.exp(-RF * T) * N(sq - d1) - S * N(-d1)


def step(S):
    return 0.5 if S < 25 else 1.0 if S < 200 else 2.5 if S < 500 else 5.0


def pick_strike(S, T, v, kind):
    """Strike with |delta| closest to 0.50 within 0.40-0.60 and ask <= $3.50; None if none."""
    sq = v * math.sqrt(T)
    k_of = lambda z: S * math.exp((RF + 0.5 * v * v) * T - z * sq)  # strike where d1 = z
    lo, hi = k_of(Z60), k_of(Z40)
    st = step(S)
    best = None
    K = math.ceil(lo / st) * st
    while K <= hi + 1e-9:
        d1 = (math.log(S / K) + (RF + 0.5 * v * v) * T) / sq
        dl = N(d1) if kind == "call" else N(d1) - 1
        if 0.40 <= abs(dl) <= 0.60:
            ask = bs(S, K, T, v, kind) * (1 + HALF)
            if ask * 100 <= CAP and (best is None or abs(abs(dl) - 0.5) < abs(abs(best[2]) - 0.5)):
                best = (K, ask, dl)
        K += st
    return best


# ---------------- data ----------------
def load():
    raw = pd.read_csv(os.path.join(DATA, "yf_daily_search_2026-12-11.csv"), parse_dates=["Date"])
    px = {t: g.set_index("Date").sort_index() for t, g in raw.groupby("ticker")}
    spl = pd.read_csv(os.path.join(DATA, "splits_search_2026-12-11.csv"), parse_dates=["date"])
    lr = lambda c: np.log(c / c.shift(1))
    spy = px["SPY"]
    cal = spy.index
    ratio = (px["^VIX"]["Close"].reindex(cal).ffill() / 100 / (lr(spy["Close"]).rolling(60).std() * math.sqrt(252))).clip(0.8, 2.5)
    ind = {}
    for t in U["etfs"] + U["stocks"]:
        d = px[t][["Open", "High", "Low", "Close", "Volume"]].copy()
        c, h, l = d["Close"], d["High"], d["Low"]
        pc = c.shift(1)
        tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
        d["atr_pct"] = tr.ewm(alpha=1 / 14, adjust=False).mean() / c
        for n in (10, 20, 50, 200):
            d[f"sma{n}"] = c.rolling(n).mean()
        d["hc20"] = c.shift(1).rolling(20).max()
        d["lc20"] = c.shift(1).rolling(20).min()
        d["vol20"] = d["Volume"].shift(1).rolling(20).mean()
        d["dv20"] = (c * d["Volume"]).rolling(20).mean()
        d["gap"] = d["Open"] / pc - 1
        d["ret1"] = c / pc - 1
        d["prev_close"], d["prev_atr"], d["prev_sma20"], d["prev_sma200"] = pc, d["atr_pct"].shift(1), d["sma20"].shift(1), d["sma200"].shift(1)
        d["prev_ret1"] = d["ret1"].shift(1)
        rv_iv = lr(c).rolling(60).std() * math.sqrt(252) * ratio.reindex(d.index)
        if t in VOLIDX:
            vi = px[VOLIDX[t]]["Close"].reindex(d.index).ffill() / 100
            d["iv"] = vi.fillna(rv_iv)
            lo, hi = vi.rolling(252).min(), vi.rolling(252).max()
            d["iv_rank"] = (vi - lo) / (hi - lo)
        else:
            d["iv"] = rv_iv
            d["iv_rank"] = np.nan
        f = pd.Series(1.0, index=d.index)
        for s in spl[spl.ticker == t].itertuples():
            f[d.index < s.date] *= s.ratio
        d["f"] = f
        d["eligible"] = (d["dv20"] >= U["min_dollar_volume"]) & (d["Close"] * f >= U["min_price"]) & d["iv"].notna() & d["sma200"].notna()
        ind[t] = d
    # month structure from the SPY calendar
    m = pd.Series(cal.to_period("M"), index=cal)
    pos_from_end = m.groupby(m).cumcount(ascending=False)  # 0 = last trading day
    pos_from_start = m.groupby(m).cumcount()               # 0 = first trading day
    return ind, cal, pos_from_end, pos_from_start


def universe(name):
    if name == "etfs":
        return U["etfs"]
    if name == "us_equity_etfs":
        return U["us_equity_etfs"]
    if name == "index_etfs":
        return U["index_etfs"]
    if name == "stocks":
        return U["stocks"]
    if name == "etfs + stocks":
        return U["etfs"] + U["stocks"]
    return name.split(" (")[0].split()


# ---------------- signals: {ticker: [(date, kind)]}; swing = signal close, day = trade day ----------------
def signals(cid, ind, pfe, pfs):
    c = CAND[cid]
    out = {}
    for t in universe(c["universe"]):
        d = ind[t]
        e = d["eligible"]
        if cid == "S1_donchian":
            call = e & (d.Close > d.hc20) & (d.Close > d.sma200)
            put = e & (d.Close < d.lc20) & (d.Close < d.sma200)
        elif cid == "S2_turn_of_month":
            call = e & (pfe.reindex(d.index) == 1)
            put = call & False
        elif cid == "S3_cheap_iv_trend":
            low = d.iv_rank <= 0.20
            call = e & low & (d.Close > d.sma50)
            put = e & low & (d.Close < d.sma50)
        elif cid == "S4_event_drift":
            rng = (d.High - d.Low).replace(0, np.nan)
            pos = (d.Close - d.Low) / rng
            big = d.Volume >= 2.5 * d.vol20
            call = e & big & (d.gap >= d.prev_atr) & (pos >= 0.5)
            put = e & big & (d.gap <= -d.prev_atr) & (pos <= 0.5)
        elif cid == "D1_gap_and_go":
            ok = e.shift(1, fill_value=False)
            call = ok & (d.gap >= 0.5 * d.prev_atr) & (d.prev_close > d.prev_sma20)
            put = ok & (d.gap <= -0.5 * d.prev_atr) & (d.prev_close < d.prev_sma20)
        elif cid == "D2_gap_fade":
            ok = e.shift(1, fill_value=False)
            call = ok & (d.gap <= -1.0 * d.prev_atr) & (d.prev_close > d.prev_sma20)
            put = ok & (d.gap >= 1.0 * d.prev_atr) & (d.prev_close < d.prev_sma20)
        elif cid == "D3_after_down_day":
            ok = e.shift(1, fill_value=False)
            call = ok & (d.prev_ret1 <= -1.5 * d.prev_atr) & (d.prev_close > d.prev_sma200)
            put = call & False
        elif cid == "D4_event_gap_continuation":
            ok = e.shift(1, fill_value=False)
            call = ok & (d.gap >= 2 * d.prev_atr)
            put = ok & (d.gap <= -2 * d.prev_atr)
        out[t] = [(x, "call") for x in d.index[call.fillna(False)]] + [(x, "put") for x in d.index[put.fillna(False)]]
    return out


def first_friday(day, min_dte):
    fri = day + timedelta(days=(4 - day.weekday()) % 7)
    while (fri - day).days < min_dte:
        fri += timedelta(days=7)
    return fri


# ---------------- trade simulation (signal level, one open position per ticker) ----------------
def run(cid, ind, cal, pfs, events, start, end, half=HALF):
    global HALF
    h0, HALF = HALF, half
    c = CAND[cid]
    day = c["book"] == "day"
    nxt = {cal[i]: cal[i + 1] for i in range(len(cal) - 1)}
    prv = {cal[i + 1]: cal[i] for i in range(len(cal) - 1)}
    trades, blocked = [], 0
    for t, evs in events.items():
        d = ind[t]
        busy_until = None
        for sd, kind in sorted(evs):
            ed = sd if day else nxt.get(sd)
            if ed is None or not (start <= ed <= end) or ed not in d.index:
                continue
            if busy_until is not None and ed <= busy_until:
                continue
            f = d.at[ed, "f"]
            S = d.at[ed, "Open"] * f
            v0 = d.at[prv[ed], "iv"] if day else d.at[sd, "iv"]
            v1 = d.at[ed, "iv"]
            v = (v0 + v1) / 2 if ENTRY_IV == "avg" else max(v0, v1)  # amendment 1b: no stale prior-close IV
            if not (v > 0) or not (S > 0):
                blocked += 1
                continue
            if day:
                exp = first_friday(ed, 2)
                T0 = ((exp - ed).days + 0.27) / 365
            else:
                exp = first_friday(ed, max(21, 2 * math.ceil(c["max_hold_days"] * 7 / 5)))
                T0 = (exp - ed).days / 365
            pk = pick_strike(S, T0, v, kind)
            if pk is None:
                blocked += 1
                continue
            K, ask, dl = pk
                # value in split-adjusted space: K_adj = K / f, then scale back by f
            Ka = K / f
            if day:
                r = d.loc[ed]
                bid = bs(r.Close, Ka, (exp - ed).days / 365, r.iv, kind) * f * (1 - HALF)
                exit_d, why, held = ed, "eod", 0
            else:
                loc0 = d.index.get_loc(ed)
                exit_d = why = None
                for j in range(loc0, len(d.index)):
                    dd = d.index[j]
                    r = d.iloc[j]
                    held = j - loc0
                    bid = bs(r.Close, Ka, (exp - dd).days / 365, r.iv, kind) * f * (1 - HALF)
                    sig = False
                    if cid == "S1_donchian":
                        sig = r.Close < r.sma10 if kind == "call" else r.Close > r.sma10
                    elif cid == "S2_turn_of_month":
                        sig = pfs.get(dd, -1) == 2 and dd.month != ed.month
                    why = ("target" if bid >= 2 * ask else "stop" if bid <= 0.5 * ask else
                           "signal" if sig else "time" if held >= c["max_hold_days"] else None)
                    if why:
                        exit_d = dd
                        break
                if exit_d is None:
                    continue  # still open at data end: not counted
            pnl = (bid - ask) * 100 - FEE
            trades.append(dict(cand=cid, ticker=t, kind=kind, signal=sd, entry=ed, exit=exit_d, why=why, held=held,
                               K=K, expiry=exp, ask=round(ask, 4), bid=round(bid, 4), delta=round(dl, 3), iv=round(v, 4),
                               pnl=round(pnl, 2)))
            busy_until = exit_d
    HALF = h0
    return trades, blocked


def stats(tr):
    if not tr:
        return dict(trades=0)
    p = np.array([x["pnl"] for x in tr])
    sd = p.std(ddof=1) if len(p) > 1 else float("nan")
    return dict(trades=len(p), win_rate=round(float((p > 0).mean()), 3), avg_win=round(float(p[p > 0].mean()), 2) if (p > 0).any() else None,
                avg_loss=round(float(p[p <= 0].mean()), 2) if (p <= 0).any() else None, expectancy=round(float(p.mean()), 2),
                total=round(float(p.sum()), 2), t_stat=round(float(p.mean() / (sd / math.sqrt(len(p)))), 2) if sd and sd > 0 else None)


def random_events(cid, ind, cal, events, start, end, rng):
    day = CAND[cid]["book"] == "day"
    nxt = {cal[i]: cal[i + 1] for i in range(len(cal) - 1)}
    out = {}
    for t, evs in events.items():
        d = ind[t]
        cnt = {}
        for sd, k in evs:
            ed = sd if day else nxt.get(sd)
            if ed is not None and start <= ed <= end:
                cnt[(k, sd.year)] = cnt.get((k, sd.year), 0) + 1
        el = d.index[d["eligible"].shift(1, fill_value=False) if day else d["eligible"]]
        for (k, y), n in cnt.items():
            pool = el[(el.year == y) & (el >= start - timedelta(days=5)) & (el <= end)]
            if len(pool) == 0:
                continue
            for x in rng.choice(pool, size=min(n, len(pool)), replace=False):
                out.setdefault(t, []).append((pd.Timestamp(x), k))
    return out


def evaluate(cid, ind, cal, pfe, pfs, start, end, full=False):
    ev = signals(cid, ind, pfe, pfs)
    tr, blocked = run(cid, ind, cal, pfs, ev, start, end)
    res = dict(all=stats(tr), call=stats([x for x in tr if x["kind"] == "call"]),
               put=stats([x for x in tr if x["kind"] == "put"]), blocked_no_contract=blocked)
    rex = []
    for s in range(SEEDS):
        rt, _ = run(cid, ind, cal, pfs, random_events(cid, ind, cal, ev, start, end, np.random.default_rng(s)), start, end)
        rex.append(stats(rt).get("expectancy", np.nan))
    a = np.array(rex, dtype=float)
    me = res["all"].get("expectancy")
    res["random"] = dict(mean=round(float(np.nanmean(a)), 2), p5_p50_p95=[round(float(np.nanpercentile(a, q)), 2) for q in (5, 50, 95)],
                         strategy_percentile=round(float(np.nanmean(a < me)), 3) if me is not None else None)
    if full:
        t2, _ = run(cid, ind, cal, pfs, ev, start, end, half=2 * HALF)
        res["report_only_spread_doubled"] = stats(t2)
        res["by_year"] = {y: stats([x for x in tr if x["entry"].year == y]) for y in sorted({x["entry"].year for x in tr})}
        res["by_ticker"] = {k: stats([x for x in tr if x["ticker"] == k]) for k in sorted({x["ticker"] for x in tr})}
    return res, tr


def gate(r, g):
    a = r["all"]
    return dict(min_trades=a["trades"] >= g["min_trades"], expectancy=(a.get("expectancy") or -1) > g["expectancy_gt"],
                t_stat=(a.get("t_stat") or -9) >= g["t_stat_min"], random=(r["random"]["strategy_percentile"] or 0) >= g["random_percentile_min"])


def main(which):
    ind, cal, pfe, pfs = load()
    if which == "select":
        start, end = map(pd.Timestamp, PR["selection_window"])
        out, picks = {}, {}
        for cid in CAND:
            r, tr = evaluate(cid, ind, cal, pfe, pfs, start, end)
            r["gate"] = gate(r, PR["selection_gate"])
            r["pass"] = all(r["gate"].values())
            out[cid] = r
            pd.DataFrame(tr).to_csv(os.path.join(DATA, f"search1_select_trades_{cid}.csv"), index=False)
            print(cid, json.dumps(r["all"]), "random", json.dumps(r["random"]), "PASS" if r["pass"] else "fail", flush=True)
        for book in ("day", "swing"):
            ok = [(out[c]["all"]["t_stat"], c) for c in CAND if CAND[c]["book"] == book and out[c]["pass"]]
            picks[book] = max(ok)[1] if ok else None
        out["picks"] = picks
        json.dump(out, open(os.path.join(DATA, "search1_select_summary.json"), "w"), indent=1, default=str)
        print("PICKS", picks)
    else:
        path = os.path.join(DATA, "search1_holdout_summary.json")
        if os.path.exists(path):
            sys.exit("holdout already run once: see " + path)
        picks = json.load(open(os.path.join(DATA, "search1_select_summary.json")))["picks"]
        start, end = map(pd.Timestamp, PR["holdout_window"])
        out = {}
        for book, cid in picks.items():
            if not cid:
                out[book] = "no candidate passed selection"
                continue
            r, tr = evaluate(cid, ind, cal, pfe, pfs, start, end, full=True)
            r["gate"] = gate(r, PR["holdout_gate"])
            r["pass"] = all(r["gate"].values())
            out[book] = {cid: r}
            pd.DataFrame(tr).to_csv(os.path.join(DATA, f"search1_holdout_trades_{cid}.csv"), index=False)
        json.dump(out, open(path, "w"), indent=1, default=str)
        print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1])
