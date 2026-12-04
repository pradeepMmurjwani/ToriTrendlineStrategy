"""V8 trade-off table: the same rules on different market sets / stream sets / risk levels.
Usage: python v8_frontier.py <out_dir>"""
import os, sys
import pandas as pd
import v8_strategy as V

VARIANTS = [
    # name, symbols, tfs, pivs, modes, gate(min_pf or None), risk, max_open, max_per_sym
    ("All 16 markets, no gate", V.CORE, ("2H", "4H", "8H"), (3, 5), (0,), None, 0.01, 8, 99),
    ("All 16 markets, gated", V.CORE, ("2H", "4H", "8H"), (3, 5), (0,), 2.0, 0.01, 8, 99),
    ("All 16 markets, gated", V.CORE, ("2H", "4H", "8H"), (3, 5), (0,), 2.0, 0.006, 8, 99),
    ("Gold+Platinum+ETH, gated", ["xauusd", "xptusd", "ethusd"], ("2H", "4H", "8H"), (3, 5), (0,), 2.0, 0.01, 8, 99),
    ("Gold+Platinum+ETH+USDJPY, gated", ["xauusd", "xptusd", "ethusd", "usdjpy"], ("2H", "4H", "8H"), (3, 5), (0,), 2.0, 0.01, 8, 99),
    ("Gold+Platinum+ETH+USDJPY, 1H-8H, piv2/3/5, both entries, gated", ["xauusd", "xptusd", "ethusd", "usdjpy"],
     ("1H", "2H", "4H", "8H"), (2, 3, 5), (0, 1), 2.0, 0.01, 10, 3),
    ("RECOMMENDED (IS-selected markets + XPT/ETH), gated", V.RECOMMENDED, ("2H", "4H", "8H"), (3, 5), (0,), 2.0, 0.01, 8, 99),
    ("RECOMMENDED (IS-selected markets + XPT/ETH), gated", V.RECOMMENDED, ("2H", "4H", "8H"), (3, 5), (0,), 2.0, 0.008, 8, 99),
    ("RECOMMENDED + BTC, gated", V.RECOMMENDED + ["btcusd"], ("2H", "4H", "8H"), (3, 5), (0,), 2.0, 0.007, 8, 99),
    ("RECOMMENDED + BTC, gated", V.RECOMMENDED + ["btcusd"], ("2H", "4H", "8H"), (3, 5), (0,), 2.0, 0.01, 8, 99),
]


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "../results_v8"
    os.makedirs(out, exist_ok=True)
    syms = sorted({s for v in VARIANTS for s in v[1]})
    cfg = dict(V.CFG, tfs=("1H", "2H", "4H", "8H"), pivs=(2, 3, 5), modes=(0, 1))
    shadow, _ = V.build(syms, cfg)
    shadow["mode"] = shadow.stream.str[-1].astype(int)
    rows = []
    for name, sy, tfs, pivs, modes, mpf, risk, mo, mps in VARIANTS:
        S = shadow[shadow.sym.isin(sy) & shadow.tf.isin(tfs) & shadow.piv.isin(pivs) & shadow["mode"].isin(modes)]
        if mpf is None:
            G = S
        else:
            G = pd.concat([V.gate(Z, cfg["look"], cfg["min_n"], mpf) for _, Z in S.groupby("stream")], ignore_index=True)
        for lab, s, e in [("Full", None, None), ("In-sample 2006-2018", None, V.SPLIT), ("Out-of-sample 2019-2026", V.SPLIT, None)]:
            t, eq = V.portfolio(G, risk, mo, 10000.0, s, e, max_per_sym=mps)
            r = V.report(t, eq, 10000.0, lab)
            r.update(Variant=name, Risk=f"{risk:.1%}")
            r["Targets met"] = sum([r["WinPct"] >= 50, r["PF"] >= 2, r["PerWeek"] >= 2, r["CAGR"] >= 20, r["MaxDD"] < 20])
            rows.append(r)
    R = pd.DataFrame(rows)[["Variant", "Risk", "Label", "Start", "End", "Trades", "PerWeek", "WinPct", "PF", "CAGR",
                            "MaxDD", "Final", "Targets met"]]
    R.to_csv(os.path.join(out, "frontier.csv"), index=False)
    print(R.to_string(index=False))


if __name__ == "__main__":
    main()
