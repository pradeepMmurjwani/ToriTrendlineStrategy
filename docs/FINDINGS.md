# Tori Trendline V7 — Backtest findings (2026-12-01)

Data: BacktestData repo, Dukascopy 1m BID, 2005-01-02 → 2026-10-30. Risk is 1% per trade on $10k per instrument, with spread, slippage and commission included. Split: in-sample 2005–2018, out-of-sample 2019–2026. USOIL is not in the data repo.

## 1. First pass: XAUUSD, EURUSD, GBPJPY, USDCHF (1H, pooled)
| Version | Period | Trades/mo | Win % | PF | Worst DD |
|---|---|---|---|---|---|
| Tori B pullback (adjusted safety) | OOS | 12.4 | 28.6 | 0.87 | 29.6% |
| Tori A immediate (fixed safety) | OOS | 17.7 | 26.2 | 0.94 | 51.6% |
| MOD-B trend+scaleout | IS | 2.10 | 53.7 | 1.33 | 13.7% |
| MOD-B trend+scaleout | OOS | 2.24 | 56.7 | 1.37 | 6.1% |
| MOD-A trend+scaleout | OOS | 4.35 | 51.1 | 1.14 | 18.7% |

MOD-B rules:
- Tori's line detection, unchanged: pivots 5/5, ≥3 touches, 0.22 ATR tolerance, close breakout.
- Pullback retest within 12 bars, with a confirmation candle.
- Swing stop plus 0.2 ATR.
- Trend filter (an approximation): Daily close > EMA50 > EMA200, and 1H EMA50 > EMA200 (mirrored for shorts).
- Exit: 50% off at 1R, then stop to breakeven, then the rest at 3R.

Parameter tuning (pivots 3/5/8, tolerance 0.15/0.22/0.30, retest window 3/6/9/12, touches 3/4, breakout buffer) did not beat the spec defaults out of sample.

## 2. All 11 forex pairs
Pairs: EURUSD, GBPUSD, USDJPY, USDCHF, USDCAD, AUDUSD, NZDUSD, EURGBP, GBPJPY, GBPCHF, CHFJPY.

| Version (11 pairs pooled) | Period | Trades/mo | Win % | PF | Worst DD |
|---|---|---|---|---|---|
| MOD-B 1H | IS | 5.8 | 51.0 | 1.06 | 18.1% |
| MOD-B 1H | OOS | 6.1 | 50.4 | 1.02 | 20.5% |
| MOD-A 1H | OOS | 12.1 | 49.2 | 0.93 | 27.3% |
| Tori B 1H (unmodified) | OOS | 34.1 | 28.8 | 0.83 | 34.0% |
| MOD-B 4H | OOS | 1.7 | 45.8 | 0.72 | 8.9% |

- MOD-B is roughly break-even across all pairs. The PF 1.37 from the first pass came mostly from which 4 instruments were picked.
- Only GBPUSD (PF 1.40 IS / 1.77 OOS) and GBPJPY (1.66 / 1.10) were positive in both periods. Picking pairs after the fact is cherry-picking.

## 3. Unrestricted rule search (target WR > 50% and PF > 1.5)
- Scope: 12 symbols (11 FX + XAUUSD), 1H and 4H, immediate and pullback entries, about 54k setups.
- Every combination was tried of up to 3 filters from 22: trend at three timeframes, ADX, volatility, session, weekday, touches, line length, momentum, retest speed and stop size.
- Each combination was tried with 3 stop types and 12 exit types: fixed R, scale-outs, ATR trails and time stops. That is about 260k rule sets.
- Selection was done on 2005–2014 and confirmed on 2015–2018. 2019–2026 was looked at once, after selection.
- 60 rule sets passed both 2005–14 and 2015–18, all of them 4H pullback entries in the trend direction. The best was trend aligned + ADX < 20, with 50% off at 0.7R and the runner trailed by 3 ATR: PF 1.85 / 1.80, WR 73% / 70%.
- **On 2019–2026, none of the 60 met the target. 55 lost money.** The median PF was 0.80 and the best was 1.17. The top pick went from PF 1.85 to 0.87.
- Raw output: `research/big_search.csv`.

## Conclusions
- Unmodified Tori breakout has no edge, on either timeframe or in either version.
- Fixed-safety-line rows can show PF > 2 over the full period. This is an artefact: a 2005 gold long was never closed because the fixed line was nearly flat.
- On the first 4 instruments, MOD-B 1H met WR ≥ 50%, DD ≤ 20% and about 2 trades/month, but not PF ≥ 2. It is roughly break-even across all pairs.
- 4H has no stable out-of-sample edge.
- Passing two periods out of 260k tries is luck. The trendline-breakout signal has no robust edge in FX or gold on 1H or 4H after costs.
