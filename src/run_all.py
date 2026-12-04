"""Tori Trendline Strategy (V7) — full backtest report.

Usage:
    python prepare_data.py <BacktestData repo path> data      # once: 1m -> 1H/4H/1D parquet
    python run_all.py [out_dir]                                # all tests, tables, charts

Outputs (out_dir, default ./results):
    summary_table.csv / .md     required table, every instrument x TF x variation x period
    portfolio_table.csv         pooled 4-instrument stats for the modified versions
    yearly_<var>_<tf>.csv       year-by-year per instrument
    monthly_<var>_<tf>_<sym>.csv
    trade_stats.csv             avg/largest win & loss, streaks, durations
    equity_<var>_<tf>.png       equity curves
    trades_<var>_<tf>_<sym>.csv every trade
"""
import os, sys, json
import numpy as np
import pandas as pd
from multiprocessing import Pool
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from backtest import backtest, metrics, SCORE_DOC

SYMS = [s for s in (sys.argv[2].split(",") if len(sys.argv) > 2 else
        ["xauusd", "eurusd", "gbpjpy", "usdchf"])]
TFS = ["1H", "4H"]

# ---------------- variations ----------------
# Tori original method (spec) vs. explicitly labelled modifications.
VARIATIONS = {
    "TORI-A immediate (fixed safety)":        dict(mode=0),
    "TORI-B pullback w12 (fixed safety)":     dict(mode=1, wait=12),
    "TORI-B pullback w12 (adjusted safety)":  dict(mode=1, wait=12, safety_adjust=True),
    "B w3 (adj safety)":                      dict(mode=1, wait=3, safety_adjust=True),
    "B w6 (adj safety)":                      dict(mode=1, wait=6, safety_adjust=True),
    "B w9 (adj safety)":                      dict(mode=1, wait=9, safety_adjust=True),
    "B tol0.15 strict (adj safety)":          dict(mode=1, tol=0.15, safety_adjust=True),
    "B tol0.30 relaxed (adj safety)":         dict(mode=1, tol=0.30, safety_adjust=True),
    # ---- MODIFIED (not Tori): trend alignment + scale-out exits ----
    "MOD-B trend+scaleout":  dict(mode=1, wait=12, trend_filter="htf_ltf", p1_r=1.0, p1_frac=0.5, tp_r=3.0,
                                  use_safety=False),
    "MOD-A trend+scaleout":  dict(mode=0, trend_filter="htf_ltf", p1_r=1.0, p1_frac=0.5, tp_r=3.0,
                                  use_safety=False),
}
PERIODS = {
    "Full": (None, None),
    "In-sample 2005-2018": (None, "2019-01-01"),
    "Out-of-sample 2019-2026": ("2019-01-01", None),
    "Recent 2024-2026": ("2024-01-01", None),
}
DETAIL = ["MOD-B trend+scaleout", "MOD-A trend+scaleout", "TORI-B pullback w12 (adjusted safety)"]


def slug(s):
    return "".join(ch if ch.isalnum() else "_" for ch in s).strip("_")


def job(a):
    var, tf, sym, per = a
    s, e = PERIODS[per]
    r = backtest(sym, tf, VARIATIONS[var], start=s, end=e)
    m = metrics(r)
    m.update(Variation=var, Period=per, Risk="1%")
    keep = None
    if per == "Full" and var in DETAIL:
        keep = (r["trades"], r["equity"])
    return m, keep, a


