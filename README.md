# Tori Three-Touchpoint Trendline Strategy — Python backtest (V7)

<!-- broker-top:start (written by broker_costs/report.py) -->
> **With real broker costs (updated 1 Jan 2027).** Full tables and a profit or loss bar chart for every year: [Real broker costs](#real-broker-costs-exness-standard).
>
> | Account | Risk per trade | Win % (Exness) | PF (Exness) | Score (Exness) | CAGR | Max drawdown | Trades per week |
> |---|---|---|---|---|---|---|---|
> | MOD-B trend + scale-out, 1H, 12 markets | 1% | 51.4% | 1.15 | 🔴 59.0 | 5.0% | −20.6% | 1.48 |
>
> Not suitable. This is the best modified version, and its profit factor is only about 1.15 after costs.
<!-- broker-top:end -->

This project is a Python backtest of Tori's trendline breakout strategy. It covers both the immediate breakout entry and the breakout + pullback entry. It also includes the modifications that were tested and an unrestricted rule search. Every executed trade is drawn as a chart in a PDF.

> **Bottom line:** Tori's method, coded as fixed rules, shows **no edge** on 2005–2026 forex and gold data on 1H or 4H once costs are included. The best modified version is about break-even across all markets. On the original 4 instruments it reached a win rate of about 55% and PF of about 1.35. See [Results](#results) and [Verdict](#verdict).

---

<!-- broker-costs:start (written by broker_costs/report.py) -->
## Real broker costs: Exness Standard

Every trade was recalculated with the real costs of Exness Standard. **This section replaces the older cost assumptions.** The other tables in this README still use the costs written next to them.

| Market | Exness Standard (spread, no commission) |
|---|---|
| GBPJPY | 2.2 pips (est.) |
| CHFJPY | 2.5 pips (est.) |
| GBPCHF | 2.5 pips (est.) |
| USDJPY | 1.1 pips (est.) |
| EURGBP | 1.2 pips (est.) |
| USDCAD | 1.6 pips (est.) |
| USDCHF | 1.3 pips (est.) |
| NZDUSD | 1.4 pips (est.) |
| Gold (XAUUSD) | $0.35 |
| EURUSD | 0.8 pips |
| AUDUSD | 1.2 pips (est.) |
| GBPUSD | 1.1 pips (est.) |

* **Exness Standard:** no commission. The gold figure is the top of the typical $0.20 – $0.35 range. Rows marked *est.* are estimates; compare them with the live spread in MT5.
* **Not included:** slippage and Exness swap.

### Results with real broker costs (2005 – 30 Oct 2026, 1% risk, $5,000 start)

| Broker costs | Total trades | Avg trades per week | Avg trades per month | Win percentage | Profit factor | Strategy score | CAGR | Max drawdown | End balance |
|---|---|---|---|---|---|---|---|---|---|
| **Exness Standard** | 1,680 | 1.48 | 6.4 | 51.4% | 1.15 | 🔴 59.0 | 5.0% | −20.6% | $14,380 |

Win percentage counts trades that made money after costs. Strategy score = win percentage × profit factor (target 100). Drawdown is on closed trades.

#### Profit or loss in every year

![Profit or loss in every year](broker_costs/yearly.png)

| Year | Trades | Win percentage | Profit factor | Exness: return | Exness: profit or loss | Strategy score |
|---|---|---|---|---|---|---|
| 2005 | 88 | 48.9% | 0.75 | 🔴 −10.8% | −$540 | 🔴 36.9 |
| 2006 | 77 | 50.6% | 1.12 | 🟢 +3.8% | +$168 | 🔴 56.6 |
| 2007 | 110 | 59.1% | 1.58 | 🟢 +28.0% | +$1,297 | 🔴 93.2 |
| 2008 | 98 | 61.2% | 1.86 | 🟢 +36.3% | +$2,153 | 🟢 113.7 |
| 2009 | 69 | 44.9% | 0.69 | 🔴 −11.3% | −$910 | 🔴 31.1 |
| 2010 | 75 | 56.0% | 1.44 | 🟢 +14.4% | +$1,035 | 🔴 80.5 |
| 2011 | 76 | 55.3% | 1.48 | 🟢 +16.8% | +$1,375 | 🔴 81.7 |
| 2012 | 51 | 45.1% | 0.97 | 🔴 −1.3% | −$126 | 🔴 43.6 |
| 2013 | 72 | 48.6% | 0.99 | 🔴 −1.0% | −$96 | 🔴 48.0 |
| 2014 | 76 | 46.1% | 1.06 | 🟢 +1.8% | +$164 | 🔴 48.8 |
| 2015 | 73 | 49.3% | 0.97 | 🔴 −1.4% | −$133 | 🔴 48.0 |
| 2016 | 67 | 46.3% | 0.98 | 🔴 −1.3% | −$124 | 🔴 45.4 |
| 2017 | 66 | 43.9% | 0.89 | 🔴 −4.6% | −$427 | 🔴 39.0 |
| 2018 | 63 | 60.3% | 1.68 | 🟢 +17.5% | +$1,545 | 🟢 101.6 |
| 2019 | 75 | 46.7% | 0.91 | 🔴 −4.1% | −$425 | 🔴 42.4 |
| 2020 | 66 | 50.0% | 0.97 | 🔴 −1.3% | −$125 | 🔴 48.6 |
| 2021 | 78 | 56.4% | 1.60 | 🟢 +21.2% | +$2,089 | 🔴 90.1 |
| 2022 | 103 | 54.4% | 1.37 | 🟢 +17.4% | +$2,070 | 🔴 74.2 |
| 2023 | 78 | 44.9% | 0.84 | 🔴 −7.3% | −$1,026 | 🔴 37.6 |
| 2024 | 82 | 53.7% | 1.39 | 🟢 +15.0% | +$1,940 | 🔴 74.4 |
| 2025 | 66 | 51.5% | 1.02 | 🟢 +0.2% | +$27 | 🔴 52.5 |
| 2026 (to 30 Oct) | 71 | 46.5% | 0.92 | 🔴 −3.7% | −$549 | 🔴 42.6 |

### Exness: how long to double the account?

Attempts started every week from January 2018 to December 2022, profits left in the account.

| Risk per trade | Typical time to double | Fast (1 in 10) | Slow (9 in 10) |
|---|---|---|---|
| 0.5% | not reached | not reached | not reached |
| 1% | not reached | not reached | not reached |
| 1.5% | not reached | 67 months | not reached |
| 2% | 56 months | 29 months | not reached |
| 3% | 34 months | 15 months | not reached |

**With a small balance such as $200, use the Exness Standard Cent account.** On a normal Standard account the smallest gold trade (0.01 lot) in the combo portfolio risked about $44 on a typical 2026 trade, which is 22% of $200.
<!-- broker-costs:end -->

## Repository layout
| Path | Contents |
|---|---|
| `src/` | All Python code. The main entry points are `prepare_data.py`, `run_all.py` and `trade_charts.py`. |
| `results/` | Required results table for 12 markets × 2 timeframes × 10 variations × 4 periods; pooled portfolio table; yearly and monthly returns; trade statistics; trade logs; equity curves. |
| `charts/MOD-B/` | **One page per trade** for the best modified version, one PDF per market and timeframe (2,151 trades). |
| `charts/TORI-B/` | One page per trade for Tori's original pullback version (adjusted safety line). |
| `research/` | Raw output of the parameter and rule searches (CSV). |
| `docs/FINDINGS.md` | Narrative summary of every test and conclusion. |

## How to run
```bash
pip install -r requirements.txt
git clone https://github.com/pradeepMmurjwani/BacktestData   # 1-minute data (large)
cd src
python prepare_data.py ../BacktestData data xauusd eurusd gbpusd usdjpy usdchf usdcad audusd nzdusd eurgbp gbpjpy gbpchf chfjpy
python run_all.py ../results xauusd,eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,eurgbp,gbpjpy,gbpchf,chfjpy
python trade_charts.py "MOD-B trend+scaleout" ../charts/MOD-B              # trade-by-trade PDFs
python trade_charts.py "TORI-B pullback w12 (adjusted safety)" ../charts/TORI-B
```
* Converting the data takes about 1 minute per market. `run_all.py` takes about 2 minutes. Charts take about 3 minutes per 2,000 trades.
* Research scripts, which were used to discover and reject rules: `explore.py`, `research.py`, `analyze.py`, `partial_study.py`, `combo_study.py`, `param_study.py`, `port_grid.py`, `big_build.py` and `big_search.py`.

## Data
* Source: [BacktestData](https://github.com/pradeepMmurjwani/BacktestData), Dukascopy **1-minute BID** data, **2005-01-02 → 2026-10-30**. The 2026 files are named "-11-24", but the data in them ends on 30 Oct.
* Bars are resampled to 1H, 4H, 1D and 1W, aligned to UTC.
* Weekdays with no data: 2 per FX pair (5 for one pair) and 21 for XAUUSD.
* **USOIL is not in the data repo and was not tested.**
* P&L in JPY, CHF, CAD and GBP is converted to USD using USDJPY, USDCHF, USDCAD and GBPUSD.

## Strategy rules as implemented (`src/engine.py`)
No lookahead: every decision at bar *t* uses only bars ≤ *t*. Orders are filled at the open of the next bar.

**Tori's method**
1. **Swings:** pivot highs and lows of 5 bars left and 5 bars right. A pivot is usable only once it is confirmed, 5 bars later.
2. **Trendlines (Ray):** every pair (A, B) among the last 12 confirmed pivots is tried. A line is valid when:
   * it has **≥ 3 wick touches** within **0.22 ATR**;
   * no candle has pierced it by more than that tolerance;
   * it has not already been broken by a close.

   This search includes steeper lines where the previous point B becomes the new point A. The line kept is the one with the most recent touch, then the most touches, then the steepest.
3. **Breakout:** a candle must **close** beyond the line. A break of a descending line is a BUY setup; a break of an ascending line is a SELL setup.
4. **Version A:** enter at the next open.
   **Version B:** within N bars (3, 6, 9 or 12), a candle's wick must retest the broken line within 0.22 ATR. That candle must close on the breakout side and be a confirmation candle (bullish for a BUY, bearish for a SELL). Entry is at the next open. The setup is cancelled if price closes back through the line or the window runs out.
5. **Stop:** beyond the most recent confirmed swing, plus 0.2 ATR. Position size risks **1% of current equity**, with the instrument's quote currency converted to USD.
6. **Safety line:** drawn before entry. It runs from the extreme point after the broken line's last touch to the steepest point no candle has pierced. The trade exits on a close through it, at the next open. There is no fixed take-profit. The protective stop always stays in place.
   * *Fixed* safety line: never redrawn.
   * *Adjusted* safety line: redrawn as previous B → new pivot whenever that gives a steeper valid line, using only past data.

**Execution model:** spread is paid on the ask side (XAU 0.30, EURUSD 0.8 pip, GBPUSD/EURGBP 1.2 pip, USDJPY 1.0 pip, GBPJPY 2.5, CHFJPY 2.5, GBPCHF 2.5, others 1.0–1.5). Slippage is added on market and stop fills. Commission is $3.50 per $100k per side. A stop that gaps through fills at the open. Only one position per instrument at a time. If the stop and a target are touched in the same bar, the stop is assumed to fill first.

**Modifications — NOT taught by Tori (labelled `MOD-*`)**
* **Trend filter.** Longs only when the Daily bar (for 1H) or the Weekly bar (for 4H) has close > EMA50 > EMA200, *and* EMA50 > EMA200 on the trading timeframe. Shorts mirror this. Only completed higher-timeframe bars are used. This is an EMA *approximation* of the top-down analysis, not Tori's process.
* **Scale-out exit.** Close 50% at +1R and move the stop to breakeven. Close the remaining 50% at +3R. No safety line.

### Strategy Score
`Score = 25·min(WinRate/50%,1) + 25·min(PF/2,1) + 25·min(20%/MaxDD,1) + 25·min(TradesPerMonth/3,1)`. The score is 0 when net P&L ≤ 0. A score of 100 means every target is met (WR ≥ 50%, PF ≥ 2, DD ≤ 20%, ≥ 3 trades a month).

## Results
Split: in-sample (IS) 2005–2018, out-of-sample (OOS) 2019–2026. Each market starts with $10,000 at 1% risk. The full table for every market is in `results/summary_table.md` and `.csv`.

**Pooled across 12 markets (11 FX pairs + XAUUSD):**
| Variation | TF | Period | Trades/mo | Win % | PF | Worst DD |
|---|---|---|---|---|---|---|
| TORI-A immediate (fixed safety) | 1H | OOS | 57.3 | 24.8 | 0.81 | 64.4% |
| TORI-B pullback (adjusted safety) | 1H | IS | 35.2 | 30.0 | 0.89 | 46.5% |
| TORI-B pullback (adjusted safety) | 1H | OOS | 36.9 | 28.9 | 0.82 | 34.0% |
| TORI-B pullback (adjusted safety) | 4H | OOS | 11.5 | 28.0 | 0.71 | 23.3% |
| MOD-B trend+scaleout | 1H | IS | 6.3 | 51.7 | 1.13 | 18.1% |
| MOD-B trend+scaleout | 1H | OOS | 6.6 | 50.6 | 1.06 | 20.5% |
| MOD-B trend+scaleout | 4H | OOS | 1.8 | 45.8 | 0.73 | 8.9% |
| MOD-A trend+scaleout | 1H | OOS | 13.3 | 49.2 | 0.97 | 27.3% |

**MOD-B, 1H, full period, by market:**
* XAUUSD: PF 1.84, WR 58%
* GBPUSD: PF 1.54, WR 60%
* GBPJPY: PF 1.39, WR 58%
* NZDUSD: PF 1.22
* EURUSD, USDCHF, AUDUSD, GBPCHF: PF 1.0–1.1
* USDJPY, USDCAD: PF about 0.95
* CHFJPY: PF 0.76
* EURGBP: PF 0.58

## Verdict
1. **Unmodified Tori rules lose money after costs** in both versions, on both timeframes, in every period.
2. **The pullback entry (B) is not better than the immediate entry (A)** in the original rules. With the trend filter, B has a higher PF but takes fewer trades.
3. **The fixed safety line has an artefact.** It can show PF > 2 over the full period because a fixed rising line can be nearly flat. A 2005 gold long was never closed and rode the gold bull market to 2026.
4. **Unrestricted rule search** (see `docs/FINDINGS.md`):
   * About 260,000 rule sets were tried: filters × stops × exits, on 12 markets and 2 timeframes.
   * Each was selected on 2005–2014 and had to be confirmed on 2015–2018.
   * 60 rule sets passed both with **WR > 50% and PF > 1.5**.
   * **On 2019–2026, none of them did. 55 of the 60 lost money.**
5. Conclusion: as a mechanical rule set, this trendline breakout has no robust edge on these markets. The setup may still be useful when traded with discretion. The charts in `charts/` are meant for that kind of visual review.

## Charts
Each PDF starts with a summary page, then has **one page per executed trade** in time order:
* candles (BID, UTC);
* the broken ≥3-touch trendline;
* the breakout close (◆) and the retest/confirmation candle (○);
* entry (▲ / ▼) and the initial stop;
* for MOD-B, the +1R partial (★) and the +3R target;
* the exit (✖) and the reason for it.

The title is green for a win (P&L > 0) and red for a loss.

These are rendered from the backtest data. They are not TradingView screenshots.

## Not included / limitations
* There is no Pine Script indicator yet.
* USOIL was not tested because there is no data for it.
* Spreads are fixed. Real spreads were wider in 2005–2010 and around news events.
* Tori's top-down analysis is approximated with EMAs (in the MOD versions only). Drawing lines by hand is discretionary, and fixed rules can't fully reproduce that judgement.
