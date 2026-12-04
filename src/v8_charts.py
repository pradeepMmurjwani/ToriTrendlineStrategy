"""One chart page per V8 trade (with the reasoning behind it), as a PDF.

Usage: python v8_charts.py <sym> <from YYYY-MM-DD> <to YYYY-MM-DD> <out.pdf>

Trades are the V8 stream trades WITHOUT the walk-forward gate, so markets the gate blocks can still be
reviewed. Every page states the gate's verdict at that moment (would the V8 book have taken it?).
Candles are BID prices (UTC). A long's entry includes the spread (ask side).
"""
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import v8_lab as L
import v8_strategy as V
from backtest import load
from engine import find_pivots
from features import ema

UP, DN = "#1a9850", "#d73027"


def candles(ax, x, o, h, l, c):
    col = np.where(c >= o, UP, DN)
    ax.vlines(x, l, h, color=col, lw=0.7)
    lo = np.minimum(o, c)
    hi = np.maximum(o, c)
    hi = np.where(hi - lo == 0, hi + (h.max() - l.min()) * 2e-4, hi)
    ax.vlines(x, lo, hi, color=col, lw=max(1.2, min(6.0, 600.0 / len(x))))


def simulate(arr, s, d, cfg):
    """Replays one trade bar by bar and records every event (same rules as v8_build.label)."""
    o, h, l, c, atr, spr, slp, idx = arr
    t0 = s + 1
    k = float(cfg["stop"][3:])
    sl0 = c[s] - k * atr[s] if d == 1 else c[s] + spr[s] + k * atr[s]
    ep = o[t0] + spr[t0] + slp[t0] if d == 1 else o[t0] - slp[t0]
    dist = d * (ep - sl0)
    tp1 = ep + d * cfg["tp1"] * dist
    ev = dict(sl0=sl0, ep=ep, dist=dist, tp1=tp1, p1_bar=None, exit_bar=None, xp=None, reason="Still open",
              stop_path=[], trail_path=[])
    sl = sl0
    rem = 1.0
    realized = 0.0
    pend = False
    ext = c[s]
    for t in range(t0, len(c)):
        ev["stop_path"].append((t, sl))
        if pend:
            xp = o[t] - slp[t] if d == 1 else o[t] + spr[t] + slp[t]
            realized += rem * d * (xp - ep) / dist
            ev.update(exit_bar=t, xp=xp, reason=f"Trailing exit: a close went back through the {cfg['trail']:.0f}xATR trail; exit at the next open")
            break
        if (d == 1 and l[t] <= sl) or (d == -1 and h[t] + spr[t] >= sl):
            xp = (min(o[t], sl) - slp[t]) if d == 1 else (max(o[t] + spr[t], sl) + slp[t])
            realized += rem * d * (xp - ep) / dist
            ev.update(exit_bar=t, xp=xp, reason="Breakeven stop hit (after the 1R partial)" if rem < 1 else
                      f"Initial stop loss hit ({k:.0f}xATR)")
            break
        if rem == 1.0 and ((d == 1 and h[t] >= tp1) or (d == -1 and l[t] + spr[t] <= tp1)):
            realized += cfg["frac"] * cfg["tp1"]
            rem = 1.0 - cfg["frac"]
            sl = ep
            ev["p1_bar"] = t
        if rem < 1.0:
            ext = max(ext, c[t]) if d == 1 else min(ext, c[t])
            trail = ext - cfg["trail"] * atr[t] if d == 1 else ext + cfg["trail"] * atr[t]
            ev["trail_path"].append((t, trail))
            if (d == 1 and c[t] < trail) or (d == -1 and c[t] > trail):
                pend = True
        else:
            ext = max(ext, c[t]) if d == 1 else min(ext, c[t])
    ev["R_gross"] = realized
    return ev


def line_price(r, t):
    y = r.line_y0 + r.line_slope * (t - r.line_ia)
    return y if r.dir == -1 else -y   # sell setups: rising line on lows; buy setups: falling line on highs


def daily_trend_at(sym, tf, when):
    d1 = load(sym, "1D")
    cc = d1["close"].values
    e50, e200 = ema(cc, 50), ema(cc, 200)
    close_t = d1.index + pd.Timedelta(days=1)
    i = close_t.searchsorted(when, side="right") - 1
    return d1.index[i], cc[i], e50[i], e200[i]


