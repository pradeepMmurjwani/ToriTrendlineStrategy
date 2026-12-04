"""Tori Trendline V8 -- walk-forward multi-timeframe trend book.

Rules (all decisions use only data available at the time):
 1. Tori line detection, unchanged in spirit: pivots (piv/piv), >=3 wick touches within 0.22 ATR,
    no pierce, line not already broken. Entry = immediate breakout (close beyond line), next open.
 2. Trend filter (MOD): trade only in the direction of the completed Daily bar trend
    (close > EMA50 > EMA200 for longs, mirror for shorts).
 3. Stop: 2 x ATR(14) from the signal close.
 4. Exit: 1/3 off at +1R, stop to breakeven, remainder trailed 3 x ATR from the best close
    (exit next open after a close through the trail).
 5. Streams: every instrument x timeframe (2H, 4H, 8H) x pivot size (3, 5) runs as its own
    stream with at most one position.
 6. Walk-forward gate (MOD): a stream may take a new trade only if its own shadow trades that
    CLOSED in the previous `look` days number >= `min_n` and have PF >= `min_pf`.
    Shadow trades are what the stream would have done ungated, so the gate never peeks ahead.
 7. Portfolio: one account, risk `risk` x current closed equity per trade, at most `max_open`
    trades open at once. Drawdown is measured mark-to-market on daily closes.

Usage: python v8_strategy.py <out_dir> [universe] [risk]
       universe = recommended+btc (default) | recommended | core | core+btc ; risk per trade (default 0.007)
"""
import os
import sys
import itertools
import numpy as np
import pandas as pd
from numba import njit
from multiprocessing import Pool
import v8_lab as L
from backtest import COMM_RATE

CORE = ["xauusd", "xptusd", "ethusd", "eurusd", "gbpusd", "usdjpy", "usdchf", "usdcad", "audusd", "nzdusd",
        "eurgbp", "gbpjpy", "gbpchf", "chfjpy", "euraud", "eurnzd"]
EXTRA = ["btcusd"]
# Default universe: markets whose gated book was profitable in 2006-2018 (chosen on in-sample data only),
# plus platinum and ETH, which have no in-sample history to judge them on.
RECOMMENDED = ["xauusd", "xptusd", "ethusd", "eurusd", "gbpjpy", "gbpusd", "nzdusd", "usdchf", "usdjpy"]
UNIVERSES = {"recommended+btc": RECOMMENDED + EXTRA, "recommended": RECOMMENDED, "core": CORE,
             "core+btc": CORE + EXTRA}
DEFAULT_UNIVERSE, DEFAULT_RISK = "recommended+btc", 0.007
CFG = dict(tfs=("2H", "4H", "8H"), pivs=(3, 5), modes=(0,), max_per_sym=99, stop="atr2", tp1=1.0, frac=1 / 3, trail=3.0,
           look=1460, min_n=12, min_pf=2.0, risk=0.01, max_open=8, equity0=10000.0)
SPLIT = pd.Timestamp("2019-01-01", tz="UTC")


@njit(cache=True)
def mtm_path(o, h, l, c, atr, spr, slp, s, d, slv, tp1_r, frac, trail_atr):
    """Bar-by-bar mark-to-market R of one trade (same rules as v8_build.label). Returns (bars, R)."""
    n = len(c)
    t0 = s + 1
    if d == 1:
        ep = o[t0] + spr[t0] + slp[t0]
        dist = ep - slv
    else:
        ep = o[t0] - slp[t0]
        dist = slv - ep
    bars = np.empty(n - t0, np.int64)
    vals = np.empty(n - t0)
    k = 0
    sl = slv
    tp1 = ep + d * tp1_r * dist
    rem = 1.0
    realized = 0.0
    pend = False
    ext = c[s]
    t = t0
    while t < n:
        if pend:
            xp = o[t] - slp[t] if d == 1 else o[t] + spr[t] + slp[t]
            realized += rem * d * (xp - ep) / dist
            bars[k] = t; vals[k] = realized; k += 1
            break
        if d == 1 and l[t] <= sl:
            xp = min(o[t], sl) - slp[t]
            realized += rem * (xp - ep) / dist
            bars[k] = t; vals[k] = realized; k += 1
            break
        if d == -1 and h[t] + spr[t] >= sl:
            xp = max(o[t] + spr[t], sl) + slp[t]
            realized += rem * (ep - xp) / dist
            bars[k] = t; vals[k] = realized; k += 1
            break
        if rem == 1.0:
            if (d == 1 and h[t] >= tp1) or (d == -1 and l[t] + spr[t] <= tp1):
                realized += frac * tp1_r
                rem = 1.0 - frac
                sl = ep
        if rem < 1.0:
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
        px = c[t] if d == 1 else c[t] + spr[t]
        bars[k] = t
        vals[k] = realized + rem * d * (px - ep) / dist
        k += 1
        t += 1
    return bars[:k], vals[:k]


