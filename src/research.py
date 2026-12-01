"""Build a signal-level dataset (features + R outcomes under several exit schemes)."""
import sys, numpy as np, pandas as pd
from backtest import load, _arrays, SPECS, COMM_RATE, DEFAULT
from signals import gen_signals, label
from features import bar_features

EXITS = {  # name: (tp_r, be_r, use_safety, time_exit)
    "safety": (0, 0, True, 0), "tp1": (1, 0, False, 0), "tp1.5": (1.5, 0, False, 0), "tp2": (2, 0, False, 0),
    "tp3": (3, 0, False, 0), "tp2_sf": (2, 0, True, 0), "tp1.5_sf": (1.5, 0, True, 0), "tp2_be1": (2, 1, False, 0),
}


def dataset(sym, tf, p):
    q = dict(DEFAULT); q.update(p)
    df = load(sym, tf)
    o, h, l, c, atr, pl, ph = _arrays(df, q)
    sp = SPECS[sym]
    sig = gen_signals(o, h, l, c, atr, pl, ph, q["piv_r"], q["mode"], q["wait"], q["tol"], q["min_touch"], q["K"],
                      q["min_span"], q["brk_atr"], q["sl_buf"], q["need_confirm_candle"], sp["spread"], 300, len(c),
                      q["safety_gap"])
    bar, d, sl, brk, tch, span, slope, sfok, sfia, sfy0, sfsl, sfib = sig
    X = pd.DataFrame(dict(bar=bar, dir=d, sl=sl, touches=tch, span=span, wait=bar - brk))
    X["time"] = df.index[bar]
    X["stop_atr"] = np.abs(c[bar] - sl) / atr[bar]
    X["slope_atr"] = slope / atr[bar]
    X["sf_ok"] = sfok
    X["sf_slope_atr"] = sfsl / atr[bar]
    ep = np.where(d == 1, o[np.minimum(bar + 1, len(o) - 1)] + sp["spread"], o[np.minimum(bar + 1, len(o) - 1)])
    dist = np.abs(ep - sl)
    comm_R = 2 * COMM_RATE * ep / np.where(dist > 0, dist, np.nan)
    for name, (tp, be, us, te) in EXITS.items():
        r, hold = label(o, h, l, c, bar, d, sl, sp["spread"], sp["slip"], tp, be, us, sfok, sfia, sfy0, sfsl, 5000, te)
        X["R_" + name] = r - comm_R
        X["H_" + name] = hold
    F = bar_features(sym, tf).iloc[bar].reset_index(drop=True)
    X = pd.concat([X, F], axis=1)
    for col in [c_ for c_ in F.columns if c_.startswith("htf_") and c_.endswith("_ema")] + ["c_vs_e200", "e50_vs_e200"]:
        X["al_" + col] = np.sign(X[col]) * X["dir"]  # +1 aligned with trend
    for col in [c_ for c_ in F.columns if c_.startswith("tl_") or c_.endswith("e50slope")]:
        X["al_" + col] = X[col] * X["dir"]
    X["al_mom20"] = X["mom20"] * X["dir"]
    X["sym"] = sym; X["tf"] = tf
    return X


if __name__ == "__main__":
    import json
    p = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
    out = sys.argv[2] if len(sys.argv) > 2 else "sig.parquet"
    parts = [dataset(s, tf, p) for tf in ["1H", "4H"] for s in ["xauusd", "eurusd", "gbpjpy", "usdchf"]]
    D = pd.concat(parts, ignore_index=True)
    D.to_parquet(out)
    print(D.groupby(["tf", "sym"]).size())
