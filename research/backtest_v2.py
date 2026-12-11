"""Phase 3 backtest of Rulebook v2.1, swing book only (Henry 2026-12-06: "yfinance daily, swing only").

MODELED option prices, not observed fills. Nothing here logs a trade or touches trades.csv.

  python3 research/backtest_v2.py dev        # development window: code check only
  python3 research/backtest_v2.py holdout    # the single out-of-sample run

Inputs (all cached in research/data/, fetched 2026-12-06):
  yf_daily_2026-12-06.csv   yfinance daily OHLCV, split-adjusted, 2022-01-03..2026-12-04
  splits_2026-12-06.csv     yfinance split history (to price contracts at as-traded prices)
  earnings_dates.csv        Alpha Vantage EARNINGS report dates (stocks only)

Model (fixed before any result; see reports/phase3-backtest-2026-12-06.md):
  - Signal on the completed bar of day s, entry at the open of the next session e.
  - Expiry: the latest Friday with DTE <= 42 (always 36-42 DTE, so >= 21).
  - IV: SPY/QQQ/DIA = VIX/VXN/VXD close / 100. Others = RV60 x clip(VIX / SPY RV60, 0.8, 2.5).
    Flat across strikes (no skew) and expiries. IV rank for SPY/QQQ/DIA = index vol in its 252-day range.
  - Strike grid $1 (<$100), $2.5 (<$250), $5. Pick |delta| closest to 0.50 within 0.40-0.60 with ask <= $3.50.
  - Fills: ask = mid x 1.025, bid = mid x 0.975 (half the 5% max spread each side), fees $0.65/contract/side.
  - Exits checked once a day at the close, filled at that close's model bid.
  - Untested (no data): OI/volume, quote-sanity checks, macro calendar, daily loss halt (entries modeled at the open).
"""
import json, math, os, sys
from datetime import timedelta

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.stats import norm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "rules"))
import rules_v2 as R  # noqa: E402

P = R.P
DATA = os.path.join(ROOT, "research", "data")
RF = 0.04
DATA_END = pd.Timestamp("2026-12-04")
INDEX_VOL = P["quote"]["index_vol"]
UNIVERSE = "SPY QQQ IWM AAPL MSFT NVDA AMZN META GOOGL TSLA AMD JPM XLE XLF AVGO NFLX BAC XOM COST DIA".split()
ETFS = {"SPY", "QQQ", "IWM", "DIA", "XLE", "XLF"}
SECTOR = {"AAPL": "tech", "MSFT": "tech", "NVDA": "tech", "AMD": "tech", "AVGO": "tech",
          "GOOGL": "comm", "META": "comm", "NFLX": "comm", "AMZN": "discretionary", "TSLA": "discretionary",
          "JPM": "financials", "BAC": "financials", "XLF": "financials", "XOM": "energy", "XLE": "energy",
          "COST": "staples", "SPY": "index", "QQQ": "index", "IWM": "index", "DIA": "index"}
RATIO_CLIP = (0.8, 2.5)


# ---------------- Black-Scholes ----------------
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


def prob_beyond(S, BE, T, v, kind):
    d = (math.log(S / BE) - 0.5 * v * v * T) / (v * math.sqrt(T))
    return norm.cdf(d) if kind == "call" else norm.cdf(-d)


HALF = P["swing"]["contract"]["max_spread_pct"] / 2  # 0.025


