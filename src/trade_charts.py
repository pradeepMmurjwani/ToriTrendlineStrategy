"""Draw every executed trade as a candlestick chart, one page per trade, one PDF per instrument/timeframe.

Usage: python trade_charts.py <variation name from run_all.VARIATIONS> <out_dir> [tf,tf] [sym,sym,...]
Each page shows the broken trendline (Ray, extended to the breakout), breakout bar, retest/signal bar,
entry, initial stop, scale-out target and final target (when used), and exit. Title: WIN/LOSS, R, P&L.
"""
import os, sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from backtest import backtest, metrics, load
from run_all import VARIATIONS

REASON = {1: "Stop loss", 2: "Safety line", 3: "Target", 4: "End of data", 5: "Breakeven stop"}
UP, DN = "#1a9850", "#d73027"


def candles(ax, x, o, h, l, c):
    col = np.where(c >= o, UP, DN)
    ax.vlines(x, l, h, color=col, lw=0.6)
    lo = np.minimum(o, c); hi = np.maximum(o, c)
    hi = np.where(hi - lo == 0, hi + (h.max() - l.min()) * 1e-4, hi)
    ax.vlines(x, lo, hi, color=col, lw=max(1.0, min(5.0, 520.0 / len(x))))


def page(pdf, df, t, k, sym, tf, var):
    n = len(df)
    a = int(t.line_a); s = int(t.sig_bar); e = int(t.entry_bar); x_ = int(t.exit_bar)
    left = max(0, min(a, s - 40) - 8)
    if x_ - left > 420:                     # keep long trades readable
        left = max(0, x_ - 420)
    right = min(n - 1, x_ + 15)
    sl_ = slice(left, right + 1)
    o, h, l, c = (df[k_].values[sl_] for k_ in ("open", "high", "low", "close"))
    xs = np.arange(left, right + 1)
    fig, ax = plt.subplots(figsize=(11.69, 8.27))  # A4 landscape
    candles(ax, xs, o, h, l, c)
    # trendline in price space
    xl = np.arange(max(a, left), min(int(t.brk_bar) + 6, right) + 1)
    yv = t.line_y0 + t.line_slope * (xl - a)
    price_line = yv if t.line_side == 0 else -yv
    ax.plot(xl, price_line, color="#3b5bdb", lw=1.6, label="Broken trendline (≥3 touches)")
    # markers
    b = int(t.brk_bar)
    d = int(t.dir)
    win = t.pnl > 0
    ax.scatter([b], [df.close.values[b]], marker="D", s=50, color="#f59f00", zorder=5, label="Breakout close")
    if s != b:
        ax.scatter([s], [df.close.values[s]], marker="o", s=50, facecolors="none", edgecolors="#7048e8", lw=1.5,
                   zorder=5, label="Retest + confirmation candle")
    ax.scatter([e], [t.entry], marker="^" if d == 1 else "v", s=110, color=UP if d == 1 else DN, zorder=6,
               edgecolors="black", lw=0.6, label=f"{'BUY' if d == 1 else 'SELL'} entry")
    ax.hlines(t.sl, e, x_, colors=DN, linestyles="--", lw=1.1, label="Initial stop")
    risk = abs(t.entry - t.sl)
    if True:
        p1 = t.entry + d * 1.0 * risk
        tp = t.entry + d * 3.0 * risk
        if "scaleout" in var:
            ax.hlines(p1, e, x_, colors="#74c476", linestyles=":", lw=1.1, label="+1R (50% off, stop→BE)")
            ax.hlines(tp, e, x_, colors=UP, linestyles="--", lw=1.1, label="+3R target")
    if t.p1_bar >= 0:
        ax.scatter([t.p1_bar], [t.p1_px], marker="*", s=120, color="#74c476", edgecolors="black", lw=0.5, zorder=6,
                   label="Partial exit")
    ax.scatter([x_], [t.exit], marker="X", s=110, color="black", zorder=6, label=f"Exit: {REASON.get(int(t.reason), '')}")
    ax.axvspan(e - 0.5, x_ + 0.5, color=UP if win else DN, alpha=0.06)
    # axis labels as dates
    ticks = np.linspace(left, right, 8).astype(int)
    ax.set_xticks(ticks)
    fmt = "%Y-%m-%d %H:%M" if tf != "1D" else "%Y-%m-%d"
    ax.set_xticklabels([df.index[i].strftime(fmt) for i in ticks], fontsize=7, rotation=15)
    ax.set_xlim(left - 1, right + 1)
    lv = [l.min(), h.max(), t.sl]
    if "scaleout" in var:
        lv += [t.entry + d * risk, t.entry + d * 3.0 * risk]
    ymin = min(lv); ymax = max(lv)
    pad = (ymax - ymin) * 0.05
    ax.set_ylim(ymin - pad, ymax + pad)
    ax.grid(alpha=0.15)
    res = "WIN" if win else "LOSS"
    ax.set_title(f"#{k}  {sym.upper()} {tf}  {('BUY' if d == 1 else 'SELL')}  —  {res}  {t.R:+.2f}R  (${t.pnl:+,.2f})\n"
                 f"Signal {t.signal_time:%Y-%m-%d %H:%M} UTC · entry {t.entry:.5g} · stop {t.sl:.5g} · exit {t.exit:.5g} · "
                 f"held {int(t.bars)} bars · equity after ${t.equity:,.0f}",
                 fontsize=10, color=UP if win else DN)
    ax.legend(fontsize=7, loc="best", framealpha=0.8)
    fig.text(0.01, 0.005, f"{var} · backtest chart (BID prices, UTC) — not a TradingView screenshot", fontsize=6,
             color="grey")
    fig.tight_layout()
    pdf.savefig(fig)
    plt.close(fig)


