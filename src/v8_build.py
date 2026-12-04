"""V8 research dataset: every trendline setup (Tori line detection) on every symbol / timeframe,
with bar features and the net R outcome of many stop / exit variants.

Research only -- final numbers come from v8_portfolio.py (sequential, one position per symbol,
shared equity, mark-to-market drawdown).

Usage: python v8_build.py <out.parquet>
"""
import sys
import numpy as np
import pandas as pd
from numba import njit
from multiprocessing import Pool
from backtest import load, SPECS, COMM_RATE, cost_arrays, DEFAULT
from engine import atr_wilder, find_pivots
from signals import gen_signals
from features import bar_features, ema

SYMS = ["xauusd", "xptusd", "ethusd", "eurusd", "gbpusd", "usdjpy", "usdchf", "usdcad", "audusd", "nzdusd",
        "eurgbp", "gbpjpy", "gbpchf", "chfjpy", "euraud", "eurnzd"]
TFS = ["1H", "4H", "1D"]

# name: (tp1_r, frac, tp2_r, be_after_tp1, trail_atr, trail_always, max_bars)
EXITS = {
    "tp1": (1.0, 1.0, 0, False, 0, False, 10**6),
    "tp1.5": (1.5, 1.0, 0, False, 0, False, 10**6),
    "tp2": (2.0, 1.0, 0, False, 0, False, 10**6),
    "tp3": (3.0, 1.0, 0, False, 0, False, 10**6),
    "p1_3": (1.0, 0.5, 3.0, True, 0, False, 10**6),
    "p1_5": (1.0, 0.5, 5.0, True, 0, False, 10**6),
    "p1_tr3": (1.0, 0.5, 0, True, 3.0, False, 10**6),
    "p1_tr4": (1.0, 0.5, 0, True, 4.0, False, 10**6),
    "p0.7_tr3": (0.7, 0.5, 0, True, 3.0, False, 10**6),
    "p1.5_tr3": (1.5, 0.5, 0, True, 3.0, False, 10**6),
    "p1q_tr3": (1.0, 0.33, 0, True, 3.0, False, 10**6),
    "p2_tr4": (2.0, 0.5, 0, True, 4.0, False, 10**6),
    "tr3": (0, 0, 0, False, 3.0, True, 10**6),
    "tr5": (0, 0, 0, False, 5.0, True, 10**6),
    "p1_tr3_nobe": (1.0, 0.5, 0, False, 3.0, False, 10**6),
}
STOPS = {"swing": None, "atr1.5": 1.5, "atr2": 2.0, "atr3": 3.0}


@njit(cache=True)
def label(o, h, l, c, atr, spr, slp, sig_bar, sig_dir, sig_sl, tp1_r, frac, tp2_r, be_after,
          trail_atr, trail_always, max_bars):
    """Net-of-spread/slippage R of each setup, entry at the next open. Stop is checked before targets
    inside a bar (conservative). Returns R, bars held, exit bar, max adverse excursion (R)."""
    m = len(sig_bar)
    out = np.full(m, np.nan)
    hold = np.zeros(m, np.int64)
    xbar = np.full(m, -1, np.int64)
    mae = np.zeros(m)
    n = len(c)
    for i in range(m):
        s = sig_bar[i]
        d = sig_dir[i]
        t0 = s + 1
        if t0 >= n:
            continue
        if d == 1:
            ep = o[t0] + spr[t0] + slp[t0]
            dist = ep - sig_sl[i]
        else:
            ep = o[t0] - slp[t0]
            dist = sig_sl[i] - ep
        if dist <= 0:
            continue
        sl = sig_sl[i]
        tp1 = ep + d * tp1_r * dist if tp1_r > 0 else 0.0
        tp2 = ep + d * tp2_r * dist if tp2_r > 0 else 0.0
        rem = 1.0
        realized = 0.0
        pend = False
        done = False
        ext = c[s]
        worst = 0.0
        t = t0
        while t < n:
            if pend:
                xp = o[t] - slp[t] if d == 1 else o[t] + spr[t] + slp[t]
                realized += rem * d * (xp - ep) / dist
                done = True
                break
            # adverse excursion
            if d == 1:
                a = (l[t] - ep) / dist
            else:
                a = (ep - h[t] - spr[t]) / dist
            if a < worst:
                worst = a
            # stop first
            if d == 1 and l[t] <= sl:
                xp = min(o[t], sl) - slp[t]
                realized += rem * (xp - ep) / dist
                done = True
                break
            if d == -1 and h[t] + spr[t] >= sl:
                xp = max(o[t] + spr[t], sl) + slp[t]
                realized += rem * (ep - xp) / dist
                done = True
                break
            if tp1 > 0 and rem == 1.0:
                if (d == 1 and h[t] >= tp1) or (d == -1 and l[t] + spr[t] <= tp1):
                    realized += frac * tp1_r
                    rem = 1.0 - frac
                    if be_after:
                        sl = ep
                    if rem <= 1e-9:
                        done = True
                        break
            if rem < 1.0 and tp2 > 0:
                if (d == 1 and h[t] >= tp2) or (d == -1 and l[t] + spr[t] <= tp2):
                    realized += rem * tp2_r
                    done = True
                    break
            if trail_atr > 0 and (rem < 1.0 or trail_always):
                if d == 1:
                    if c[t] > ext:
                        ext = c[t]
                    if c[t] < ext - trail_atr * atr[t]:
                        pend = True
                else:
                    if c[t] < ext:
                        ext = c[t]
                    if c[t] > ext + trail_atr * atr[t]:
                        pend = True
            elif d == 1 and c[t] > ext:
                ext = c[t]
            elif d == -1 and c[t] < ext:
                ext = c[t]
            if t - t0 >= max_bars:
                xp = c[t] - slp[t] if d == 1 else c[t] + spr[t] + slp[t]
                realized += rem * d * (xp - ep) / dist
                done = True
                break
            t += 1
        if done:
            out[i] = realized
            hold[i] = t - t0
            xbar[i] = t
            mae[i] = worst
    return out, hold, xbar, mae


