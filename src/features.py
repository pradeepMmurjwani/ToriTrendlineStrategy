"""Bar-level features (no lookahead) used for research and as optional rule filters."""
import numpy as np
import pandas as pd
from backtest import load, TF_HOURS, breakout_bias, DEFAULT


def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().values


def adx(h, l, c, n=14):
    h, l, c = map(pd.Series, (h, l, c))
    up = h.diff(); dn = -l.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    ndm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    a = tr.ewm(alpha=1 / n, adjust=False).mean()
    pdi = 100 * pd.Series(pdm).ewm(alpha=1 / n, adjust=False).mean() / a
    ndi = 100 * pd.Series(ndm).ewm(alpha=1 / n, adjust=False).mean() / a
    dx = 100 * (pdi - ndi).abs() / (pdi + ndi).replace(0, np.nan)
    return dx.ewm(alpha=1 / n, adjust=False).mean().values


def htf_map(sym, tf, htf, values_fn):
    """Map a function of COMPLETED HTF bars onto LTF bars (value known at LTF bar close)."""
    df = load(sym, tf)
    hd = load(sym, htf)
    vals = values_fn(hd)
    close_t = hd.index + pd.Timedelta(hours=TF_HOURS[htf])
    ltf_close = df.index + pd.Timedelta(hours=TF_HOURS[tf])
    idx = close_t.searchsorted(ltf_close, side="right") - 1
    out = np.where(idx >= 0, np.asarray(vals)[np.clip(idx, 0, None)], np.nan)
    return out


def bar_features(sym, tf):
    df = load(sym, tf)
    o, h, l, c = (df[k].values for k in ("open", "high", "low", "close"))
    f = pd.DataFrame(index=df.index)
    f["ema50"] = ema(c, 50); f["ema200"] = ema(c, 200)
    f["adx"] = adx(h, l, c)
    tr = np.maximum(h - l, np.maximum(abs(h - np.r_[c[0], c[:-1]]), abs(l - np.r_[c[0], c[:-1]])))
    atr = pd.Series(tr).ewm(alpha=1 / 14, adjust=False).mean().values
    f["atr"] = atr
    f["atr_rel"] = atr / pd.Series(atr).rolling(500, min_periods=50).median().values
    f["mom20"] = (c - np.r_[np.full(20, np.nan), c[:-20]]) / atr
    f["c_vs_e200"] = np.sign(c - f["ema200"].values)
    f["e50_vs_e200"] = np.sign(f["ema50"].values - f["ema200"].values)
    f["hour"] = df.index.hour
    f["dow"] = df.index.dayofweek
    for htf in (["4H", "1D"] if tf == "1H" else ["1D", "1W"]):
        def trend(hd):
            cc = hd["close"].values
            e50 = ema(cc, 50); e200 = ema(cc, 200)
            return np.sign(cc - e50) + np.sign(e50 - e200)  # -2..2
        f[f"htf_{htf}_ema"] = htf_map(sym, tf, htf, trend)
        def slope(hd):
            e = ema(hd["close"].values, 50)
            return np.sign(e - np.r_[e[:5], e[:-5]])
        f[f"htf_{htf}_e50slope"] = htf_map(sym, tf, htf, slope)
        f[f"htf_{htf}_adx"] = htf_map(sym, tf, htf, lambda hd: adx(hd.high.values, hd.low.values, hd.close.values))
    # Tori-style top-down approximation: last HTF trendline breakout direction
    for htf in (["4H", "1D"] if tf == "1H" else ["1D", "1W"]):
        b = breakout_bias(sym, htf, DEFAULT)
        ltf_close = df.index + pd.Timedelta(hours=TF_HOURS[tf])
        idx = b.index.searchsorted(ltf_close, side="right") - 1
        f[f"tl_{htf}"] = np.where(idx >= 0, b.values[np.clip(idx, 0, None)], 0)
    return f
