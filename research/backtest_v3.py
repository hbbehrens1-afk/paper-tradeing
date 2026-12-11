"""Phase 3 backtest of Rulebook v3 (pre-registered 2026-12-11, rules/rules_v3.json, commit 37f38de).

MODELED option prices, not observed fills. Nothing here logs a trade or touches trades.csv.

  python3 research/backtest_v3.py dev | holdout_a | holdout_b

Inputs (cached in research/data/, fetched 2026-12-11 from yfinance):
  yf_daily_v3_2026-12-11.csv  daily OHLCV, split-adjusted, 2014-01-02..2026-12-10 (16 ETFs + 6 vol indices)
  splits_v3_2026-12-11.csv    split history, to price contracts at as-traded prices
Every rule number is read from rules/rules_v3.json.
"""
import json, math, os, sys
from datetime import timedelta

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.stats import norm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "research", "data")
J = json.load(open(os.path.join(ROOT, "rules", "rules_v3.json")))
U, M, C, X, RK, V = J["universe"], J["signal_m1"], J["contract"], J["exits"], J["risk"], J["validation"]
TICKERS = U["tickers"]
GROUP = {t: g for g, ts in U["groups"].items() for t in ts}
VOLIDX = V["iv_model"]["vol_index"]
RF = 0.04
FEE = J["fees_per_contract_side"] * 2
CAP = J["max_premium_usd"]
N_SEEDS = 200


def bs(S, K, T, v, kind):
    if T <= 0:
        return max(S - K, 0.0) if kind == "call" else max(K - S, 0.0)
    d1 = (math.log(S / K) + (RF + 0.5 * v * v) * T) / (v * math.sqrt(T))
    d2 = d1 - v * math.sqrt(T)
    if kind == "call":
        return S * norm.cdf(d1) - K * math.exp(-RF * T) * norm.cdf(d2)
    return K * math.exp(-RF * T) * norm.cdf(-d2) - S * norm.cdf(-d1)


def bs_delta(S, K, T, v, kind):
    d1 = (math.log(S / K) + (RF + 0.5 * v * v) * T) / (v * math.sqrt(T))
    return norm.cdf(d1) if kind == "call" else norm.cdf(d1) - 1


def load():
    raw = pd.read_csv(os.path.join(DATA, "yf_daily_v3_2026-12-11.csv"), parse_dates=["Date"])
    px = {t: g.set_index("Date").sort_index() for t, g in raw.groupby("ticker")}
    spl = pd.read_csv(os.path.join(DATA, "splits_v3_2026-12-11.csv"), parse_dates=["date"])
    lr = lambda c: np.log(c / c.shift(1))
    spy = px["SPY"]
    ratio = (px["^VIX"]["Close"].reindex(spy.index).ffill() / 100 /
             (lr(spy["Close"]).rolling(60).std() * math.sqrt(252))).clip(0.8, 2.5)
    ind = {}
    for t in TICKERS:
        d = px[t][["Open", "High", "Low", "Close", "Volume"]].copy()
        c = d["Close"]
        d["sma_trend"] = c.rolling(M["trend_sma"]).mean()
        d["sma_exit"] = c.rolling(M["exit_sma"]).mean()
        ch = c.diff()
        a = 1.0 / M["rsi_len"]
        up = ch.clip(lower=0).ewm(alpha=a, adjust=False).mean()
        dn = (-ch).clip(lower=0).ewm(alpha=a, adjust=False).mean()
        d["rsi"] = 100 - 100 / (1 + up / dn)
        d["dollar_vol20"] = (c * d["Volume"]).rolling(20).mean()
        d["rv20"] = lr(c).rolling(20).std() * math.sqrt(252)
        if t in VOLIDX:
            d["iv"] = px[VOLIDX[t]]["Close"].reindex(d.index).ffill() / 100
        else:
            d["iv"] = lr(c).rolling(60).std() * math.sqrt(252) * ratio.reindex(d.index)
        f = pd.Series(1.0, index=d.index)
        for s in spl[spl.ticker == t].itertuples():
            f[d.index < s.date] *= s.ratio
        d["f"] = f
        ind[t] = d
    return ind, spy.index


