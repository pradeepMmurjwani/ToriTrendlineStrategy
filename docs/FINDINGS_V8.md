# Tori Trendline V8: optimisation against the five targets (2026-12-04)

**Targets:** win rate ≥ 50%, profit factor ≥ 2.0, at least 2 trades a week, CAGR ≥ 20%, max drawdown < 20%.
**Markets:** gold (XAUUSD), platinum (XPTUSD), ETH (ETHUSD) and 13 FX pairs: EURUSD, GBPUSD, USDJPY, USDCHF, USDCAD, AUDUSD, NZDUSD, EURGBP, GBPJPY, GBPCHF, CHFJPY, EURAUD and EURNZD.
**Data:** Dukascopy 1-minute BID data, ending 2026-12-03, resampled to 1H/2H/4H/8H/1D.
* FX and gold start in 2006.
* ETH starts in August 2017.
* **Platinum starts only in November 2021.**

**Split:** rules and markets are chosen on in-sample data (IS, 2006–2018) and checked on out-of-sample data (OOS, 2019–2026). Every number below is net of spread, slippage and commission. Platinum costs 0.15% spread and ETH 0.06%. Gold costs 0.15 + 0.5 bp.

## Bottom line
**All five targets were not met together in any honest configuration.** The closest result is the **recommended V8 book**:

| Recommended book, 1% risk | Trades/week | Win % | PF | CAGR | Max DD | Targets met |
|---|---|---|---|---|---|---|
| Out-of-sample 2019–2026 | 0.98 ❌ | 58.4 ✅ | 2.21 ✅ | 22.3% ✅ | 17.7% ✅ | **4 / 5** |
| In-sample 2006–2018 | 1.36 ❌ | 57.8 ✅ | 1.50 ❌ | 17.2% ❌ | 25.1% ❌ | 1 / 5 |
| Full 2006–2026 | 1.21 ❌ | 58.0 ✅ | 1.96 ❌ | 19.0% ❌ | 27.5% ❌ | 1 / 5 |
| Recent 2024–2026 | 1.26 ❌ | 65.3 ✅ | 2.55 ✅ | 43.0% ✅ | 12.4% ✅ | 4 / 5 |

There is a firm trade-off between **trade frequency and profit factor**. The edge is real in gold, and partly in USDJPY and ETH. The other markets add trades but bring PF down toward 1. Every way of getting more trades that was tried lowered PF below 2: more markets, 1H streams, more pivot sizes and pullback entries. The full table is in `results_v8/frontier.csv`:

| Variation (OOS 2019–2026, 1% risk) | Trades/wk | Win % | PF | CAGR | DD |
|---|---|---|---|---|---|
| All 16 markets, no gate (plain V8 rules) | 9.6 | 47.8 | 0.87 | −27.8% | 94% |
| All 16 markets, walk-forward gate | 1.18 | 57.4 | 1.98 | 23.2% | 21.4% |
| Gold + Platinum + ETH, gated | 0.63 | 60.5 | 2.95 | 21.7% | 13.1% |
| Gold + Platinum + ETH + USDJPY, gated | 0.87 | 60.7 | 2.51 | 24.1% | 14.6% |
| Same 4 markets + 1H, pivots 2/3/5, both entry types | 1.99 | 54.2 | 1.54 | 28.5% | 33.1% |
| **Recommended**: markets picked on IS data + XPT/ETH | 0.98 | 58.4 | 2.21 | 22.3% | 17.7% |

## Default since the BTC update: recommended book + BTC at 0.7% risk
BTC is outside the original list. It was added because it behaves like gold, and it is the only addition that raised trade frequency without pulling PF well below 2. BTC data starts in 2017, so the gate first opens for it around 2021.

| Recommended + BTC, 0.7% risk | Trades/week | Win % | PF | CAGR | Max DD | Targets met |
|---|---|---|---|---|---|---|
| Out-of-sample 2019–2026 | 1.70 ❌ | 54.9 ✅ | 1.99 ❌ (just under 2) | 25.8% ✅ | 16.5% ✅ | **3 / 5** |
| In-sample 2006–2018 | 1.40 ❌ | 57.5 ✅ | 1.48 ❌ | 12.0% ❌ | 18.4% ✅ | 2 / 5 |
| Full 2006–2026 | 1.52 ❌ | 56.4 ✅ | 1.87 ❌ | 17.1% ❌ | 26.1% ❌ | 1 / 5 |
| Recent 2024–2026 | 1.88 ❌ | 61.1 ✅ | 2.18 ✅ | 41.7% ✅ | 13.4% ✅ | 4 / 5 |

* BTC took 322 trades and made +$51.7k: 50% wins, avg +0.35R.
* Compared with the book without BTC (2019–2026), trades rise from 0.98 to 1.70 a week and CAGR from 22% to 26%. PF moves from 2.21 to 1.99.
* At 1% risk, CAGR is 36% but DD is 22.8%, so 0.7% is the highest round risk level that keeps OOS DD under 20%.
* Run without BTC: `python v8_strategy.py ../results_v8 recommended 0.01`.

