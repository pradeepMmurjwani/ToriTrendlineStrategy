"""Runner + metrics for the Tori trendline engine."""
import os
import numpy as np
import pandas as pd
from engine import run, atr_wilder, find_pivots

DATA = os.environ.get("TORI_DATA", os.path.join(os.path.dirname(__file__), "data"))

# Cost model (price units). BID data; ask = bid + spread. Commission per side as fraction of USD notional.
SPECS = {
    "xauusd": dict(spread=0.30, slip=0.05, quote="USD"),
    "eurusd": dict(spread=0.00008, slip=0.00002, quote="USD"),
    "gbpjpy": dict(spread=0.025, slip=0.005, quote="JPY"),
    "usdchf": dict(spread=0.00012, slip=0.00002, quote="CHF"),
    "gbpusd": dict(spread=0.00012, slip=0.00002, quote="USD"),
    "audusd": dict(spread=0.00010, slip=0.00002, quote="USD"),
    "nzdusd": dict(spread=0.00015, slip=0.00003, quote="USD"),
    "usdjpy": dict(spread=0.010, slip=0.002, quote="JPY"),
    "usdcad": dict(spread=0.00015, slip=0.00003, quote="CAD"),
    "eurgbp": dict(spread=0.00012, slip=0.00002, quote="GBP"),
    "gbpchf": dict(spread=0.00025, slip=0.00005, quote="CHF"),
    "chfjpy": dict(spread=0.025, slip=0.005, quote="JPY"),
    "euraud": dict(spread=0.00025, slip=0.00005, quote="AUD"),
    "eurnzd": dict(spread=0.00035, slip=0.00007, quote="NZD"),
    # relative costs (fraction of price) for instruments whose price level changed a lot
    "ethusd": dict(spread=0.0, slip=0.0, rel_spread=0.0006, rel_slip=0.0002, quote="USD"),
    "xptusd": dict(spread=0.0, slip=0.0, rel_spread=0.0015, rel_slip=0.0003, quote="USD"),
    "xagusd": dict(spread=0.0, slip=0.0, rel_spread=0.0008, rel_slip=0.0002, quote="USD"),
    "btcusd": dict(spread=0.0, slip=0.0, rel_spread=0.0005, rel_slip=0.0002, quote="USD"),
}
# gold: 0.30 at ~$3000 -> 1bp relative (more realistic than a fixed 0.30 when gold was $500)
SPECS["xauusd"].update(spread=0.15, slip=0.03, rel_spread=0.00005, rel_slip=0.00001)  # 0.35 at $4000
# quote-currency -> USD conversion: (pair, invert)
CONV = {"JPY": ("usdjpy", True), "CHF": ("usdchf", True), "CAD": ("usdcad", True), "GBP": ("gbpusd", False),
        "AUD": ("audusd", False), "NZD": ("nzdusd", False)}
COMM_RATE = 0.000035  # $3.50 per $100k notional per side ($7 round turn)

HTF_OF = {"1H": ["4H", "1D"], "4H": ["1D", "1W"]}
TF_HOURS = {"1H": 1, "2H": 2, "4H": 4, "8H": 8, "12H": 12, "1D": 24, "1W": 168}

DEFAULT = dict(
    mode=1, wait=12, tol=0.22, min_touch=3, K=12, min_span=5, brk_atr=0.0,
    piv_l=5, piv_r=5, atr_n=14,
    sl_buf=0.2, min_sl_atr=0.0, max_sl_atr=1e9, safety_gap=3, safety_adjust=False, use_safety=True,
    tp_r=0.0, be_r=0.0, use_bias=False, need_confirm_candle=True,
    risk=0.01, equity0=10000.0, max_line_age=10**9,
    p1_r=0.0, p1_frac=0.5, trend_filter="none",
)

_cache = {}


def load(sym, tf):
    key = (sym, tf)
    if key in _cache:
        return _cache[key]
    if tf == "1W":
        d = load(sym, "1D").copy()
        df = d.resample("W-SUN", label="left", closed="left").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    else:
        df = pd.read_parquet(os.path.join(DATA, f"{sym}_{tf}.parquet"))
    _cache[key] = df
    return df


def conv_series(sym, tf, df):
    q = SPECS[sym]["quote"]
    if q == "USD":
        return np.ones(len(df))
    pair, inv = CONV[q]
    x = load(pair, tf)["close"].reindex(df.index).ffill().bfill().values
    return 1.0 / x if inv else x


