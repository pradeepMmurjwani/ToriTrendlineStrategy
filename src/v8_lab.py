"""V8 lab: fast generation of trendline setups with configurable line rules, plus light features
and outcome labelling. Research only."""
import numpy as np
import pandas as pd
from backtest import load, cost_arrays, COMM_RATE, TF_HOURS
from engine import atr_wilder, find_pivots
from signals import gen_signals
from features import ema, adx, htf_map
from v8_build import label

_feat = {}


def trend_score(hd, fast=50, slow=200):
    cc = hd["close"].values
    e1 = ema(cc, fast)
    e2 = ema(cc, slow)
    return np.sign(cc - e1) + np.sign(e1 - e2)


def bar_feats(sym, tf):
    k = (sym, tf)
    if k in _feat:
        return _feat[k]
    df = load(sym, tf)
    o, h, l, c = (df[x].values.astype(np.float64) for x in ("open", "high", "low", "close"))
    f = pd.DataFrame(index=df.index)
    f["ltf"] = np.sign(ema(c, 50) - ema(c, 200))
    f["adx"] = adx(h, l, c)
    a = atr_wilder(h, l, c, 14)
    f["atr_rel"] = a / pd.Series(a).rolling(500, min_periods=50).median().values
    f["d"] = htf_map(sym, tf, "1D", trend_score)
    f["d_fast"] = htf_map(sym, tf, "1D", lambda hd: trend_score(hd, 20, 50))
    f["w"] = htf_map(sym, tf, "1W", trend_score)
    f["d_adx"] = htf_map(sym, tf, "1D", lambda hd: adx(hd.high.values, hd.low.values, hd.close.values))
    f["hour"] = df.index.hour
    _feat[k] = f
    return f


def setups(sym, tf, piv=5, min_touch=3, tol=0.22, mode=0, wait=12, K=12, min_span=5, sl_buf=0.2):
    df = load(sym, tf)
    o, h, l, c = (df[x].values.astype(np.float64) for x in ("open", "high", "low", "close"))
    atr = atr_wilder(h, l, c, 14)
    pl = find_pivots(l, piv, piv)
    ph = find_pivots(-h, piv, piv)
    spr, slp = cost_arrays(sym, df)
    s = gen_signals(o, h, l, c, atr, pl, ph, piv, mode, wait, tol, min_touch, K, min_span, 0.0, sl_buf, True,
                    float(np.median(spr)), 210, len(c), 3)
    bar, d, sl, brk, tch, span, slope = s[:7]
    lia, ly0, llast = s[12], s[13], s[14]
    ok = bar + 1 < len(c)
    bar, d, sl, brk, tch, span = bar[ok], d[ok], sl[ok], brk[ok], tch[ok], span[ok]
    slope, lia, ly0, llast = slope[ok], lia[ok], ly0[ok], llast[ok]
    F = bar_feats(sym, tf).iloc[bar].reset_index(drop=True)
    X = pd.DataFrame(dict(sym=sym, tf=tf, bar=bar, dir=d, swing_sl=sl, touches=tch, span=span, wait=bar - brk,
                          time=df.index[bar], brk_bar=brk, line_ia=lia, line_y0=ly0, line_slope=slope,
                          line_last=llast))
    X = pd.concat([X, F], axis=1)
    for k in ("d", "w", "d_fast"):
        X["al_" + k] = (np.sign(X[k]) * X.dir * (X[k].abs() >= 2)).fillna(0)
    X["al_ltf"] = X.ltf * X.dir
    return X, (o, h, l, c, atr, spr, slp, df.index)


def outcome(X, arr, stop="atr2", tp1=1.0, frac=0.5, tp2=0.0, be=True, trail=3.0, trail_always=False,
            max_bars=10**6):
    o, h, l, c, atr, spr, slp, idx = arr
    bar = X.bar.values
    d = X.dir.values
    if stop == "swing":
        slv = X.swing_sl.values
    else:
        k = float(stop[3:])
        slv = np.where(d == 1, c[bar] - k * atr[bar], c[bar] + spr[bar] + k * atr[bar])
    r, hold, xb, mae = label(o, h, l, c, atr, spr, slp, bar, d, slv, tp1, frac, tp2, be, trail,
                             trail_always, max_bars)
    ep = np.where(d == 1, o[bar + 1] + spr[bar + 1], o[bar + 1])
    dist = np.abs(ep - slv)
    r = r - 2 * COMM_RATE * ep / dist
    out = X.copy()
    out["R"] = r
    out["exit_time"] = idx[np.clip(xb, 0, len(idx) - 1)]
    out["entry_time"] = idx[np.clip(bar + 1, 0, len(idx) - 1)]
    out["mae"] = mae
    return out


def sequential(T):
    """One position at a time per stream: drop setups that fire while the previous trade is open."""
    T = T.sort_values("entry_time")
    keep = []
    busy = None
    for i, (et, xt) in enumerate(zip(T.entry_time.values, T.exit_time.values)):
        if busy is None or et > busy:
            keep.append(i)
            busy = xt
    return T.iloc[keep]


def stats(r):
    r = pd.Series(r).dropna()
    n = len(r)
    if n == 0:
        return dict(n=0, wr=np.nan, pf=np.nan, er=np.nan)
    gp = r[r > 0].sum()
    gl = -r[r <= 0].sum()
    return dict(n=n, wr=round((r > 0).mean() * 100, 1), pf=round(min(gp / gl if gl > 0 else 99, 99), 2),
                er=round(r.mean(), 3))