# ---------------- data ----------------
def load():
    raw = pd.read_csv(os.path.join(DATA, "yf_daily_2026-12-06.csv"), parse_dates=["Date"])
    px = {t: g.set_index("Date").sort_index()[["Open", "High", "Low", "Close", "Volume"]]
          for t, g in raw.groupby("ticker")}
    spl = pd.read_csv(os.path.join(DATA, "splits_2026-12-06.csv"), parse_dates=["date"])
    ern = pd.read_csv(os.path.join(DATA, "earnings_dates.csv"), parse_dates=["reported_date"])
    ind = {t: R.add_indicators(px[t]) for t in UNIVERSE}
    spy = ind["SPY"]
    vix = px["^VIX"]["Close"]
    lr = lambda c: np.log(c / c.shift(1))
    spy_rv60 = lr(spy["Close"]).rolling(60).std() * math.sqrt(252)
    ratio = (vix.reindex(spy.index).ffill() / 100 / spy_rv60).clip(*RATIO_CLIP)
    for t in UNIVERSE:
        d = ind[t]
        r = lr(d["Close"])
        if t in INDEX_VOL:
            iv = px[INDEX_VOL[t]]["Close"].reindex(d.index).ffill() / 100
            lo, hi = iv.rolling(252).min(), iv.rolling(252).max()
            d["iv_rank"] = (iv - lo) / (hi - lo)
        else:
            iv = (r.rolling(60).std() * math.sqrt(252)) * ratio.reindex(d.index)
            d["iv_rank"] = np.nan
        d["iv_model"] = iv
        sr = lr(spy["Close"]).reindex(d.index)
        d["beta"] = r.rolling(252).cov(sr) / sr.rolling(252).var()
        # as-traded price factor: multiply split-adjusted prices by the product of later splits
        f = pd.Series(1.0, index=d.index)
        for _, s in spl[spl.ticker == t].iterrows():
            f[d.index < s.date] *= s.ratio
        d["f"] = f
    E = {}
    for t, g in ern.groupby("ticker"):
        E[t] = sorted((r.reported_date, r.report_time) for r in g.itertuples())
    return ind, spy, E


# ---------------- earnings ----------------
def earnings_in_hold(E, t, start, end):
    """True/False, or None if unknown. Pre-market report on a held session, or post-market on a
    session the position is held past, counts."""
    if t in ETFS:
        return False
    ev = E.get(t)
    if not ev:
        return None
    for d, when in ev:
        if when == "post-market" and start <= d < end:
            return True
        if when != "post-market" and start <= d <= end:
            return True
    if end > DATA_END and (end - ev[-1][0]).days >= 75:
        return None  # the next report could fall in the hold and is not in the data
    return False


def earnings_next_session(E, t, today, nxt):
    if t in ETFS or t not in E:
        return False
    for d, when in E[t]:
        if when == "post-market" and d == today:
            return True
        if when != "post-market" and nxt is not None and d == nxt:
            return True
    return False


# ---------------- contract choice ----------------
def grid_step(px):
    return 1.0 if px < 100 else 2.5 if px < 250 else 5.0


def choose_contract(ind, E, t, s_date, e_date, kind, cap=True):
    d = ind[t]
    sig, ent = d.loc[s_date], d.loc[e_date]
    S_adj, f = ent["Open"], ent["f"]
    S = S_adj * f                                     # as-traded underlying at entry
    iv, rv20 = sig["iv_model"], sig["rv20"]
    if not (iv > 0) or not (rv20 > 0):
        return None, ["no IV/RV"]
    fri = e_date + timedelta(days=(4 - e_date.weekday()) % 7)
    while (fri + timedelta(days=7) - e_date).days <= P["swing"]["contract"]["dte"][1]:
        fri += timedelta(days=7)
    dte = (fri - e_date).days
    T = dte / 365
    step = grid_step(S)
    best = None
    for K in np.arange(math.floor(S * 0.75 / step) * step, S * 1.25 + step, step):
        if K <= 0:
            continue
        mid = bs(S, K, T, iv, kind)
        dl = bs_delta(S, K, T, iv, kind)
        ask = mid * (1 + HALF)
        if not (0.40 <= abs(dl) <= 0.60) or (cap and ask * 100 > P["max_premium_usd"]):
            continue
        if best is None or abs(abs(dl) - 0.5) < abs(abs(best[2]) - 0.5):
            best = (K, mid, dl)
    if best is None:
        return None, ["no strike with |delta| 0.40-0.60 under $350" if cap else "no strike"]
    K, mid, dl = best
    ask = mid * (1 + HALF)
    hold_cal = R.swing_hold_days(dte)
    Th = (dte - hold_cal) / 365
    try:
        BE = brentq(lambda x: bs(x, K, Th, iv, kind) * (1 - HALF) - ask, S * 0.2, S * 5)
        pp = prob_beyond(S, BE, hold_cal / 365, iv, kind)
    except ValueError:
        pp = 0.0
    theta = mid - bs(S, K, T - 1 / 365, iv, kind)
    planned_exit = e_date + timedelta(days=hold_cal)
    c = dict(dte=dte, delta=dl, oi=10 ** 9, volume=10 ** 9, spread_pct=2 * HALF, iv=iv, rv20=rv20,
             iv_rank=(sig["iv_rank"] if t in INDEX_VOL else None), theta_per_day=theta, ask=ask,
             prob_profit=pp, earnings_in_hold=earnings_in_hold(E, t, e_date, planned_exit))
    ok, why = R.swing_contract_ok(c)
    if not cap and "premium cap" in why:
        why.remove("premium cap")
        ok = not why
    pos = dict(ticker=t, kind=kind, K=K, K_adj=K / f, f_entry=f, expiry=fri, dte=dte, iv=iv, delta=dl,
               ask=round(ask, 4), mid=mid, prob_profit=pp, theta=theta, planned_exit=planned_exit,
               S_entry=S, beta=sig["beta"] if not pd.isna(sig["beta"]) else 1.0)
    return (pos if ok else None), why