def signals(ind, cal, start, end):
    """[(signal_date, ticker, kind)] for signals whose entry session is inside [start, end]."""
    nxt = {cal[i]: cal[i + 1] for i in range(len(cal) - 1)}
    out = []
    for t in TICKERS:
        d = ind[t]
        ok = d["sma_trend"].notna() & d["rsi"].notna() & (d["dollar_vol20"] >= U["min_dollar_volume"])
        call = ok & (d["Close"] > d["sma_trend"]) & (d["rsi"] <= M["call_rsi_max"])
        put = ok & (d["Close"] < d["sma_trend"]) & (d["rsi"] >= M["put_rsi_min"])
        for kind, m in (("call", call), ("put", put)):
            for s in d.index[m]:
                if s in nxt and start <= nxt[s] <= end:
                    out.append((s, t, kind))
    return out


def choose(ind, t, s, e, kind, half):
    d = ind[t]
    sig, ent = d.loc[s], d.loc[e]
    f = ent["f"]
    S = ent["Open"] * f
    iv = sig["iv"]
    if not (iv > 0):
        return None, "no IV"
    fri = e + timedelta(days=(4 - e.weekday()) % 7)
    while (fri - e).days < C["dte"][0]:
        fri += timedelta(days=7)
    dte = (fri - e).days
    T = dte / 365
    step = 0.5 if S < 25 else 1.0
    best = None
    for K in np.arange(max(step, math.floor(S * 0.8 / step) * step), S * 1.2 + step, step):
        mid = bs(S, K, T, iv, kind)
        dl = bs_delta(S, K, T, iv, kind)
        ask = mid * (1 + half)
        if C["delta"][0] <= abs(dl) <= C["delta"][1] and ask * 100 <= CAP:
            if best is None or abs(abs(dl) - 0.5) < abs(abs(best[2]) - 0.5):
                best = (K, mid, dl)
    if best is None:
        return None, "no strike with |delta| 0.40-0.60 under $350"
    K, mid, dl = best
    ask = mid * (1 + half)
    Th = (dte - 7) / 365  # planned exit: 5 trading days ~ 7 calendar days
    try:
        BE = brentq(lambda x: bs(x, K, Th, iv, kind) * (1 - half) - ask, S * 0.2, S * 5)
        z = (math.log(S / BE) - 0.5 * iv * iv * 7 / 365) / (iv * math.sqrt(7 / 365))
        pp = norm.cdf(z) if kind == "call" else norm.cdf(-z)
    except ValueError:
        pp = float("nan")
    return dict(ticker=t, kind=kind, K=K, K_adj=K / f, f_entry=f, expiry=fri, dte=dte, iv=iv,
                iv_rv20=iv / sig["rv20"] if sig["rv20"] > 0 else np.nan, delta=dl, ask=ask,
                prob_profit=pp, signal_date=s, entry_date=e), None