## V8 rules (`src/v8_strategy.py`)
1. **Line detection (Tori):**
   * pivots of 3 or 5 bars;
   * at least 3 wick touches within 0.22 ATR;
   * no pierce, and the line must not already be broken.
2. **Entry:** a close beyond the line, entered at the next open (immediate version).
3. **Trend filter (MOD):** trade only with the completed **Daily** trend. For a long: close > EMA50 > EMA200. A short mirrors this.
4. **Stop (MOD):** 2 × ATR(14) from the signal close. This replaced the swing stop, which was too variable.
5. **Exit (MOD):**
   * take ⅓ off at +1R and move the stop to breakeven;
   * trail the rest by 3 × ATR from the best close.
6. **Streams:** each market × timeframe (2H, 4H, 8H) × pivot size (3, 5) is an independent stream with at most one position.
7. **Walk-forward gate (MOD):** a stream may take a trade only when its own ungated "shadow" trades from the last 4 years number at least 12 and have **PF ≥ 2**. Only trades already closed are counted, so the gate never looks ahead.
8. **Portfolio:** one account, risking 1% of closed equity per trade, with at most 8 trades open at once. Drawdown is marked to market daily.
9. **Market selection:**
   * markets whose gated book made money in 2006–2018: XAUUSD, USDJPY, EURUSD, NZDUSD, GBPJPY, GBPUSD and USDCHF;
   * plus XPTUSD and ETHUSD, which have no in-sample history to judge.
   * Platinum's gate never opened: its best trailing PF was 1.6. It took **0 trades**.

## What was learned
* **The trendline signal has no edge on its own.**
  * Pooled across all 16 markets, every timeframe and exit gives PF ≈ 0.9–1.1. This confirms the V7 result.
  * A pooled search tried about 590k combinations of filters and exits. 1,847 of them passed in-sample (WR ≥ 50%, PF ≥ 1.3). None of those passed out-of-sample (WR ≥ 50%, PF ≥ 2).
* **Gold is the exception.** With the daily trend filter, gold works on 2H, 4H and 8H with one uniform rule, and neighbouring parameters work too, so it is not a knife-edge fit:
  * 4H: IS PF 2.1, OOS PF 3.3;
  * 2H: IS PF 2.0, OOS PF 1.9;
  * 8H: OOS PF 2.9.
  * But one gold stream makes only about 10–15 trades a year.
* **The gold settings do not carry over to other markets.**
  * 71 gold-selected configs, out-of-sample: ETH median PF 1.06, platinum 0.79, EURUSD 0.87.
  * USDJPY: 1.39.
  * BTC, outside your list, behaves like gold (OOS PF 1.6–2.6). Adding it gives about 1.9 trades a week, but PF drops to 1.86 and DD to 25%.
* **Platinum:**
  * on 4H it mostly lost money: PF 0.3–1.1 across settings;
  * on 1D it was positive but had too few trades to trust.
  * The gate never opened for it, so it took 0 trades. Its streams did build up enough trades to be judged (13–74). The best trailing PF any stream reached was 1.6, which is below the 2.0 bar.
  * Under the V8 rules without the gate, it made 253 trades from 2021 to 2026: 48% wins, PF 0.67, −44R. Every year after 2021 lost money.
* **ETH:**
  * the 1D breakout makes money (PF 2–3, 10–30 trades);
  * 1H/2H are weaker (PF 1.1–1.3);
  * it contributes about +21k in the recommended book.
* **The walk-forward gate is the most useful change.** It turns the "all markets" book from PF 0.87 to 1.98 out-of-sample with no hindsight. The 2006–2018 period is weaker (PF 1.28–1.5).

## Honest caveats
* The V8 rule design was iterated in this session while out-of-sample results were visible. The 2019–2026 numbers are therefore **not a clean blind test**. Treat 4/5 OOS as optimistic. The in-sample row, at 1/5, is the conservative view.
* 2019–2026 was a strong period for gold. Gold produces most of the profit: +254k of +312k over the full period.
* Spreads are fixed, and news or rollover spikes are not modelled. Platinum and ETH costs are estimates.

## How to reproduce
```bash
cd src
python prepare_data.py <BacktestData path> ../../data xauusd xptusd ethusd btcusd eurusd gbpusd usdjpy usdchf usdcad audusd nzdusd eurgbp gbpjpy gbpchf chfjpy euraud eurnzd
TORI_DATA=../../data python v8_strategy.py ../results_v8                      # default: recommended+btc, 0.7% risk
TORI_DATA=../../data python v8_strategy.py ../results_v8 recommended 0.01   # without BTC
TORI_DATA=../../data python v8_frontier.py ../results_v8                    # trade-off table
```
* Research scripts: `v8_build.py` builds the setup dataset; `v8_lab.py` does setups and labelling.
