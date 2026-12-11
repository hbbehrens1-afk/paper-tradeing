"""Rulebook v2 as code: one implementation shared by the Phase 3 backtest and, after
cutover, the live screeners. Every threshold comes from rules/rules_v2.json; no number
that is a rule lives in this file. Pure functions: no network, no file writes, no trade
logging. See rules/RULEBOOK.md for the rules in words.
"""
import json, math, os
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
P = json.load(open(os.path.join(HERE, "rules_v2.json")))


# ---------- indicators (daily bars: Open High Low Close Volume, oldest first) ----------
def _wilder(s, n):
    return s.ewm(alpha=1.0 / n, adjust=False).mean()


def add_indicators(df):
    d = df.copy()
    c, h, l = d["Close"], d["High"], d["Low"]
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    d["tr"] = tr
    d["atr14"] = _wilder(tr, 14)
    d["atr_pct"] = d["atr14"] / c
    d["sma20"] = c.rolling(20).mean()
    d["sma50"] = c.rolling(50).mean()
    ch = c.diff()
    rs = _wilder(ch.clip(lower=0), 14) / _wilder((-ch).clip(lower=0), 14)
    d["rsi14"] = 100 - 100 / (1 + rs)
    up, dn = h.diff(), -l.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    atr = _wilder(tr, 14)
    pdi = 100 * _wilder(pd.Series(pdm, index=d.index), 14) / atr
    mdi = 100 * _wilder(pd.Series(mdm, index=d.index), 14) / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi)
    d["adx14"] = _wilder(dx, 14)
    d["bw"] = 4 * c.rolling(20).std() / d["sma20"]
    lb = P["swing"]["s2"]["bw_lookback"]
    d["bw_pctile"] = d["bw"].rolling(lb).apply(lambda w: (w <= w[-1]).mean(), raw=True)
    n = P["swing"]["s2"]["breakout_lookback"]
    d["hc20_prior"] = c.shift(1).rolling(n).max()
    d["lc20_prior"] = c.shift(1).rolling(n).min()
    d["vol20"] = d["Volume"].rolling(20).mean()
    d["dollar_vol20"] = (c * d["Volume"]).rolling(20).mean()
    d["rv20"] = np.log(c / pc).rolling(20).std() * math.sqrt(252)
    d["ret1"] = c / pc - 1
    d["ret20"] = c / c.shift(20) - 1
    return d