def cost_arrays(sym, df):
    """Per-bar spread and slippage in price units (absolute, or relative to price)."""
    sp = SPECS[sym]
    c = df["close"].values.astype(np.float64)
    spr = np.full(len(c), sp["spread"]) + sp.get("rel_spread", 0.0) * c
    slp = np.full(len(c), sp["slip"]) + sp.get("rel_slip", 0.0) * c
    return spr, slp


def _arrays(df, p):
    o, h, l, c = (df[k].values.astype(np.float64) for k in ("open", "high", "low", "close"))
    atr = atr_wilder(h, l, c, p["atr_n"])
    pl = find_pivots(l, p["piv_l"], p["piv_r"])
    ph = find_pivots(-h, p["piv_l"], p["piv_r"])
    return o, h, l, c, atr, pl, ph


def breakout_bias(sym, tf, p):
    """Top-down APPROXIMATION: direction of the last confirmed 3-touch trendline break on a
    higher timeframe (same detection rules). Returns Series indexed by HTF bar CLOSE time."""
    df = load(sym, tf)
    o, h, l, c, atr, pl, ph = _arrays(df, p)
    n = len(c)
    ones = np.ones(n, np.bool_)
    res = run(o, h, l, c, atr, np.ones(n), np.zeros(n, np.int64), pl, ph, p["piv_r"],
              0, 1, p["tol"], p["min_touch"], p["K"], p["min_span"], 0.0,
              0.2, 0.0, 1e9, 3, False, True, 0.0, 0.0, False, True,
              0.0, 0.0, 0.0, 0.01, 10000.0, 50, n, 10**9, ones, ones, 0.0, 0.5)
    brk = res[13]
    s = pd.Series(brk, index=df.index + pd.Timedelta(hours=TF_HOURS[tf]))  # available at bar close
    s = s.replace(0, np.nan).ffill().fillna(0).astype(int)
    return s


def trend_allow(sym, tf, df, kind):
    """MODIFICATION (not Tori): trend-alignment filter.
    'htf_ema'  : top timeframe (Daily for 1H, Weekly for 4H) close>EMA50>EMA200 for longs (mirror for shorts),
                 completed HTF bars only.
    'htf_ltf'  : htf_ema AND trading-timeframe EMA50 vs EMA200 agree with the trade direction."""
    n = len(df)
    if kind == "none":
        return np.ones(n, np.bool_), np.ones(n, np.bool_)
    from features import htf_map, ema
    top = "1D" if tf == "1H" else "1W"
    def trend(hd):
        cc = hd["close"].values
        e50 = ema(cc, 50); e200 = ema(cc, 200)
        return np.sign(cc - e50) + np.sign(e50 - e200)
    t = htf_map(sym, tf, top, trend)
    up = t >= 2; dn = t <= -2
    if kind == "htf_ltf":
        cc = df["close"].values
        e = np.sign(ema(cc, 50) - ema(cc, 200))
        up &= e > 0; dn &= e < 0
    return up.astype(np.bool_), dn.astype(np.bool_)


def bias_for(sym, tf, df, p, htfs):
    close_time = df.index + pd.Timedelta(hours=TF_HOURS[tf])
    out = None
    for htf in htfs:
        b = breakout_bias(sym, htf, p)
        # latest HTF bar whose close time <= this bar's close time
        idx = b.index.searchsorted(close_time, side="right") - 1
        arr = np.where(idx >= 0, b.values[np.clip(idx, 0, None)], 0)
        out = arr if out is None else np.where(out == arr, arr, 0)
    return out.astype(np.int64)