def cover(pdf, m, sym, tf, var, tr):
    fig = plt.figure(figsize=(11.69, 8.27))
    fig.text(0.05, 0.9, f"Tori Trendline Strategy — {var}", fontsize=18, weight="bold")
    fig.text(0.05, 0.85, f"{sym.upper()} · {tf} · {m['Start']} → {m['End']} · $10,000 start · 1% risk per trade",
             fontsize=12)
    lines = [f"Trades: {m['Trades']}   Won: {m['Won']}   Lost: {m['Lost']}   Win %: {m['WinPct']:.1f}",
             f"Profit factor: {m['PF']:.2f}   Net P&L: ${m['NetPnL']:,.2f}   Total return: {m['TotalReturn']:.1f}%   "
             f"CAGR: {m['CAGR']:.2f}%",
             f"Max drawdown: {m['MaxDD']:.1f}%   Trades/month: {m['PerMonth']:.2f}   Strategy score: {m['Score']:.1f}",
             f"Avg win: ${m['AvgWin']:,.2f}   Avg loss: ${m['AvgLoss']:,.2f}   Avg R: {m['AvgR']:+.3f}",
             "", "Exit reasons: " + ", ".join(f"{REASON.get(k, k)} {v}" for k, v in tr.reason.value_counts().items()),
             "", "One page per trade, in time order. Green title = win (P&L > 0), red = loss.",
             "Costs included: spread, slippage, commission. Entries at next bar open after the signal candle closes."]
    for i, s in enumerate(lines):
        fig.text(0.05, 0.75 - i * 0.045, s, fontsize=11)
    pdf.savefig(fig)
    plt.close(fig)


def make(args):
    var, out, sym, tf = args
    r = backtest(sym, tf, VARIATIONS[var])
    m = metrics(r)
    tr = r["trades"]
    df = load(sym, tf)
    fn = os.path.join(out, f"{sym.upper()}_{tf}_trades.pdf")
    with PdfPages(fn) as pdf:
        cover(pdf, m, sym, tf, var, tr)
        for k, t in enumerate(tr.itertuples(), 1):
            page(pdf, df, t, k, sym, tf, var)
    return fn, len(tr)


if __name__ == "__main__":
    from multiprocessing import Pool
    var = sys.argv[1]; out = sys.argv[2]
    tfs = sys.argv[3].split(",") if len(sys.argv) > 3 else ["1H", "4H"]
    syms = sys.argv[4].split(",") if len(sys.argv) > 4 else [
        "xauusd", "eurusd", "gbpusd", "usdjpy", "usdchf", "usdcad", "audusd", "nzdusd", "eurgbp", "gbpjpy", "gbpchf",
        "chfjpy"]
    os.makedirs(out, exist_ok=True)
    with Pool(2) as pool:
        for fn, n in pool.imap_unordered(make, [(var, out, s, tf) for tf in tfs for s in syms]):
            print(fn, n, flush=True)
