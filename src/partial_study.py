"""Research: exit schemes on filtered signals, IS (<2019) vs OOS (>=2019). R includes spread/slip/commission."""
import sys, json, itertools, numpy as np, pandas as pd
from backtest import load, _arrays, SPECS, COMM_RATE, DEFAULT
from signals import gen_signals, label_partial
from features import bar_features

pd.set_option("display.width", 250); pd.set_option("display.max_rows", 400)


def stats(r):
    r = r[~np.isnan(r)]
    w = r[r > 0].sum(); L = -r[r <= 0].sum()
    return dict(n=len(r), WR=round((r > 0).mean() * 100, 1) if len(r) else 0, PF=round(w / L, 2) if L > 0 else np.nan,
                ER=round(r.mean(), 3) if len(r) else 0)


def signals_for(sym, tf, p):
    q = dict(DEFAULT); q.update(p)
    df = load(sym, tf); o, h, l, c, atr, pl, ph = _arrays(df, q); sp = SPECS[sym]
    s = gen_signals(o, h, l, c, atr, pl, ph, q["piv_r"], q["mode"], q["wait"], q["tol"], q["min_touch"], q["K"],
                    q["min_span"], q["brk_atr"], q["sl_buf"], q["need_confirm_candle"], sp["spread"], 300, len(c),
                    q["safety_gap"])
    return df, (o, h, l, c, atr), s


FILTERS = {
    "none": lambda F, d, tf: np.ones(len(d), bool),
    "htf": lambda F, d, tf: np.sign(F["htf_1D_ema" if tf == "1H" else "htf_1W_ema"].values) * d == 1,
    "htf_strong": lambda F, d, tf: F["htf_1D_ema" if tf == "1H" else "htf_1W_ema"].values * d == 2,
    "htf_both": lambda F, d, tf: (np.sign(F["htf_4H_ema" if tf == "1H" else "htf_1D_ema"].values) * d == 1) &
                                 (np.sign(F["htf_1D_ema" if tf == "1H" else "htf_1W_ema"].values) * d == 1),
}

if __name__ == "__main__":
    p = json.loads(sys.argv[1]); filt = sys.argv[2]
    tfs = sys.argv[3].split(",") if len(sys.argv) > 3 else ["1H", "4H"]
    schemes = list(itertools.product([0.75, 1.0, 1.5], [0.5, 0.7, 1.0], [0, 3], [True, False], [0, 3.0]))
    schemes = [s for s in schemes if not (s[1] < 1 and not s[3] and s[2] == 0 and s[4] == 0)]
    schemes = [s for s in schemes if not (s[1] == 1.0 and (s[2] or s[4] or not s[3]))] + []
    rows = []
    for tf in tfs:
        for sym in ["xauusd", "eurusd", "gbpjpy", "usdchf"]:
            df, (o, h, l, c, atr), s = signals_for(sym, tf, p)
            bar, d, sl, brk, tch, span, slope, sfok, sfia, sfy0, sfsl, sfib = s
            F = bar_features(sym, tf).iloc[bar]
            m = FILTERS[filt](F, d, tf)
            bar, d, sl, sfok, sfia, sfy0, sfsl = bar[m], d[m], sl[m], sfok[m], sfia[m], sfy0[m], sfsl[m]
            sp = SPECS[sym]
            ep = np.where(d == 1, o[bar + 1] + sp["spread"], o[bar + 1]); comm = 2 * COMM_RATE * ep / np.abs(ep - sl)
            is_ = df.index[bar] < pd.Timestamp("2019-01-01", tz="UTC")
            years_is = 14.0; years_oos = 7.83
            for (tp1, frac, tp2, us, trail) in schemes:
                r, _ = label_partial(o, h, l, c, bar, d, sl, sp["spread"], sp["slip"], tp1, frac, tp2, us,
                                     sfok, sfia, sfy0, sfsl, True, trail, atr, 5000)
                r = r - comm
                a = stats(r[is_]); b = stats(r[~is_])
                rows.append(dict(tf=tf, sym=sym, tp1=tp1, frac=frac, tp2=tp2, safety=us, trail=trail,
                                 n_is=a["n"], tpm_is=round(a["n"] / (years_is * 12), 2), WR_is=a["WR"], PF_is=a["PF"],
                                 ER_is=a["ER"], WR_oos=b["WR"], PF_oos=b["PF"], ER_oos=b["ER"],
                                 tpm_oos=round(b["n"] / (years_oos * 12), 2)))
    R = pd.DataFrame(rows)
    R.to_csv(f"partial_{filt}.csv", index=False)
    agg = R.groupby(["tf", "tp1", "frac", "tp2", "safety", "trail"]).agg(
        WR_is=("WR_is", "mean"), PF_is=("PF_is", "mean"), PFmin_is=("PF_is", "min"), ER_is=("ER_is", "mean"),
        tpm=("tpm_is", "sum"), WR_oos=("WR_oos", "mean"), PF_oos=("PF_oos", "mean"), PFmin_oos=("PF_oos", "min"),
        ER_oos=("ER_oos", "mean")).reset_index()
    print(agg.sort_values("PF_is", ascending=False).groupby("tf").head(12).to_string())
