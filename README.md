# Tori Three-Touchpoint Trendline Strategy — Python backtest (V7)

This project is a Python backtest of Tori's trendline breakout strategy. It covers both the immediate breakout entry and the breakout + pullback entry. It also includes the modifications that were tested and an unrestricted rule search. Every executed trade is drawn as a chart in a PDF.

> **Bottom line:** Tori's method, coded as fixed rules, shows **no edge** on 2005–2026 forex and gold data on 1H or 4H once costs are included. The best modified version is about break-even across all markets. On the original 4 instruments it reached a win rate of about 55% and PF of about 1.35. See [Results](#results) and [Verdict](#verdict).

> **V8 update (2026-12-04):** I ran an optimisation against five targets: WR ≥ 50%, PF ≥ 2, ≥ 2 trades/week, CAGR ≥ 20% and DD < 20%. It covered gold, platinum, ETH and 13 FX pairs. The best honest book (`src/v8_strategy.py`) meets **4 of 5 targets in 2019–2026**: WR 58%, PF 2.21, CAGR 22% and DD 18%. It averages only ~1 trade a week. In 2006–2018 it met 1 of 5. Adding BTC (the default now, at 0.7% risk) raises this to 1.7 trades a week, with PF 1.99, CAGR 26% and DD 16.5% in 2019–2026. No configuration met all five. See [docs/FINDINGS_V8.md](docs/FINDINGS_V8.md) and `results_v8/`.

---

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