def simulate(ind, cal, events, end, half):
    """events: [(signal_date, ticker, kind)]. Entries at the next open, exits at closes."""
    nxt = {cal[i]: cal[i + 1] for i in range(len(cal) - 1)}
    by_entry = {}
    for s, t, k in sorted(events, key=lambda x: (x[0], x[1], x[2])):
        by_entry.setdefault(nxt[s], []).append((s, t, k))
    days = [d for d in cal if d >= min(by_entry) ] if by_entry else []
    open_pos, closed, blocked = [], [], {}
    realized, peak, eq_prev, week_eq, killed = 0.0, J["book_usd"], J["book_usd"], J["book_usd"], None
    curve = []
    bump = lambda k: blocked.__setitem__(k, blocked.get(k, 0) + 1)
    for n, today in enumerate(days):
        if n and today.weekday() < days[n - 1].weekday():
            week_eq = eq_prev
        for s, t, kind in by_entry.get(today, []):
            if killed is None and (peak - eq_prev) / peak >= RK["drawdown_kill_pct"]:
                killed = today
            if killed is not None:
                bump("risk: drawdown kill switch"); continue
            if eq_prev - week_eq <= -RK["weekly_loss_halt_usd"]:
                bump("risk: weekly loss halt"); continue
            if any(p["ticker"] == t for p in open_pos):
                bump("ticker already open"); continue
            pos, why = choose(ind, t, s, today, kind, half)
            if pos is None:
                bump(why); continue
            if len(open_pos) >= RK["max_open"]:
                bump("risk: max open"); continue
            if sum(p["ask"] * 100 for p in open_pos) + pos["ask"] * 100 > RK["max_total_premium_usd"]:
                bump("risk: total premium"); continue
            if sum(1 for p in open_pos if GROUP[p["ticker"]] == GROUP[t] and p["kind"] == kind) >= RK["max_same_group_direction"]:
                bump("risk: group/direction"); continue
            open_pos.append(pos)
        still = []
        for p in open_pos:
            d = ind[p["ticker"]].loc[today]
            T = (p["expiry"] - today).days / 365
            bid = bs(d["Close"], p["K_adj"], T, d["iv"], p["kind"]) * p["f_entry"] * (1 - half)
            held = cal.get_loc(today) - cal.get_loc(p["entry_date"])
            sig_exit = d["Close"] > d["sma_exit"] if p["kind"] == "call" else d["Close"] < d["sma_exit"]
            reason = ("target" if bid >= p["ask"] * X["target_mult"] else
                      "signal" if sig_exit else
                      "time" if held >= X["max_hold_trading_days"] else None)
            p["bid"] = bid
            if reason:
                pnl = (bid - p["ask"]) * 100 - FEE
                realized += pnl
                closed.append({**p, "exit_date": today, "exit_bid": bid, "exit_reason": reason, "held": held,
                               "pnl_usd": round(pnl, 2), "pnl_pct": bid / p["ask"] - 1,
                               "und_ret": d["Close"] / ind[p["ticker"]].loc[p["entry_date"], "Open"] - 1})
            else:
                still.append(p)
        open_pos = still
        eq = J["book_usd"] + realized + sum((p["bid"] - p["ask"]) * 100 - FEE for p in open_pos)
        peak = max(peak, eq)
        curve.append((today, eq))
        eq_prev = eq
        if today > end and not open_pos:
            break
    return closed, blocked, curve, killed, open_pos


def stats(rows):
    if not rows:
        return dict(trades=0)
    p = np.array([r["pnl_usd"] for r in rows])
    w, l = p[p > 0], p[p <= 0]
    pp = [r["prob_profit"] for r in rows if r["prob_profit"] == r["prob_profit"]]
    return dict(trades=len(p), win_rate=round(len(w) / len(p), 3),
                avg_win=round(float(w.mean()), 2) if len(w) else None,
                avg_loss=round(float(l.mean()), 2) if len(l) else None,
                expectancy=round(float(p.mean()), 2), total=round(float(p.sum()), 2),
                avg_est_prob_profit=round(float(np.mean(pp)), 3) if pp else None)


def max_dd(curve):
    eq = np.array([e for _, e in curve]) if curve else np.array([J["book_usd"]])
    pk = np.maximum.accumulate(np.maximum(eq, J["book_usd"]))
    i = int((pk - eq).argmax())
    return round(float(pk[i] - eq[i]), 2), round(float((pk[i] - eq[i]) / pk[i]), 4)


def random_events(ind, cal, events, start, end, rng):
    """Same ticker, same direction, same count per ticker-year, random entry dates in the window."""
    prev = {cal[i + 1]: cal[i] for i in range(len(cal) - 1)}
    out, cnt = [], {}
    for s, t, k in events:
        key = (t, k, s.year)
        cnt[key] = cnt.get(key, 0) + 1
    for (t, k, y), n in cnt.items():
        pool = [d for d in ind[t].index if d.year == y and start <= d <= end and d in prev
                and ind[t].loc[prev[d], "iv"] > 0]
        for d in rng.choice(pool, size=min(n, len(pool)), replace=False):
            out.append((prev[pd.Timestamp(d)], t, k))
    return out