def stream_trades(a):
    """All ungated (shadow) trades of one stream, with a daily mark-to-market R path each."""
    sym, tf, piv, cfg = a[:4]
    mode = a[4] if len(a) > 4 else 0
    X, arr = L.setups(sym, tf, piv=piv, mode=mode)
    X = X[X.al_d > 0]
    Z = L.sequential(L.outcome(X, arr, stop=cfg["stop"], tp1=cfg["tp1"], frac=cfg["frac"],
                               trail=cfg["trail"]).dropna(subset=["R"]))
    o, h, l, c, atr, spr, slp, idx = arr
    paths = []
    for b, d in zip(Z.bar.values, Z.dir.values):
        slv = c[b] - 2.0 * atr[b] if d == 1 else c[b] + spr[b] + 2.0 * atr[b]
        if cfg["stop"] != "atr2":
            k = float(cfg["stop"][3:])
            slv = c[b] - k * atr[b] if d == 1 else c[b] + spr[b] + k * atr[b]
        bb, vv = mtm_path(o, h, l, c, atr, spr, slp, int(b), int(d), float(slv), cfg["tp1"], cfg["frac"],
                          cfg["trail"])
        s = pd.Series(vv, index=idx[bb] + pd.Timedelta(hours=L.TF_HOURS[tf]))
        paths.append(s.resample("1D").last().dropna())
    Z = Z.copy()
    Z["stream"] = f"{sym}_{tf}_p{piv}_m{mode}"
    Z["piv"] = piv
    Z["path"] = paths
    return Z


def gate(Z, look, min_n, min_pf):
    """Walk-forward gate on one stream's shadow trades."""
    Z = Z.sort_values("entry_time")
    et = Z.entry_time.values
    xt = Z.exit_time.values
    r = Z.R.values
    ok = np.zeros(len(Z), bool)
    for i in range(len(Z)):
        m = (xt < et[i]) & (xt >= et[i] - np.timedelta64(look, "D"))
        rr = r[m]
        if len(rr) >= min_n:
            gp = rr[rr > 0].sum()
            gl = -rr[rr <= 0].sum()
            ok[i] = (gp / gl if gl > 0 else 99.0) >= min_pf
    return Z[ok]


def portfolio(T, risk, max_open, equity0, start=None, end=None, max_per_sym=99):
    """Shared-equity simulation with daily mark-to-market. T: gated trades (with 'path')."""
    T = T.sort_values("entry_time")
    if start is not None:
        T = T[T.entry_time >= start]
    if end is not None:
        T = T[T.entry_time < end]
    if T.empty:
        return pd.DataFrame(), pd.Series(dtype=float)
    d0 = T.entry_time.min().normalize()
    d1 = (max(p.index.max() for p in T.path) if end is None else end).normalize()
    days = pd.date_range(d0, d1, freq="1D", tz="UTC")
    eq_closed = equity0
    open_tr = []   # dicts: exit_time, risk_usd, path, R, stream
    taken = []
    curve = np.empty(len(days))
    rows = T.reset_index(drop=True)
    ent = list(rows.entry_time)
    ti = 0
    for di, day in enumerate(days):
        dn = day + pd.Timedelta(days=1)
        while True:
            nx = min((o for o in open_tr if o["exit_time"] < dn), key=lambda o: o["exit_time"], default=None)
            ne = ent[ti] if ti < len(rows) and ent[ti] < dn else None
            if nx is None and ne is None:
                break
            if nx is not None and (ne is None or nx["exit_time"] <= ne):
                eq_closed += nx["risk_usd"] * nx["R"]
                open_tr.remove(nx)
                continue
            r = rows.iloc[ti]
            ti += 1
            if (len(open_tr) < max_open and not any(o["stream"] == r.stream for o in open_tr)
                    and sum(o["sym"] == r.sym for o in open_tr) < max_per_sym):
                ru = eq_closed * risk
                open_tr.append(dict(exit_time=r.exit_time, risk_usd=ru, path=r.path, R=r.R, stream=r.stream, sym=r.sym))
                taken.append(dict(r.drop(labels=["path"]).to_dict(), risk_usd=ru, pnl=ru * r.R))
        mtm = 0.0
        for o in open_tr:
            p = o["path"]
            if len(p) and p.index[0] <= day:
                v = p.asof(day)
                if not np.isnan(v):
                    mtm += o["risk_usd"] * v
        curve[di] = eq_closed + mtm
    eq = pd.Series(curve, index=days)
    return pd.DataFrame(taken), eq