def backtest(sym, tf, params=None, start=None, end=None, htfs=None):
    p = dict(DEFAULT)
    if params:
        p.update(params)
    df = load(sym, tf)
    o, h, l, c, atr, pl, ph = _arrays(df, p)
    n = len(c)
    conv = conv_series(sym, tf, df)
    if p["use_bias"]:
        bias = bias_for(sym, tf, df, p, htfs or HTF_OF[tf])
    else:
        bias = np.zeros(n, np.int64)
    al, ash = trend_allow(sym, tf, df, p["trend_filter"])
    si = max(50, int(df.index.searchsorted(pd.Timestamp(start, tz="UTC")))) if start else 50
    ei = int(df.index.searchsorted(pd.Timestamp(end, tz="UTC"))) if end else n
    sp = SPECS[sym]
    res = run(o, h, l, c, atr, conv, bias, pl, ph, p["piv_r"],
              p["mode"], p["wait"], p["tol"], p["min_touch"], p["K"], p["min_span"], p["brk_atr"],
              p["sl_buf"], p["min_sl_atr"], p["max_sl_atr"], p["safety_gap"], p["safety_adjust"], p["use_safety"],
              p["tp_r"], p["be_r"], p["use_bias"], p["need_confirm_candle"],
              sp["spread"], sp["slip"], COMM_RATE, p["risk"], p["equity0"], si, ei, p["max_line_age"],
              al, ash, p["p1_r"], p["p1_frac"])
    (d, sig, ent, ex, ep, xp, sl, units, pnl, risk_usd, reason, eqa, eq, brk,
     lside, lia, lsl, ly0, llast, lbrk, p1bar, p1px) = res
    idx = df.index
    trades = pd.DataFrame(dict(
        dir=d, signal_time=idx[sig], entry_time=idx[ent], exit_time=idx[ex] + pd.Timedelta(hours=TF_HOURS[tf]) * 0,
        entry=ep, exit=xp, sl=sl, units=units, pnl=pnl, risk_usd=risk_usd,
        R=pnl / np.where(risk_usd > 0, risk_usd, np.nan), reason=reason, equity=eqa,
        bars=ex - ent, sig_bar=sig, entry_bar=ent, exit_bar=ex, line_side=lside, line_a=lia,
        line_slope=lsl, line_y0=ly0, line_last=llast, brk_bar=lbrk, p1_bar=p1bar, p1_px=p1px))
    equity = pd.Series(eq[si:ei], index=idx[si:ei])
    return dict(trades=trades, equity=equity, params=p, sym=sym, tf=tf,
                start=idx[si], end=idx[ei - 1], brk=brk)


SCORE_DOC = """Strategy Score (0-100) = 25*min(WinRate/50%,1) + 25*min(PF/2,1) + 25*min(20%/MaxDD,1)
                       + 25*min(TradesPerMonth/3,1); forced to 0 if Net P&L <= 0.
100 = every target met (WR>=50%, PF>=2, MaxDD<=20%, >=3 trades/month)."""


def metrics(r):
    t, eq = r["trades"], r["equity"]
    e0 = r["params"]["equity0"]
    n = len(t)
    start, end = r["start"], r["end"]
    years = max((end - start).days / 365.25, 1e-9)
    months = years * 12
    weeks = (end - start).days / 7
    final = eq.iloc[-1] if len(eq) else e0
    net = final - e0
    peak = eq.cummax()
    mdd = float(((peak - eq) / peak).max() * 100) if len(eq) else 0.0
    wins = int((t.pnl > 0).sum())
    losses = int((t.pnl <= 0).sum())
    gp = t.pnl[t.pnl > 0].sum()
    gl = -t.pnl[t.pnl <= 0].sum()
    pf = gp / gl if gl > 0 else (np.inf if gp > 0 else 0.0)
    wr = wins / n * 100 if n else 0.0
    cagr = ((final / e0) ** (1 / years) - 1) * 100 if final > 0 else -100.0
    tpm = n / months
    pf_c = min(pf, 99)
    score = 0.0
    if net > 0:
        score = (25 * min(wr / 50, 1) + 25 * min(pf_c / 2, 1) + 25 * min(20 / max(mdd, 1e-9), 1)
                 + 25 * min(tpm / 3, 1))
    return dict(Instrument=r["sym"].upper(), TF=r["tf"], Start=str(start.date()), End=str(end.date()),
                NetPnL=round(net, 2), TotalReturn=round(net / e0 * 100, 2), CAGR=round(cagr, 2),
                MaxDD=round(mdd, 2), Trades=n, Won=wins, Lost=losses,
                PerWeek=round(n / weeks, 3) if weeks else 0, PerMonth=round(tpm, 2),
                WinPct=round(wr, 2), PF=round(pf_c, 2), Score=round(score, 1),
                AvgWin=round(t.pnl[t.pnl > 0].mean(), 2) if wins else 0.0,
                AvgLoss=round(t.pnl[t.pnl <= 0].mean(), 2) if losses else 0.0,
                AvgR=round(t.R.mean(), 3) if n else 0.0)