def main(which):
    key = {"dev": "development", "holdout_a": "holdout_a", "holdout_b": "holdout_b"}[which]
    start, end = map(pd.Timestamp, V[key])
    ind, cal = load()
    ev = signals(ind, cal, start, end)
    half = C["max_spread_pct"] / 2
    closed, blocked, curve, killed, still = simulate(ind, cal, ev, end, half)
    sides = ("call", "put")
    res = dict(window=V[key], rules="rules/rules_v3.json (v3, pre-registered 2026-12-11)",
               model_note="modeled option prices, not fills",
               signal_events={k: sum(1 for e in ev if e[2] == k) for k in sides},
               all=stats(closed), by_side={k: stats([c for c in closed if c["kind"] == k]) for k in sides},
               blocked=blocked, kill_switch=str(killed.date()) if killed else None,
               max_drawdown_usd=max_dd(curve)[0], max_drawdown_pct=max_dd(curve)[1],
               open_at_data_end=len(still))
    res["by_exit"] = {r: stats([c for c in closed if c["exit_reason"] == r]) for r in sorted({c["exit_reason"] for c in closed})}
    res["by_group"] = {f"{g} {k}": stats([c for c in closed if GROUP[c["ticker"]] == g and c["kind"] == k])
                       for g in U["groups"] for k in sides if any(GROUP[c["ticker"]] == g and c["kind"] == k for c in closed)}
    res["by_ticker"] = {t: stats([c for c in closed if c["ticker"] == t]) for t in sorted({c["ticker"] for c in closed})}
    res["avg_underlying_return_signed"] = {k: round(float(np.mean([c["und_ret"] * (1 if k == "call" else -1)
                                                                   for c in closed if c["kind"] == k])), 4)
                                           if any(c["kind"] == k for c in closed) else None for k in sides}
    sp = ind["SPY"].loc[start:end]
    r = sp["Close"].iloc[-1] / sp["Open"].iloc[0] - 1
    res["spy_buy_hold"] = dict(ret_pct=round(float(r), 4), usd_on_book=round(float(J["book_usd"] * r), 2),
                               note="price return, dividends excluded")
    c2, _, _, _, _ = simulate(ind, cal, ev, end, half * 2)
    res["report_only_spread_doubled"] = dict(all=stats(c2), by_side={k: stats([c for c in c2 if c["kind"] == k]) for k in sides})
    rnd = {k: [] for k in sides}
    for seed in range(N_SEEDS):
        cr, _, _, _, _ = simulate(ind, cal, random_events(ind, cal, ev, start, end, np.random.default_rng(seed)), end, half)
        for k in sides:
            s = stats([c for c in cr if c["kind"] == k])
            rnd[k].append(s.get("expectancy", np.nan))
    res["random_baseline"] = {}
    for k in sides:
        a = np.array(rnd[k], dtype=float)
        me = res["by_side"][k].get("expectancy")
        res["random_baseline"][k] = dict(
            seeds=N_SEEDS, mean_expectancy=round(float(np.nanmean(a)), 2) if np.isfinite(a).any() else None,
            p5_p50_p95=[round(float(np.nanpercentile(a, q)), 2) for q in (5, 50, 95)] if np.isfinite(a).any() else None,
            strategy_percentile=round(float(np.nanmean(a < me)), 3) if me is not None and np.isfinite(a).any() else None)
    g = V["gate_each_side"]
    res["gate_inputs"] = {k: dict(trades=res["by_side"][k]["trades"], expectancy=res["by_side"][k].get("expectancy"),
                                  random_percentile=res["random_baseline"][k]["strategy_percentile"]) for k in sides}
    if which == "holdout_a":
        res["gate_holdout_a"] = {k: dict(
            min_trades=res["by_side"][k]["trades"] >= g["holdout_a_min_trades"],
            expectancy_positive=(res["by_side"][k].get("expectancy") or -1) > g["holdout_a_expectancy_after_costs_gt"],
            random_pct=(res["random_baseline"][k]["strategy_percentile"] or 0) >= g["holdout_a_random_percentile_min"])
            for k in sides}
    if which == "holdout_b":
        res["gate_holdout_b"] = {k: dict(expectancy_ge_0=(res["by_side"][k].get("expectancy") if res["by_side"][k]["trades"] else -1)
                                         >= g["holdout_b_expectancy_after_costs_ge"]) for k in sides}
    cols = ["ticker", "kind", "signal_date", "entry_date", "K", "expiry", "dte", "iv", "iv_rv20", "delta", "ask",
            "prob_profit", "exit_date", "exit_reason", "held", "exit_bid", "pnl_usd", "pnl_pct", "und_ret"]
    pd.DataFrame(closed, columns=cols).round(4).to_csv(os.path.join(DATA, f"backtest_v3_trades_{which}.csv"), index=False)
    pd.DataFrame(curve, columns=["date", "equity"]).to_csv(os.path.join(DATA, f"backtest_v3_equity_{which}.csv"), index=False)
    json.dump(res, open(os.path.join(DATA, f"backtest_v3_summary_{which}.json"), "w"), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dev")