def mark(ind, pos, date):
    d = ind[pos["ticker"]].loc[date]
    T = (pos["expiry"] - date).days / 365
    return bs(d["Close"], pos["K_adj"], T, d["iv_model"], pos["kind"]) * pos["f_entry"] * (1 - HALF)


# ---------------- signals ----------------
def all_signals(ind, spy, days):
    """{signal_date: [(ticker, sig, kind)]} for single-signal days; plus counts of blocked/multiple."""
    out, stats = {}, {"blocked": {}, "multiple": 0, "raw": 0}
    for t in UNIVERSE:
        d = ind[t]
        pos = {dt: i for i, dt in enumerate(d.index)}
        for dt in days:
            if dt not in pos:
                continue
            kept, blocked = R.swing_signals(d, pos[dt], spy)
            stats["raw"] += len(kept) + len(blocked)
            for b in blocked:
                k = b.split(": ", 1)[1]
                stats["blocked"][k] = stats["blocked"].get(k, 0) + 1
            if len(kept) > 1:
                stats["multiple"] += 1
            elif len(kept) == 1:
                out.setdefault(dt, []).append((t, kept[0][0], kept[0][1]))
    for dt in out:
        out[dt].sort()
    return out, stats


# ---------------- portfolio simulation ----------------
def simulate(ind, spy, E, sigs, window, direction=None, rng=None, cap=True, gate=True):
    start, end = map(pd.Timestamp, window)
    cal = spy.index
    days = [d for d in cal if d >= start]
    open_pos, closed, blocked = [], [], {}
    realized, peak, equity_curve = 0.0, P["book_usd"], []
    killed = None
    eq_prev = P["book_usd"]
    week_start_eq = P["book_usd"]

    def bump(k):
        blocked[k] = blocked.get(k, 0) + 1

    for n, today in enumerate(days):
        prev = cal[cal.get_loc(today) - 1]
        nxt = cal[cal.get_loc(today) + 1] if cal.get_loc(today) + 1 < len(cal) else None
        if n > 0 and today.weekday() < days[n - 1].weekday():
            week_start_eq = eq_prev
        # ---- entries at today's open from yesterday's signals (entry date inside the window) ----
        if today <= end:
            for t, sig, kind in sigs.get(prev, []):
                if rng is not None:
                    kind = "call" if rng.random() < 0.5 else "put"
                if any(p["ticker"] == t for p in open_pos):
                    bump("ticker already open")
                    continue
                pos, why = choose_contract(ind, E, t, prev, today, kind, cap=cap)
                if pos is None:
                    for w in why:
                        bump(w)
                    continue
                prem = pos["ask"] * 100
                if gate:
                    dd = (peak - eq_prev) / peak
                    if killed is None and dd >= P["risk"]["drawdown_kill_pct"]:
                        killed = today
                    state = dict(open_swing=len(open_pos), open_day=0, day_trades_today=0,
                                 open_premium=sum(p["ask"] * 100 for p in open_pos),
                                 same_sector_dir=sum(1 for p in open_pos if SECTOR[p["ticker"]] == SECTOR[t]
                                                     and p["kind"] == kind),
                                 beta_delta_usd=sum(p["bd"] for p in open_pos), pnl_today=0.0,
                                 pnl_week=eq_prev - week_start_eq, drawdown_pct=(dd if killed is None else 1.0),
                                 day_loss_streak_prev_session=0)
                    bd = pos["delta"] * pos["S_entry"] * 100 * pos["beta"]
                    ok, why = R.risk_gate(state, dict(book="swing", premium_usd=prem, beta_delta_usd=bd))
                    if not ok:
                        for w in why:
                            bump("risk: " + w)
                        continue
                else:
                    bd = 0.0
                pos.update(sig=sig, signal_date=prev, entry_date=today, bd=bd)
                open_pos.append(pos)
        # ---- exits at today's close ----
        still = []
        for p in open_pos:
            bid = mark(ind, p, today)
            held = cal.get_loc(today) - cal.get_loc(p["entry_date"])
            reason = R.exit_check("swing", p["ask"], bid, held, dte=(p["expiry"] - today).days,
                                  earnings_next_session=earnings_next_session(E, p["ticker"], today, nxt),
                                  past_planned_exit=today >= p["planned_exit"])
            p["last_bid"] = bid
            if reason:
                pnl = R.net_pnl(p["ask"], bid)
                realized += pnl
                closed.append({**p, "exit_date": today, "exit_bid": round(bid, 4), "exit_reason": reason,
                               "held": held, "pnl_usd": pnl, "pnl_pct": round(bid / p["ask"] - 1, 4)})
            else:
                still.append(p)
        open_pos = still
        unreal = sum(R.net_pnl(p["ask"], p["last_bid"]) for p in open_pos)
        eq = P["book_usd"] + realized + unreal
        peak = max(peak, eq)
        equity_curve.append((today, eq))
        eq_prev = eq
        if today > end and not open_pos:
            break
    still_open = [{**p, "marked_bid": round(p["last_bid"], 4),
                   "marked_pnl": R.net_pnl(p["ask"], p["last_bid"])} for p in open_pos]
    return closed, still_open, blocked, equity_curve, killed


