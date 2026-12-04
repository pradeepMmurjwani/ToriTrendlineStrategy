"""Signal-level dataset with SL variants x exit schemes, then conjunction-filter search on IS, reported with OOS."""
import sys, json, itertools, numpy as np, pandas as pd
from backtest import SPECS, COMM_RATE
from signals import label_partial
from partial_study import signals_for, stats
from features import bar_features

pd.set_option("display.width", 260); pd.set_option("display.max_rows", 400); pd.set_option("display.max_colwidth", 120)

SL_VARIANTS = {"swing": None, "retest0.5": 0.5, "retest1": 1.0}
EXITS = {  # tp1, frac, tp2, safety, trail
    "p1_3": (1.0, 0.5, 3, False, 0), "p1_sf": (1.0, 0.5, 0, True, 0), "p1.5_3": (1.5, 0.5, 3, False, 0),
    "tp1.5": (1.5, 1.0, 0, False, 0), "tp2": (2.0, 1.0, 0, False, 0), "p1_tr3": (1.0, 0.5, 0, False, 3.0),
    "p0.75_3": (0.75, 0.5, 3, False, 0),
}


def build(p, tfs):
    out = []
    for tf in tfs:
        for sym in ["xauusd", "eurusd", "gbpjpy", "usdchf"]:
            df, (o, h, l, c, atr), s = signals_for(sym, tf, p)
            bar, d, sl, brk, tch, span, slope, sfok, sfia, sfy0, sfsl, sfib = s
            F = bar_features(sym, tf).iloc[bar].reset_index(drop=True)
            X = pd.DataFrame(dict(sym=sym, tf=tf, bar=bar, dir=d, touches=tch, span=span, time=df.index[bar]))
            X = pd.concat([X, F], axis=1)
            sp = SPECS[sym]
            for vname, k in SL_VARIANTS.items():
                if k is None:
                    slv = sl
                else:
                    slv = np.where(d == 1, l[bar] - k * atr[bar], h[bar] + sp["spread"] + k * atr[bar])
                ep = np.where(d == 1, o[bar + 1] + sp["spread"], o[bar + 1])
                dist = np.abs(ep - slv)
                X[f"stopatr_{vname}"] = dist / atr[bar]
                comm = 2 * COMM_RATE * ep / dist
                for ename, (tp1, frac, tp2, us, trail) in EXITS.items():
                    r, hold = label_partial(o, h, l, c, bar, d, slv, sp["spread"], sp["slip"], tp1, frac, tp2, us,
                                            sfok, sfia, sfy0, sfsl, True, trail, atr, 5000)
                    X[f"R_{vname}_{ename}"] = r - comm
                    X[f"H_{vname}_{ename}"] = hold
            hk = ("htf_4H_ema", "htf_1D_ema") if tf == "1H" else ("htf_1D_ema", "htf_1W_ema")
            X["al_mid"] = np.sign(X[hk[0]]) * X.dir
            X["al_top"] = np.sign(X[hk[1]]) * X.dir
            X["al_top_strong"] = (X[hk[1]] * X.dir == 2)
            X["al_ltf"] = X.e50_vs_e200 * X.dir
            sk = "htf_1D_e50slope" if tf == "1H" else "htf_1W_e50slope"
            X["al_slope"] = X[sk] * X.dir
            X["al_mom"] = X.mom20 * X.dir
            out.append(X)
    return pd.concat(out, ignore_index=True)


FILTERS = {
    "top": lambda X: X.al_top == 1,
    "top_strong": lambda X: X.al_top_strong,
    "mid": lambda X: X.al_mid == 1,
    "ltf": lambda X: X.al_ltf == 1,
    "slope": lambda X: X.al_slope == 1,
    "adx<20": lambda X: X.adx < 20,
    "adx>25": lambda X: X.adx > 25,
    "atr_lo": lambda X: X.atr_rel < 1.0,
    "atr_hi": lambda X: X.atr_rel > 1.0,
    "sess_LN": lambda X: X.hour.between(7, 17),
    "t4": lambda X: X.touches >= 4,
    "mom_pos": lambda X: X.al_mom > 0,
    "mom_neg": lambda X: X.al_mom <= 0,
}

if __name__ == "__main__":
    p = json.loads(sys.argv[1]); tf = sys.argv[2]
    X = build(p, [tf])
    X.to_parquet(f"combo_{tf}_{p.get('mode',1)}.parquet")
    IS = X.time < pd.Timestamp("2019-01-01", tz="UTC")
    yrs_is, yrs_oos = 14.0, 7.83
    rows = []
    names = list(FILTERS)
    combos = [()] + [(a,) for a in names] + list(itertools.combinations(names, 2)) + list(itertools.combinations(names, 3))
    rcols = [c for c in X.columns if c.startswith("R_")]
    masks = {k: FILTERS[k](X).values for k in names}
    for cmb in combos:
        m = np.ones(len(X), bool)
        for k in cmb:
            m &= masks[k]
        if m[IS].sum() < 4 * 14 * 1.0:   # need >= ~1 trade/month/4 instruments in IS
            continue
        for rc in rcols:
            r = X[rc].values
            a = stats(r[m & IS]); b = stats(r[m & ~IS])
            # per-symbol min PF in IS
            pfs = []
            for s in X.sym.unique():
                ms = m & IS & (X.sym.values == s)
                pfs.append(stats(r[ms])["PF"])
            rows.append(dict(filters="+".join(cmb) or "-", R=rc, n_is=a["n"], tpm_inst=round(a["n"] / 4 / (yrs_is * 12), 2),
                             WR_is=a["WR"], PF_is=a["PF"], PFmin_sym=np.nanmin(pfs), ER_is=a["ER"],
                             WR_oos=b["WR"], PF_oos=b["PF"], ER_oos=b["ER"], n_oos=b["n"]))
    R = pd.DataFrame(rows)
    R.to_csv(f"combo_{tf}_{p.get('mode',1)}.csv", index=False)
    good = R[(R.WR_is >= 48)].sort_values("PF_is", ascending=False)
    print(good.head(40).to_string())
