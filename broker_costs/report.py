"""Results after the real cost of two brokers: Exness Standard and FundingPips 2 Step Flex (swing + swap-free).

  python broker_costs/report.py        (run it again after any script that rewrites README.md)

Reads trades.csv (every trade with its result in R after each broker's cost), fundingpips_and_growth.csv and config.json
in this folder. Writes yearly.csv and yearly.png, and replaces the marked blocks in the README.
R = profit or loss divided by the amount risked. Drawdown uses closed trades.
"""
import json, os, re
import numpy as np, pandas as pd, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
HERE = os.path.dirname(os.path.abspath(__file__)); README = os.path.join(os.path.dirname(HERE), "README.md"); START = 5000.0
BROKERS = (("exness_R", "Exness Standard"), ("fundingpips_R", "FundingPips"))


def account(t, col, c):
    """Compounding account. Exits are booked before entries at the same minute."""
    t = t[t.entry_time >= c["start"]].reset_index(drop=True); bal = peak = START; op, rows = {}, []; risk = c["risk_pct"] / 100; R = (t[col]).to_numpy(); w = t["size"].to_numpy(); sym = t.symbol.to_numpy()
    ev = sorted([(e, 1, i) for i, e in enumerate(t.entry_time)] + [(x, 2 if x <= t.entry_time[i] else 0, i) for i, x in enumerate(t.exit_time)])
    for ts, kind, i in ev:
        if kind == 1:
            r = risk * bal * (.5 if c["cut_risk_after_4pct_drawdown"] and bal < peak * .96 else 1)
            if not c["max_open_risk_units"] or (sum(op.values()) + r <= c["max_open_risk_units"] * risk * bal + 1e-9 and sum(sym[j] == sym[i] for j in op) < c["max_per_symbol"]): op[i] = r
        elif i in op: bal += op.pop(i) * w[i] * R[i]; peak = max(peak, bal); rows.append((ts.year, w[i] * R[i], bal))
    return pd.DataFrame(rows, columns=["year", "R", "balance"])


def stat(r):
    r = np.asarray(r, float); l = -r[r < 0].sum(); win = (r > 0).mean() * 100 if len(r) else 0; pf = r[r > 0].sum() / l if l > 0 else np.nan
    return dict(trades=len(r), won=int((r > 0).sum()), lost=int((r <= 0).sum()), win=win, pf=pf, score=win * pf)


def dd(b): b = np.asarray(b, float); return (b / np.maximum.accumulate(b) - 1).min() * 100
def usd(v): return f"${v:,.0f}"
def pct(v, d=1): return f"{v:+.{d}f}%".replace("-", "−")
def neg(v, d=1): return f"{v:.{d}f}%".replace("-", "−")
def sc(v): return "–" if v != v else ("🟢 " if v >= 100 else "🔴 ") + f"{v:.1f}"
def mon(v): return "not reached" if not np.isfinite(v) else f"{v:.0f} months"


def build(c, t, ch, suffix=""):
    END = pd.Timestamp(c["end"]); y0 = pd.Timestamp(c["start"]); yrs = (END - y0).days / 365.25; A = {k: account(t, k, c) for k, _ in BROKERS}; Y = []; S = {}
    for k, name in BROKERS:
        a = A[k]; e = a.balance.iloc[-1]; S[k] = dict(end=e, cagr=((e / START) ** (1 / yrs) - 1) * 100, dd=dd(np.r_[START, a.balance]), wk=len(a) / yrs / 52.1775, mo=len(a) / yrs / 12, **stat(a.R)); b = START
        for y in range(y0.year, END.year + 1):
            g = a[a.year == y]; e = g.balance.iloc[-1] if len(g) else b; Y.append(dict(broker=name, year=y, start=b, end=e, return_pct=(e / b - 1) * 100, max_dd_pct=dd(np.r_[b, g.balance]), **stat(g.R))); b = e
    Y = pd.DataFrame(Y); Y.round(3).to_csv(os.path.join(HERE, f"yearly{suffix}.csv"), index=False); chart(Y, c, suffix); return S, Y