def stats(closed):
    if not closed:
        return dict(trades=0)
    pnl = np.array([c["pnl_usd"] for c in closed])
    w, l = pnl[pnl > 0], pnl[pnl <= 0]
    return dict(trades=len(pnl), win_rate=round(len(w) / len(pnl), 3),
                avg_win=round(w.mean(), 2) if len(w) else None, avg_loss=round(l.mean(), 2) if len(l) else None,
                expectancy=round(pnl.mean(), 2), total=round(pnl.sum(), 2),
                avg_prob_profit=round(float(np.mean([c["prob_profit"] for c in closed])), 3))


def max_dd(curve):
    eq = np.array([e for _, e in curve])
    if not len(eq):
        return 0, 0
    pk = np.maximum.accumulate(np.maximum(eq, P["book_usd"]))
    dd = pk - eq
    i = int(dd.argmax())
    return round(float(dd[i]), 2), round(float(dd[i] / pk[i]), 4)


def main(which):
    window = P["validation"]["development" if which == "dev" else "holdout"]
    ind, spy, E = load()
    start, end = map(pd.Timestamp, window)
    cal = spy.index
    sig_days = [d for d in cal if start - timedelta(days=7) <= d <= end]
    sigs, sstats = all_signals(ind, spy, sig_days)
    # keep only signals whose entry session is inside the window
    nxt = {cal[i]: cal[i + 1] for i in range(len(cal) - 1)}
    sigs = {d: v for d, v in sigs.items() if d in nxt and start <= nxt[d] <= end}

    closed, still, blocked, curve, killed = simulate(ind, spy, E, sigs, window)
    res = dict(window=window, model_note="modeled option prices, not fills", signals=dict(
        single_signal_events=sum(len(v) for v in sigs.values()),
        by_signal={k: sum(1 for v in sigs.values() for x in v if f"{x[1]} {x[2]}" == k)
                   for k in ("S1 call", "S1 put", "S2 call", "S2 put")},
        multiple_signal_days=sstats["multiple"], guard_blocks=sstats["blocked"]),
        portfolio=stats(closed), blocked=blocked, kill_switch=str(killed.date()) if killed else None,
        max_drawdown_usd=max_dd(curve)[0], max_drawdown_pct=max_dd(curve)[1],
        open_at_data_end=[dict(ticker=p["ticker"], kind=p["kind"], entry=str(p["entry_date"].date()),
                               ask=p["ask"], marked_bid=p["marked_bid"], marked_pnl=p["marked_pnl"])
                          for p in still])
    res["by_signal"] = {k: stats([c for c in closed if f"{c['sig']} {c['kind']}" == k])
                        for k in ("S1 call", "S1 put", "S2 call", "S2 put")}
    res["by_ticker"] = {t: stats([c for c in closed if c["ticker"] == t])
                        for t in sorted({c["ticker"] for c in closed})}
    res["by_exit"] = {r: stats([c for c in closed if c["exit_reason"] == r])
                      for r in sorted({c["exit_reason"] for c in closed})}
    # SPY buy-and-hold, $10,000 from the first open in the window to the last close in the window
    sp = ind["SPY"].loc[start:end]
    res["spy_buy_hold"] = dict(ret_pct=round(sp["Close"].iloc[-1] / sp["Open"].iloc[0] - 1, 4),
                               usd_on_book=round(P["book_usd"] * (sp["Close"].iloc[-1] / sp["Open"].iloc[0] - 1), 2),
                               note="price return, dividends excluded")
    # signal level: every qualifying signal simulated alone (no portfolio limits)
    lvl, _, _, _, _ = simulate(ind, spy, E, sigs, window, gate=False)
    res["signal_level_no_portfolio_limits"] = stats(lvl)
    # random direction baseline, same signal dates and tickers, same contract, risk and exit rules
    N = 200
    rnd = []
    for seed in range(N):
        c, _, _, _, _ = simulate(ind, spy, E, sigs, window, rng=np.random.default_rng(seed))
        s = stats(c)
        rnd.append((s.get("expectancy", np.nan), s.get("total", 0.0), s["trades"]))
    ex = np.array([r[0] for r in rnd], dtype=float)
    tot = np.array([r[1] for r in rnd], dtype=float)
    me = res["portfolio"].get("expectancy", np.nan)
    res["random_baseline"] = dict(
        seeds=N, mean_expectancy=round(float(np.nanmean(ex)), 2), median_expectancy=round(float(np.nanmedian(ex)), 2),
        p5_p95_expectancy=[round(float(np.nanpercentile(ex, 5)), 2), round(float(np.nanpercentile(ex, 95)), 2)],
        mean_total=round(float(tot.mean()), 2), mean_trades=round(float(np.mean([r[2] for r in rnd])), 1),
        strategy_expectancy_percentile=(round(float(np.nanmean(ex < me)), 3) if not np.isnan(me) else None))
    # diagnostic only, NOT the gate: the same signals with the $350 premium cap lifted
    diag, _, _, _, _ = simulate(ind, spy, E, sigs, window, cap=False, gate=False)
    res["diagnostic_no_premium_cap_signal_level"] = stats(diag)
    res["diagnostic_no_premium_cap_by_signal"] = {
        k: stats([c for c in diag if f"{c['sig']} {c['kind']}" == k]) for k in ("S1 call", "S1 put", "S2 call", "S2 put")}
    g = res["portfolio"]
    res["gate"] = dict(expectancy_positive=bool(g.get("expectancy", -1) > 0),
                       min_trades=bool(g["trades"] >= P["validation"]["min_trades_per_book"]),
                       beats_random=bool(g.get("expectancy", -1e9) > res["random_baseline"]["mean_expectancy"]))
    res["gate"]["pass"] = all(res["gate"].values())

    cols = ["ticker", "sig", "kind", "signal_date", "entry_date", "K", "expiry", "dte", "iv", "delta", "ask",
            "prob_profit", "planned_exit", "exit_date", "exit_reason", "held", "exit_bid", "pnl_usd", "pnl_pct"]
    pd.DataFrame(closed, columns=cols).to_csv(os.path.join(DATA, f"backtest_v2_trades_{which}.csv"), index=False)
    pd.DataFrame(curve, columns=["date", "equity"]).to_csv(os.path.join(DATA, f"backtest_v2_equity_{which}.csv"), index=False)
    pd.DataFrame(diag, columns=cols).to_csv(os.path.join(DATA, f"backtest_v2_diag_nocap_{which}.csv"), index=False)
    json.dump(res, open(os.path.join(DATA, f"backtest_v2_summary_{which}.json"), "w"), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dev")