def streaks(x):
    best_w = best_l = cw = cl = 0
    for v in x:
        if v > 0:
            cw += 1; cl = 0
        else:
            cl += 1; cw = 0
        best_w = max(best_w, cw); best_l = max(best_l, cl)
    return best_w, best_l


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "results"
    os.makedirs(out, exist_ok=True)
    jobs = [(v, tf, s, p) for v in VARIATIONS for tf in TFS for s in SYMS for p in PERIODS]
    with Pool(max(1, os.cpu_count() or 1)) as pool:
        res = pool.map(job, jobs, chunksize=4)
    rows, detail = [], {}
    for m, keep, a in res:
        rows.append(m)
        if keep is not None:
            detail[a] = keep
    T = pd.DataFrame(rows)
    cols = ["Variation", "TF", "Instrument", "Period", "Risk", "Start", "End", "NetPnL", "TotalReturn", "CAGR", "MaxDD",
            "Trades", "Won", "Lost", "PerWeek", "PerMonth", "WinPct", "PF", "Score", "AvgWin", "AvgLoss", "AvgR"]
    T = T[cols]
    T.to_csv(os.path.join(out, "summary_table.csv"), index=False)
    hdr = ("| Variation | TF | Instrument | Period | Risk | Start | End | Net P&L | Total return | CAGR | Max drawdown | "
           "Total trades | Won trades | Lost trades | Avg trade per week | Avg trade per month | Win percentage | "
           "Profit factor | Strategy score |\n|" + "---|" * 19 + "\n")
    lines = [f"| {r.Variation} | {r.TF} | {r.Instrument} | {r.Period} | {r.Risk} | {r.Start} | {r.End} | "
             f"${r.NetPnL:,.0f} | {r.TotalReturn:.1f}% | {r.CAGR:.2f}% | {r.MaxDD:.1f}% | {r.Trades} | {r.Won} | "
             f"{r.Lost} | {r.PerWeek:.2f} | {r.PerMonth:.2f} | {r.WinPct:.1f}% | {r.PF:.2f} | {r.Score:.1f} |"
             for r in T.itertuples()]
    with open(os.path.join(out, "summary_table.md"), "w") as fh:
        fh.write(SCORE_DOC + "\n\n" + hdr + "\n".join(lines) + "\n")

    # pooled portfolio (4 instruments, each $10k, 1% risk) — trade-level R pooled
    prow = []
    for var in VARIATIONS:
        for tf in TFS:
            for per in PERIODS:
                sub = T[(T.Variation == var) & (T.TF == tf) & (T.Period == per)]
                won, lost, n = sub.Won.sum(), sub.Lost.sum(), sub.Trades.sum()
                gp = (sub.AvgWin * sub.Won).sum(); gl = -(sub.AvgLoss * sub.Lost).sum()
                prow.append(dict(Variation=var, TF=tf, Period=per, Trades=n, PerMonth=round(sub.PerMonth.sum(), 2),
                                 WinPct=round(won / n * 100, 1) if n else 0, PF=round(gp / gl, 2) if gl else np.nan,
                                 WorstMaxDD=sub.MaxDD.max(), NetPnL_total=round(sub.NetPnL.sum(), 0)))
    pd.DataFrame(prow).to_csv(os.path.join(out, "portfolio_table.csv"), index=False)

    # details: yearly, monthly, trade stats, equity curves
    tstats = []
    for var in DETAIL:
        for tf in TFS:
            fig, ax = plt.subplots(figsize=(10, 4.5))
            yearly = {}
            for sym in SYMS:
                tr, eq = detail[(var, tf, sym, "Full")]
                tr.to_csv(os.path.join(out, f"trades_{slug(var)}_{tf}_{sym}.csv"), index=False)
                ax.plot(eq.index, eq.values, label=sym.upper(), lw=1)
                ye = eq.resample("YE").last(); y0 = pd.concat([pd.Series([10000.0]), pd.Series(ye.values[:-1])]).values
                yr = pd.DataFrame(dict(ret_pct=(ye.values / y0 - 1) * 100), index=ye.index.year)
                yr["trades"] = tr.groupby(tr.exit_time.dt.year).size().reindex(yr.index).fillna(0).astype(int)
                yr["win_pct"] = (tr.assign(w=tr.pnl > 0).groupby(tr.exit_time.dt.year).w.mean() * 100).reindex(yr.index)
                yearly[sym.upper()] = yr
                me = eq.resample("ME").last(); m0 = me.shift(1).fillna(10000.0)
                mon = ((me / m0 - 1) * 100).round(2)
                mt = pd.DataFrame(dict(year=mon.index.year, month=mon.index.month, ret=mon.values)).pivot(
                    index="year", columns="month", values="ret")
                mt.to_csv(os.path.join(out, f"monthly_{slug(var)}_{tf}_{sym}.csv"))
                w = tr.pnl[tr.pnl > 0]; l_ = tr.pnl[tr.pnl <= 0]
                cw, cl = streaks(tr.pnl.values)
                hours = (tr.exit_time - tr.entry_time).dt.total_seconds() / 3600
                tstats.append(dict(Variation=var, TF=tf, Instrument=sym.upper(), Trades=len(tr),
                                   AvgWin=round(w.mean(), 2) if len(w) else 0, AvgLoss=round(l_.mean(), 2) if len(l_) else 0,
                                   LargestWin=round(w.max(), 2) if len(w) else 0,
                                   LargestLoss=round(l_.min(), 2) if len(l_) else 0,
                                   MaxConsecWins=cw, MaxConsecLosses=cl,
                                   AvgDurationHours=round(hours.mean(), 1) if len(tr) else 0,
                                   MedianDurationHours=round(hours.median(), 1) if len(tr) else 0,
                                   Longs=int((tr.dir == 1).sum()), Shorts=int((tr.dir == -1).sum())))
            pd.concat(yearly, axis=1).round(2).to_csv(os.path.join(out, f"yearly_{slug(var)}_{tf}.csv"))
            ax.axvline(pd.Timestamp("2019-01-01", tz="UTC"), color="grey", ls="--", lw=0.8)
            ax.text(pd.Timestamp("2019-03-01", tz="UTC"), ax.get_ylim()[1] * 0.98, "out-of-sample", va="top", fontsize=8,
                    color="grey")
            ax.set_title(f"{var} — {tf} — equity per instrument ($10k start, 1% risk)", fontsize=10)
            ax.legend(fontsize=8, frameon=False); ax.grid(alpha=0.2)
            fig.tight_layout(); fig.savefig(os.path.join(out, f"equity_{slug(var)}_{tf}.png"), dpi=110); plt.close(fig)
    pd.DataFrame(tstats).to_csv(os.path.join(out, "trade_stats.csv"), index=False)
    print("done ->", out)


if __name__ == "__main__":
    main()