def report(tr, eq, equity0, label):
    if tr.empty:
        return dict(Label=label)
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    weeks = (eq.index[-1] - eq.index[0]).days / 7
    e0 = eq.iloc[0] if label != "Full" else equity0
    final = eq.iloc[-1]
    dd = float(((eq.cummax() - eq) / eq.cummax()).max() * 100)
    gp = tr.pnl[tr.pnl > 0].sum()
    gl = -tr.pnl[tr.pnl <= 0].sum()
    return dict(Label=label, Start=str(eq.index[0].date()), End=str(eq.index[-1].date()),
                Trades=len(tr), PerWeek=round(len(tr) / weeks, 2), WinPct=round((tr.pnl > 0).mean() * 100, 1),
                PF=round(gp / gl, 2) if gl > 0 else 99.0, AvgR=round(tr.R.mean(), 3),
                CAGR=round(((final / e0) ** (1 / years) - 1) * 100, 1), MaxDD=round(dd, 1),
                NetPnL=round(final - e0, 0), Final=round(final, 0))


def build(universe, cfg=CFG, procs=7):
    jobs = [(s, tf, p, cfg, m) for s, tf, p, m in itertools.product(universe, cfg["tfs"], cfg["pivs"], cfg["modes"])]
    with Pool(procs) as pool:
        parts = pool.map(stream_trades, jobs, chunksize=1)
    shadow = pd.concat([p for p in parts if len(p)], ignore_index=True)
    gated = pd.concat([gate(Z, cfg["look"], cfg["min_n"], cfg["min_pf"]) for _, Z in shadow.groupby("stream")],
                      ignore_index=True)
    return shadow, gated


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "../results_v8"
    uni_name = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_UNIVERSE
    universe = UNIVERSES[uni_name]
    risk = float(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_RISK
    os.makedirs(out, exist_ok=True)
    shadow, gated = build(universe)
    shadow.drop(columns=["path"]).to_csv(os.path.join(out, f"shadow_trades_{uni_name}.csv"), index=False)
    rows = []
    tr, eq = portfolio(gated, risk, CFG["max_open"], CFG["equity0"])
    rows.append(report(tr, eq, CFG["equity0"], "Full"))
    for lab, s, e in [("In-sample 2006-2018", None, SPLIT), ("Out-of-sample 2019-2026", SPLIT, None),
                      ("Recent 2024-2026", pd.Timestamp("2024-01-01", tz="UTC"), None)]:
        t2, e2 = portfolio(gated, risk, CFG["max_open"], CFG["equity0"], s, e)
        rows.append(report(t2, e2, CFG["equity0"], lab))
    R = pd.DataFrame(rows)
    R.insert(0, "Universe", uni_name)
    R.insert(1, "Risk", f"{risk:.2%}")
    print(R.to_string(index=False))
    tag = f"{uni_name}_r{risk}"
    R.to_csv(os.path.join(out, f"summary_{tag}.csv"), index=False)
    tr.to_csv(os.path.join(out, f"trades_{tag}.csv"), index=False)
    eq.to_csv(os.path.join(out, f"equity_{tag}.csv"), header=["equity"])
    by_sym = tr.groupby("sym").agg(trades=("pnl", "size"), win_pct=("pnl", lambda x: round((x > 0).mean() * 100, 1)),
                                   pnl=("pnl", "sum"), avg_R=("R", "mean")).round(2)
    by_sym.to_csv(os.path.join(out, f"by_symbol_{tag}.csv"))
    yearly = eq.resample("YE").last()
    yr = (yearly / yearly.shift(1).fillna(CFG["equity0"]) - 1) * 100
    yr.index = yr.index.year
    pd.DataFrame(dict(return_pct=yr.round(1), trades=tr.groupby(pd.to_datetime(tr.entry_time).dt.year).size())
                 ).to_csv(os.path.join(out, f"yearly_{tag}.csv"))
    print(by_sym.to_string())
    print(yr.round(1).to_string())
    return R


if __name__ == "__main__":
    main()