def gate_status(Z, et, cfg):
    m = (Z.exit_time < et) & (Z.exit_time >= et - pd.Timedelta(days=cfg["look"]))
    rr = Z.R[m]
    gp, gl = rr[rr > 0].sum(), -rr[rr <= 0].sum()
    pf = gp / gl if gl > 0 else (99.0 if gp > 0 else 0.0)
    ok = len(rr) >= cfg["min_n"] and pf >= cfg["min_pf"]
    return len(rr), pf, ok


def fmt(p):
    return f"{p:,.2f}"


def page(pdf, k, total, r, arr, ev, piv, Zs, cfg, sym):
    o, h, l, c, atr, spr, slp, idx = arr
    tf = r.tf
    s, d, ia, brk = int(r.bar), int(r.dir), int(r.line_ia), int(r.brk_bar)
    xb = ev["exit_bar"] if ev["exit_bar"] is not None else len(c) - 1
    a = max(0, ia - 8)
    if xb - a > 320:
        a = max(0, min(s - 120, xb - 320))
    b = min(len(c), xb + 15)
    x = np.arange(a, b)
    fig = plt.figure(figsize=(11.69, 8.27))
    ax = fig.add_axes([0.06, 0.46, 0.92, 0.44])
    tx = fig.add_axes([0.06, 0.01, 0.92, 0.385])
    tx.axis("off")
    candles(ax, x, o[a:b], h[a:b], l[a:b], c[a:b])
    # trendline from its anchor (or window start) to the signal bar
    lx = np.arange(max(ia, a), min(s + 3, b))
    ax.plot(lx, [line_price(r, t) for t in lx], color="#2166ac", lw=1.6,
            label=f"Trendline ({int(r.touches)} touches)")
    # touches = confirmed pivots on the line
    piv_idx = find_pivots(l, piv, piv) if d == -1 else find_pivots(-h, piv, piv)
    tol = 0.22
    tps = [p for p in piv_idx if ia <= p <= int(r.line_last) and p >= a and
           abs((l[p] if d == -1 else h[p]) - line_price(r, p)) <= tol * atr[p]]
    ax.scatter(tps, [l[p] if d == -1 else h[p] for p in tps], s=60, facecolors="none", edgecolors="#2166ac",
               lw=1.5, zorder=5, label="Line touches")
    ax.scatter([brk], [c[brk]], marker="D", s=55, color="#762a83", zorder=6, label="Breakout close")
    t0 = s + 1
    ax.scatter([t0], [ev["ep"]], marker="^" if d == 1 else "v", s=120, color="black", zorder=7, label="Entry")
    sp = np.array(ev["stop_path"])
    if len(sp):
        ax.step(sp[:, 0], sp[:, 1], where="post", color=DN, lw=1.3, ls="--", label="Stop (moves to entry after 1R)")
    tp_end = ev["p1_bar"] if ev["p1_bar"] is not None else xb
    ax.hlines(ev["tp1"], t0, tp_end, color=UP, lw=1.3, ls="--", label="Target 1R (take 1/3)")
    if ev["p1_bar"] is not None:
        ax.scatter([ev["p1_bar"]], [ev["tp1"]], marker="*", s=180, color=UP, zorder=7, label="1R hit")
    trp = np.array(ev["trail_path"])
    if len(trp):
        ax.step(trp[:, 0], trp[:, 1], where="post", color="#f46d43", lw=1.2, label="3xATR trail")
    if ev["exit_bar"] is not None:
        ax.scatter([ev["exit_bar"]], [ev["xp"]], marker="X", s=120, color="#4d4d4d", zorder=7, label="Exit")
    ax.axvspan(t0 - 0.5, xb + 0.5, color="#ffffbf", alpha=0.35, lw=0)
    ticks = np.linspace(a, b - 1, 8).astype(int)
    ax.set_xticks(ticks)
    ax.set_xticklabels([idx[t].strftime("%Y-%m-%d\n%H:%M") for t in ticks], fontsize=7)
    ax.set_xlim(a - 1, b)
    lo_y = min(l[a:b].min(), ev["sl0"])
    hi_y = max(h[a:b].max(), ev["tp1"])
    ax.set_ylim(lo_y - (hi_y - lo_y) * 0.04, hi_y + (hi_y - lo_y) * 0.04)
    ax.grid(alpha=0.2)
    ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.0), fontsize=7, ncol=6, frameon=False, borderaxespad=0.2)
    R = r.R
    win = R > 0
    side = "LONG" if d == 1 else "SHORT"
    fig.suptitle(f"Trade {k}/{total}   {sym.upper()} {tf} (pivot {piv})   {side}   "
                 f"{'WIN' if win else 'LOSS'} {R:+.2f}R", fontsize=13, fontweight="bold",
                 color=UP if win else DN, x=0.06, ha="left", y=0.985)
    # ---- reasoning ----
    dday, dclose, e50, e200 = daily_trend_at(sym, tf, idx[s] + pd.Timedelta(hours=L.TF_HOURS[tf]))
    n_g, pf_g, ok_g = gate_status(Zs, r.entry_time, cfg)
    line_at = line_price(r, brk)
    held = None
    if ev["exit_bar"] is not None:
        hh = int((idx[xb] - idx[t0]).total_seconds() // 3600)
        held = f"{hh // 24}d {hh % 24}h" if hh >= 24 else f"{hh}h"
    trend_txt = ("close > EMA50 > EMA200 (uptrend), so only longs allowed" if d == 1 else
                 "close < EMA50 < EMA200 (downtrend), so only shorts allowed")
    lines = [
        f"SETUP   A {'falling' if d == 1 else 'rising'} trendline on {tf} {'highs' if d == 1 else 'lows'} with "
        f"{int(r.touches)} wick touches (within 0.22 ATR), drawn from {idx[ia]:%Y-%m-%d %H:%M} to its last touch "
        f"{idx[int(r.line_last)]:%Y-%m-%d %H:%M}; no candle had pierced it.",
        f"TRIGGER  The {idx[brk]:%Y-%m-%d %H:%M} candle CLOSED {'above' if d == 1 else 'below'} the line "
        f"(close {fmt(c[brk])} vs line {fmt(line_at)}): breakout of the {'pullback/down' if d == 1 else 'rally/up'} "
        f"line in the direction of the main trend.",
        f"TREND    Daily bar {dday:%Y-%m-%d}: close {fmt(dclose)}, EMA50 {fmt(e50)}, EMA200 {fmt(e200)}, i.e. {trend_txt}.",
        f"ENTRY    {fmt(ev['ep'])} at the next {tf} open, {idx[t0]:%Y-%m-%d %H:%M} UTC"
        f"{' (ask = bid + spread)' if d == 1 else ''}.   ATR(14) at signal = {fmt(atr[s])}.",
        f"STOP     {fmt(ev['sl0'])} = signal close {'-' if d == 1 else '+'} 2 x ATR. Risk 1R = {fmt(ev['dist'])} "
        f"({ev['dist'] / ev['ep'] * 100:.2f}% of price).",
        f"TARGET   1R at {fmt(ev['tp1'])}: take 1/3 off and move the stop to entry. The other 2/3 has no fixed target; "
        f"it is trailed 3 x ATR behind the best close.",
        f"RESULT   {ev['reason']}. "
        + (f"Exit {fmt(ev['xp'])} on {idx[xb]:%Y-%m-%d %H:%M}, held {held}. " if ev["exit_bar"] is not None else "")
        + f"1R partial {'HIT' if ev['p1_bar'] is not None else 'not reached'}. Net {R:+.2f}R after costs.",
        f"GATE     This stream's trades that closed in the previous 4 years: {n_g}, PF {pf_g:.2f}. "
        + ("PASSES (>= 12 trades and PF >= 2), so the V8 book WOULD take this trade." if ok_g else
           "FAILS (needs >= 12 trades and PF >= 2), so the V8 book would SKIP this trade."),
    ]
    import textwrap
    y = 0.98
    for ln in lines:
        head, rest = ln.split(" ", 1)
        wrapped = textwrap.wrap(rest.strip(), 150)
        tx.text(0.0, y, head, fontsize=8, fontweight="bold", va="top", family="monospace")
        for j, w in enumerate(wrapped):
            tx.text(0.075, y, w, fontsize=8, va="top")
            y -= 0.058
        y -= 0.018
    pdf.savefig(fig)
    plt.close(fig)


def main():
    sym, d0, d1, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    d0 = pd.Timestamp(d0, tz="UTC")
    d1 = pd.Timestamp(d1, tz="UTC")
    cfg = V.CFG
    items = []
    for tf in cfg["tfs"]:
        for piv in cfg["pivs"]:
            X, arr = L.setups(sym, tf, piv=piv, mode=0)
            X = X[X.al_d > 0]
            Z = L.sequential(L.outcome(X, arr, stop=cfg["stop"], tp1=cfg["tp1"], frac=cfg["frac"],
                                       trail=cfg["trail"]).dropna(subset=["R"]))
            for _, r in Z[(Z.time >= d0) & (Z.time < d1)].iterrows():
                items.append((r.entry_time, tf, piv, r, arr, Z))
    items.sort(key=lambda z: z[0])
    rows = []
    with PdfPages(out) as pdf:
        # summary page first (filled after collecting results)
        evs = [simulate(arr, int(r.bar), int(r.dir), cfg) for _, tf, piv, r, arr, Z in items]
        for (et, tf, piv, r, arr, Z), ev in zip(items, evs):
            n_g, pf_g, ok_g = gate_status(Z, r.entry_time, cfg)
            rows.append(dict(entry=et, tf=tf, piv=piv, side="LONG" if r.dir == 1 else "SHORT", R=r.R,
                             partial=ev["p1_bar"] is not None, gate=ok_g, gate_pf=pf_g))
        S = pd.DataFrame(rows)
        fig = plt.figure(figsize=(11.69, 8.27))
        last = min(d1, load(sym, "1H").index[-1])
        fig.text(0.06, 0.93, f"{sym.upper()} - Tori Trendline V8 trades, {d0:%Y-%m-%d} to {last:%Y-%m-%d}",
                 fontsize=16, fontweight="bold")
        gp, gl = S.R[S.R > 0].sum(), -S.R[S.R <= 0].sum()
        summ = [
            "Rules: Tori trendline (>=3 touches, 0.22 ATR) broken by a close, daily trend filter (EMA50/EMA200),",
            "entry next open, stop 2xATR, 1/3 off at 1R + stop to breakeven, rest trailed 3xATR. Streams: 2H/4H/8H x pivot 3/5.",
            "",
            "IMPORTANT: these are the trades the rules generate WITHOUT the V8 walk-forward gate.",
            "The gate requires each stream's last 4 years of trades to show PF >= 2. For platinum it never passed,",
            "so the actual V8 book took 0 platinum trades. Each page shows the gate verdict for that trade.",
            "",
            f"Trades: {len(S)}   Wins: {(S.R > 0).sum()} ({(S.R > 0).mean() * 100:.1f}%)   "
            f"PF: {gp / gl if gl > 0 else float('nan'):.2f}   Net: {S.R.sum():+.1f}R   "
            f"Avg: {S.R.mean():+.3f}R   1R partial reached: {S.partial.mean() * 100:.0f}%",
            f"Trades the V8 gate would have allowed: {int(S.gate.sum())}",
            "",
            "By stream:",
        ]
        for (tf, piv), g in S.groupby(["tf", "piv"]):
            gp2, gl2 = g.R[g.R > 0].sum(), -g.R[g.R <= 0].sum()
            summ.append(f"   {tf} pivot {piv}:  {len(g):3d} trades, {(g.R > 0).mean() * 100:5.1f}% wins, "
                        f"PF {gp2 / gl2 if gl2 > 0 else float('nan'):.2f}, net {g.R.sum():+.1f}R")
        summ += ["", "By year:"]
        for y, g in S.groupby(S.entry.dt.year):
            summ.append(f"   {y}: {len(g):3d} trades, {(g.R > 0).mean() * 100:5.1f}% wins, net {g.R.sum():+.1f}R")
        summ += ["", "Chart key: blue line = trendline, circles = touches, diamond = breakout close, triangle = entry,",
                 "red dashed = stop, green dashed = 1R target, star = 1R hit, orange = trail, X = exit,",
                 "yellow band = time in trade. Candles are BID prices, UTC."]
        for i, t in enumerate(summ):
            fig.text(0.06, 0.86 - i * 0.027, t, fontsize=10, family="monospace")
        pdf.savefig(fig)
        plt.close(fig)
        for k, ((et, tf, piv, r, arr, Z), ev) in enumerate(zip(items, evs), 1):
            page(pdf, k, len(items), r, arr, ev, piv, Z, cfg, sym)
    print(f"{len(items)} trades -> {out}")
    print(S.groupby(["tf", "piv"]).R.agg(["count", "sum"]).round(2).to_string())


if __name__ == "__main__":
    main()