# ---------- swing signals ----------
def swing_signals(d, i, spy):
    """Signals on completed bar i of indicator frame d (from add_indicators).
    spy: indicator frame for SPY, aligned by date. Returns [(signal, kind)], [reasons blocked]."""
    S, r = P["swing"], d.iloc[i]
    if i < 130 or any(pd.isna(r[k]) for k in ("sma50", "atr14", "adx14", "bw_pctile", "rsi14")):
        return [], ["not enough history"]
    if r["Close"] < S["min_price"] or r["dollar_vol20"] < S["min_dollar_volume"]:
        return [], ["price/dollar volume below universe floor"]
    prev, atr = d.iloc[i - 1], r["atr14"]
    out = []
    s1 = S["s1"]
    slope = r["sma50"] - d["sma50"].iloc[i - s1["sma50_slope_lag"]]
    win = d.iloc[i - s1["pullback_lookback"] + 1: i + 1]
    if (r["Close"] > r["sma50"] and slope > 0 and r["adx14"] >= s1["adx_min"]
            and win["Low"].min() <= r["sma20"] + s1["pullback_atr"] * atr
            and r["Close"] > prev["High"] and s1["rsi_call"][0] <= r["rsi14"] <= s1["rsi_call"][1]):
        out.append(("S1", "call"))
    if (r["Close"] < r["sma50"] and slope < 0 and r["adx14"] >= s1["adx_min"]
            and win["High"].max() >= r["sma20"] - s1["pullback_atr"] * atr
            and r["Close"] < prev["Low"] and s1["rsi_put"][0] <= r["rsi14"] <= s1["rsi_put"][1]):
        out.append(("S1", "put"))
    s2 = S["s2"]
    squeeze = d["bw_pctile"].iloc[i - 1] <= s2["bw_pct_max"]
    vol_ok = r["Volume"] >= s2["vol_mult"] * r["vol20"]
    if squeeze and vol_ok and r["Close"] > r["hc20_prior"] and r["Close"] > r["sma50"]:
        out.append(("S2", "call"))
    if squeeze and vol_ok and r["Close"] < r["lc20_prior"] and r["Close"] < r["sma50"]:
        out.append(("S2", "put"))
    blocked, kept = [], []
    g = S["guards"]
    date = d.index[i]
    sp = spy.loc[:date].iloc[-1] if spy is not None else None
    for sig, kind in out:
        sgn = 1 if kind == "call" else -1
        why = []
        if abs(r["ret1"]) > g["shock_atr"] * r["atr_pct"]:
            why.append("shock day")
        if sgn * (r["Close"] - d["Close"].iloc[i - 10]) > g["extension_10d_atr"] * atr:
            why.append("10-day move over-extended")
        if sgn * (r["Close"] - r["sma20"]) > g["extension_sma20_atr"] * atr:
            why.append("too far beyond SMA20")
        if sp is not None:
            spy_up = sp["Close"] > sp["sma50"]
            if kind == "call" and not spy_up:
                why.append("regime: SPY below SMA50")
            if kind == "put" and spy_up and not (r["ret20"] - sp["ret20"]) * 100 <= -g["rs_vs_spy_pts"]:
                why.append("regime: SPY above SMA50 and stock not lagging")
        if why:
            blocked.append(f"{sig} {kind}: " + ", ".join(why))
        else:
            kept.append((sig, kind))
    return kept, blocked