def chart(Y, c, suffix):
    END = pd.Timestamp(c["end"])
    INK, MU, GR = "#2b2b2b", "#6b6b6b", "#e6e6e3"; f, ax = plt.subplots(2, 1, figsize=(13, 8.4), sharex=True); n = Y.year.nunique()
    lo, hi = Y.return_pct.min(), Y.return_pct.max(); span = max(hi, 0) - min(lo, 0)
    for a, (k, name) in zip(ax, BROKERS):
        q = Y[Y.broker == name]; v = q.return_pct.to_numpy(); x = np.arange(n); bars = a.bar(x, v, width=.72, color=["#1baf7a" if z >= 0 else "#d03b3b" for z in v])
        for b, z in zip(bars, v): a.annotate(pct(z), (b.get_x() + b.get_width() / 2, z), xytext=(0, 4 if z >= 0 else -14), textcoords="offset points", ha="center", color=INK, fontsize=10 if n < 14 else 8.6)
        a.axhline(0, color=MU, lw=1); a.set_ylim(min(lo, 0) - span * .1, max(hi, 0) + span * .1); a.spines[["top", "right"]].set_visible(False); a.spines[["left", "bottom"]].set_color(GR); a.tick_params(colors=MU, labelbottom=True); a.grid(axis="y", color=GR); a.set_axisbelow(True)
        a.set_xticks(x, [str(z) if z < END.year else f"{z}*" for z in q.year]); a.set_ylabel("Profit or loss in the year (%)", color=MU); up = int((v > 0).sum()); a.set_title(f"{name} costs, {c['risk_pct']:g}% risk per trade: {up} of {n} years in profit", loc="left", color=INK, fontsize=13)
    f.text(.01, .005, f"{c['title']}. Green = profit, red = loss. * {END.year} to {c['last_data']}.", color=MU, fontsize=9.5); f.tight_layout(rect=(0, .02, 1, 1)); f.savefig(os.path.join(HERE, f"yearly{suffix}.png"), dpi=130); plt.close(f)


def results_block(c, S, Y, h, suffix=""):
    END = pd.Timestamp(c["end"])
    o = [f"{h} Results with real broker costs ({c['start'][:4]} – {c['last_data']} {END.year}, {c['risk_pct']:g}% risk, $5,000 start)", "", "| Broker costs | Total trades | Avg trades per week | Avg trades per month | Win percentage | Profit factor | Strategy score | CAGR | Max drawdown | End balance |", "|---|---|---|---|---|---|---|---|---|---|"]
    for k, n in BROKERS: s = S[k]; o.append(f"| **{n}** | {s['trades']:,} | {s['wk']:.2f} | {s['mo']:.1f} | {s['win']:.1f}% | {s['pf']:.2f} | {sc(s['score'])} | {neg(s['cagr'])} | {neg(s['dd'])} | {usd(s['end'])} |")
    o += ["", "Win percentage counts trades that made money after costs. Strategy score = win percentage × profit factor (target 100). Drawdown is on closed trades.", "", f"{h}# Profit or loss in every year", "", f"![Profit or loss in every year](broker_costs/yearly{suffix}.png)", "",
          "| Year | Trades | Win percentage | Profit factor | Exness: return | Exness: profit or loss | FundingPips: return | FundingPips: profit or loss | Strategy score (Exness) |", "|---|---|---|---|---|---|---|---|---|"]
    a, b = (Y[Y.broker == n].set_index("year") for _, n in BROKERS); m = lambda r: ("+" if r.end >= r.start else "−") + usd(abs(r.end - r.start))
    for y in a.index:
        p, q = a.loc[y], b.loc[y]; lab = f"{y} (to {c['last_data']})" if y == END.year else y
        o.append(f"| {lab} | {int(p.trades)} | " + ("– | – |" if not p.trades else f"{p.win:.1f}% | {'–' if p.pf != p.pf else f'{p.pf:.2f}'} |") + f" {'🟢' if p.return_pct > 0 else '🔴' if p.return_pct < 0 else '⚪'} {pct(p.return_pct)} | {m(p)} | {'🟢' if q.return_pct > 0 else '🔴' if q.return_pct < 0 else '⚪'} {pct(q.return_pct)} | {m(q)} | {sc(p.score)} |")
    return o