def one(a):
    sym, tf, mode, piv = a
    df = load(sym, tf)
    p = dict(DEFAULT)
    p.update(mode=mode, piv_l=piv, piv_r=piv)
    o, h, l, c = (df[k].values.astype(np.float64) for k in ("open", "high", "low", "close"))
    atr = atr_wilder(h, l, c, 14)
    pl = find_pivots(l, piv, piv)
    ph = find_pivots(-h, piv, piv)
    spr, slp = cost_arrays(sym, df)
    s = gen_signals(o, h, l, c, atr, pl, ph, piv, mode, p["wait"], p["tol"], p["min_touch"], p["K"],
                    p["min_span"], 0.0, p["sl_buf"], True, float(np.median(spr)), 210, len(c), 3)
    bar, d, sl, brk, tch, span, slope = s[:7]
    ok = bar + 1 < len(c)
    bar, d, sl, brk, tch, span, slope = bar[ok], d[ok], sl[ok], brk[ok], tch[ok], span[ok], slope[ok]
    F = bar_features(sym, tf)
    # extra: daily EMA trend for every TF, weekly for 1D
    from features import htf_map
    def tr(hd):
        cc = hd["close"].values
        e50 = ema(cc, 50); e200 = ema(cc, 200)
        return np.sign(cc - e50) + np.sign(e50 - e200)
    def tr20(hd):
        cc = hd["close"].values
        e20 = ema(cc, 20); e50 = ema(cc, 50)
        return np.sign(cc - e20) + np.sign(e20 - e50)
    F["d_trend"] = htf_map(sym, tf, "1D", tr)
    F["w_trend"] = htf_map(sym, tf, "1W", tr)
    F["d_trend_fast"] = htf_map(sym, tf, "1D", tr20)
    F = F.iloc[bar].reset_index(drop=True)
    X = pd.DataFrame(dict(sym=sym, tf=tf, mode=mode, piv=piv, bar=bar, dir=d, touches=tch, span=span,
                          wait=bar - brk, time=df.index[bar], exit_time_dummy=0))
    X = pd.concat([X, F], axis=1)
    X["al_d"] = np.sign(X.d_trend) * X.dir * (X.d_trend.abs() >= 2)
    X["al_w"] = np.sign(X.w_trend) * X.dir * (X.w_trend.abs() >= 2)
    X["al_df"] = np.sign(X.d_trend_fast) * X.dir * (X.d_trend_fast.abs() >= 2)
    X["al_ltf"] = X.e50_vs_e200 * X.dir
    X["al_mom"] = X.mom20 * X.dir
    cols = {}
    for sn, k in STOPS.items():
        if k is None:
            slv = sl
        else:
            slv = np.where(d == 1, c[bar] - k * atr[bar], c[bar] + spr[bar] + k * atr[bar])
        ep = np.where(d == 1, o[bar + 1] + spr[bar + 1], o[bar + 1])
        dist = np.abs(ep - slv)
        cols[f"stopatr_{sn}"] = (dist / atr[bar]).astype(np.float32)
        comm = 2 * COMM_RATE * ep / dist
        for en, (a1, fr, a2, be, trl, ta, mb) in EXITS.items():
            r, hold, xb, mae = label(o, h, l, c, atr, spr, slp, bar, d, slv, a1, fr, a2, be, trl, ta, mb)
            cols[f"R|{sn}|{en}"] = (r - comm).astype(np.float32)
            cols[f"X|{sn}|{en}"] = xb.astype(np.int32)
        cols[f"MAE|{sn}"] = mae.astype(np.float32)  # MAE for last exit (stop-bounded anyway)
    return pd.concat([X, pd.DataFrame(cols)], axis=1)


if __name__ == "__main__":
    out = sys.argv[1]
    jobs = []
    for tf in TFS:
        for m in (0, 1):
            for piv in ((5, 3) if tf != "1H" else (5,)):
                for s in SYMS:
                    jobs.append((s, tf, m, piv))
    with Pool(6) as pool:
        parts = pool.map(one, jobs, chunksize=1)
    D = pd.concat(parts, ignore_index=True)
    D.to_parquet(out)
    print(D.groupby(["tf", "mode", "piv"]).size())