# ---------- contract filters ----------
def swing_hold_days(dte):
    """v2.1: planned hold in calendar days = floor(DTE / dte_to_hold); the trading-day cap
    (exits.max_hold_days) is applied by exit_check."""
    return int(dte // P["swing"]["contract"]["dte_to_hold"])


def swing_contract_ok(c):
    """c: dict with dte (choose the latest Friday expiry with DTE <= 42), delta, oi, volume, spread_pct, iv, rv20, iv_rank (or None),
    theta_per_day (positive $ per share), ask, prob_profit, earnings_in_hold (bool or None)."""
    k, f = P["swing"]["contract"], []
    hold = swing_hold_days(c["dte"])
    if not (k["dte"][0] <= c["dte"] <= k["dte"][1]) or hold < 1 or c["dte"] < k["dte_to_hold"] * hold:
        f.append("DTE")
    if not (k["delta"][0] <= abs(c["delta"]) <= k["delta"][1]):
        f.append("delta")
    if c["oi"] < k["min_oi"] or c["volume"] < k["min_volume"] or c["spread_pct"] > k["max_spread_pct"]:
        f.append("liquidity")
    if c.get("iv_rank") is not None:
        if c["iv_rank"] > k["iv_rank_max_index"]:
            f.append("IV rank")
    elif not c.get("rv20") or c["iv"] / c["rv20"] > k["iv_rv_max"]:
        f.append("IV/RV")
    if c["theta_per_day"] > k["theta_pct_max"] * c["ask"]:
        f.append("theta")
    if c["prob_profit"] < k["min_prob_profit"]:
        f.append("prob_profit")
    if c["ask"] * 100 > P["max_premium_usd"]:
        f.append("premium cap")
    if c.get("earnings_in_hold") is not False:
        f.append("earnings in hold or unknown")
    return not f, f


def day_contract_ok(c):
    k, f = P["day"]["contract"], []
    if not (k["dte"][0] <= c["dte"] <= k["dte"][1]):
        f.append("DTE")
    if not (k["delta"][0] <= abs(c["delta"]) <= k["delta"][1]):
        f.append("delta")
    if c["oi"] < k["min_oi"] or c["volume"] < k["min_volume"] or c["spread_pct"] > k["max_spread_pct"]:
        f.append("liquidity")
    if c["iv"] > k["iv_abs_max"] or not c.get("rv20") or c["iv"] / c["rv20"] > k["iv_rv_max"]:
        f.append("IV")
    if c["ask"] * 100 > P["max_premium_usd"]:
        f.append("premium cap")
    return not f, f


# ---------- day signal ----------
def day_signal(bars, prior, spy_bars, rel_vol, now):
    """bars/spy_bars: today's 5-min bars (tz America/New_York, Open High Low Close Volume) up to now.
    prior: the stock's last completed daily indicator row (close, sma20, atr_pct).
    rel_vol: cumulative volume since the open / 20-day average to the same time (caller computes).
    Returns ('call'|'put', details) or (None, reason)."""
    D = P["day"]
    t = now.strftime("%H:%M")
    if not (D["entry_window_et"][0] <= t <= D["entry_window_et"][1]):
        return None, "outside entry window"
    orb = bars.between_time("09:30", "09:55")
    if len(orb) < 6:
        return None, "opening range incomplete"
    hi, lo = orb["High"].max(), orb["Low"].min()
    after = bars[bars.index.strftime("%H:%M") >= D["opening_range_end_et"]]
    n = D["d1"]["confirm_bars"]
    if len(after) < n:
        return None, "no confirmation bars yet"
    last = after["Close"].iloc[-n:]
    vwap = lambda b: ((b["High"] + b["Low"] + b["Close"]) / 3 * b["Volume"]).sum() / b["Volume"].sum()
    px, v, sv = after["Close"].iloc[-1], vwap(bars), vwap(spy_bars)
    spy_px = spy_bars["Close"].iloc[-1]
    chg = px / prior["Close"] - 1
    if rel_vol < D["d1"]["rel_vol_min"]:
        return None, f"relative volume {rel_vol:.2f} < {D['d1']['rel_vol_min']}"
    stretch = D["d1"]["stretch_atr"] * prior["atr_pct"]
    if (last > hi).all() and px > v and spy_px > sv and prior["Close"] > prior["sma20"]:
        if chg > stretch:
            return None, "call: move from prior close over-stretched"
        return "call", dict(or_high=hi, vwap=v, chg=chg)
    if (last < lo).all() and px < v and spy_px < sv and prior["Close"] < prior["sma20"]:
        if -chg > stretch:
            return None, "put: move from prior close over-stretched"
        return "put", dict(or_low=lo, vwap=v, chg=chg)
    return None, "no breakout with trend"


# ---------- quote sanity (F5) ----------
def quote_ok(q, book):
    """q: dict with S_before, S_after, ask, bid, strike, kind, iv (from mid), rv20,
    index_vol (VIX-type level in %, or None), neighbor_ivs (list), last_trade_age_min, same_session (bool)."""
    Q, f = P["quote"], []
    if abs(q["S_after"] / q["S_before"] - 1) * 100 > Q["max_underlying_drift_pct"]:
        f.append("underlying moved during the chain fetch")
    S = q["S_after"]
    intrinsic = max(S - q["strike"], 0) if q["kind"] == "call" else max(q["strike"] - S, 0)
    if q["ask"] < intrinsic:
        f.append("ask below intrinsic")
    if not q.get("iv") or not (Q["iv_rv_band"][0] <= q["iv"] / q["rv20"] <= Q["iv_rv_band"][1]):
        f.append("IV vs realized out of band")
    if q.get("index_vol"):
        if not (Q["iv_index_band"][0] <= q["iv"] / (q["index_vol"] / 100) <= Q["iv_index_band"][1]):
            f.append("IV vs volatility index out of band")
    nb = [x for x in q.get("neighbor_ivs", []) if x and not math.isnan(x)]
    if len(nb) >= 2 and abs(q["iv"] / float(np.median(nb)) - 1) > Q["smile_tolerance"]:
        f.append("IV off the smile")
    if book == "day" and (q.get("last_trade_age_min") is None or q["last_trade_age_min"] > Q["max_last_trade_age_min_day"]):
        f.append("stale last trade")
    if book == "swing" and not q.get("same_session"):
        f.append("no trade this session")
    return not f, f


# ---------- exits ----------
def exit_check(book, entry, bid, held, dte=None, earnings_next_session=False, now_et=None, fomc=False,
               past_planned_exit=False):
    """held: trading days (swing) or minutes (day) since entry. Returns exit_reason or None.
    The fill is the bid passed in; the caller logs the rule level as well."""
    if book == "swing":
        X = P["swing"]["exits"]
        if bid >= entry * X["target_mult"]:
            return "target"
        if bid <= entry * X["stop_mult"]:
            return "stop"
        if earnings_next_session:
            return "event"
        if held >= X["max_hold_days"] or past_planned_exit or (dte is not None and dte <= X["min_dte"]):
            return "time"
        if held >= X["time_stop_days"] and bid < entry * X["time_stop_min_mult"]:
            return "time_stop"
        return None
    X = P["day"]["exits"]
    if bid >= entry * X["target_mult"]:
        return "target"
    if bid <= entry * X["stop_mult"]:
        return "stop"
    if held >= X["time_stop_min"] and bid < entry:
        return "time_stop"
    if now_et is not None:
        t = now_et.strftime("%H:%M")
        if t >= X["eod_et"] or (fomc and t >= P["day"]["fomc_flat_by_et"]):
            return "eod"
    return None


# ---------- costs ----------
def fees_usd(contracts=1, sides=2):
    return round(P["fees_per_contract_side"] * contracts * sides, 2)


def net_pnl(entry_ask, exit_bid, contracts=1):
    return round((exit_bid - entry_ask) * 100 * contracts - fees_usd(contracts), 2)


# ---------- sizing and circuit breakers ----------
def risk_gate(state, new):
    """state: open_swing, open_day, day_trades_today, open_premium, same_sector_dir (count for new's
    sector+direction), beta_delta_usd (book, before), pnl_today, pnl_week, drawdown_pct,
    day_loss_streak_prev_session. new: book, premium_usd, beta_delta_usd. Returns (ok, reasons)."""
    R, f = P["risk"], []
    if state["drawdown_pct"] >= R["drawdown_kill_pct"]:
        f.append("KILL SWITCH: drawdown")
    if state["pnl_today"] <= -R["daily_loss_halt_usd"]:
        f.append("daily loss halt")
    if state["pnl_week"] <= -R["weekly_loss_halt_usd"]:
        f.append("weekly loss halt")
    if new["premium_usd"] > P["max_premium_usd"]:
        f.append("premium cap")
    if state["open_premium"] + new["premium_usd"] > R["max_total_premium_usd"]:
        f.append("total premium cap")
    if state["same_sector_dir"] + 1 > R["max_same_sector_direction"]:
        f.append("sector/direction concentration")
    if abs(state["beta_delta_usd"] + new["beta_delta_usd"]) > R["max_abs_beta_delta_usd"]:
        f.append("net beta-weighted delta")
    if new["book"] == "swing" and state["open_swing"] + 1 > R["max_open_swing"]:
        f.append("max open swing")
    if new["book"] == "day":
        if state["open_day"] + 1 > R["max_open_day"]:
            f.append("max open day trades")
        if state["day_trades_today"] + 1 > R["max_day_trades_per_day"]:
            f.append("max day trades per day")
        if state["day_loss_streak_prev_session"] >= R["day_loss_streak_pause"]:
            f.append("day-book losing-streak pause")
    return not f, f