def plan_block(c, ch, h):
    o = [f"{h} FundingPips 2 Step Flex: would it pass?", "", "Rules used: 10% profit in phase 1, 8% in phase 2, 4% daily loss (open trades included, day starts at 17:00 New York), 12% maximum loss, no time limit. One attempt was started every week from January 2018 to December 2024 and followed until it passed or failed.", "",
         "| Risk per trade | Passed | Failed | Still running at the end | Typical time to pass both phases | Fast (1 in 10) | Slow (9 in 10) |", "|---|---|---|---|---|---|---|"]
    for r in ch[(ch.kind == "fp") & (ch.edge == "full")].itertuples(): o.append(f"| {r.risk:g}% | {r.passed:.0f}% | {r.failed:.0f}% | {r.running:.0f}% | {mon(r.med)} | {mon(r.fast)} | {mon(r.slow)} |")
    half = ch[(ch.kind == "fp") & (ch.edge == "half")]
    if len(half) and c["show_half_edge"]:
        o += ["", "**If the strategy is only half as good live as in this backtest:**", "", "| Risk per trade | Passed | Failed | Still running | Typical time |", "|---|---|---|---|---|"] + [f"| {r.risk:g}% | {r.passed:.0f}% | {r.failed:.0f}% | {r.running:.0f}% | {mon(r.med)} |" for r in half.itertuples()]
    o += ["", f"**Verdict:** {c['verdict']}", "", "The weekly attempts overlap and share the same few good and bad years, so these percentages are rough. They are not a promise.", "", f"{h} Exness: how long to double the account?", "", "Attempts started every week from January 2018 to December 2022, profits left in the account.", "",
          "| Risk per trade | Typical time to double | Fast (1 in 10) | Slow (9 in 10) |" + (" If only half as good live |" if c["show_half_edge"] else ""), "|---|---|---|---|" + ("---|" if c["show_half_edge"] else "")]
    e = ch[ch.kind == "ex"]; hf = e[e.edge == "half"].set_index("risk")
    for r in e[e.edge == "full"].itertuples(): o.append(f"| {r.risk:g}% | {mon(r.med)} | {mon(r.fast)} | {mon(r.slow)} |" + (f" {mon(hf.med.get(r.risk, np.inf))} |" if c["show_half_edge"] else ""))
    return o + ["", "**With a small balance such as $200, use the Exness Standard Cent account.** On a normal Standard account the smallest gold trade (0.01 lot) in the combo portfolio risked about $44 on a typical 2026 trade, which is 22% of $200."] if c["small_account_note"] else o


def main():
    C = json.load(open(os.path.join(HERE, "config.json"))); txt = open(README, encoding="utf-8").read(); body = []; heads = []
    for c in C["accounts"]:
        s = c["file_suffix"]; t = pd.read_csv(os.path.join(HERE, f"trades{s}.csv"), parse_dates=["entry_time", "exit_time"]); ch = pd.read_csv(os.path.join(HERE, f"fundingpips_and_growth{s}.csv")); S, Y = build(c, t, ch, s); many = len(C["accounts"]) > 1
        h = "####" if many else "###"
        if many: body += [f"### {c['title']}", ""]
        body += results_block(c, S, Y, h, s) + [""] + plan_block(c, ch, h) + [""]; e, f = S["exness_R"], S["fundingpips_R"]
        heads.append(f"> | {c['title']} | {c['risk_pct']:g}% | {e['win']:.1f}% | {e['pf']:.2f} | {sc(e['score'])} | {neg(e['cagr'])} | {neg(e['dd'])} | {e['wk']:.2f} | {sc(f['score'])} |"); print(c["title"], {k: {a: round(float(b), 2) for a, b in v.items()} for k, v in S.items()})
    top = ["> **With real broker costs (updated 24 Dec 2026).** Full tables, a profit or loss bar chart for every year, and the FundingPips test: [Real broker costs](#real-broker-costs-exness-standard-and-fundingpips).", ">", "> | Account | Risk per trade | Win % (Exness) | PF (Exness) | Score (Exness) | CAGR | Max drawdown | Trades per week | Score (FundingPips) |", "> |---|---|---|---|---|---|---|---|---|"] + heads + [">", f"> {C['verdict_short']}"]
    cost = ["## Real broker costs: Exness Standard and FundingPips", "", C["intro"], "", "| Market | Exness Standard (spread, no commission) | FundingPips commission | FundingPips spread | FundingPips total |", "|---|---|---|---|---|"] + C["cost_rows"] + [""] + C["cost_notes"] + [""]
    blk = lambda n, x: f"<!-- {n}:start (written by broker_costs/report.py) -->\n" + "\n".join(x).rstrip() + f"\n<!-- {n}:end -->\n"
    for n in ("broker-top", "broker-costs"): txt = re.sub(rf"<!-- {n}:start.*?<!-- {n}:end -->\n\n?", "", txt, flags=re.S)
    i = txt.index("\n", txt.index("# ")) + 1; txt = txt[:i] + "\n" + blk("broker-top", top) + "\n" + txt[i:].lstrip("\n")
    j = min(m.start() for m in (re.search(r"^## ", txt, re.M), re.search(r"^<details", txt, re.M)) if m); txt = txt[:j] + blk("broker-costs", cost + body) + "\n" + txt[j:]
    open(README, "w", encoding="utf-8").write(txt)


if __name__ == "__main__": main()
