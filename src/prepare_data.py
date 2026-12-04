"""Resample 1-minute BID CSVs (BacktestData repo) into 1H / 2H / 4H / 8H / 1D OHLC parquet files.

Usage: python prepare_data.py <data_root> <out_dir> [symbols...]
Bars are UTC-aligned. Empty periods (weekends/holidays) are dropped.
"""
import sys, glob, os
import pandas as pd

RULES = {"1H": "1h", "2H": "2h", "4H": "4h", "8H": "8h", "1D": "1D"}


def load_symbol(root, sym):
    files = sorted(glob.glob(os.path.join(root, sym, f"{sym}-m1-bid-*.csv")))
    parts = []
    for f in files:
        df = pd.read_csv(f, usecols=[0, 1, 2, 3, 4], dtype={"timestamp": "int64", "open": "float64",
                                                             "high": "float64", "low": "float64", "close": "float64"})
        parts.append(df)
    df = pd.concat(parts, ignore_index=True)
    df["time"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = df.drop(columns="timestamp").drop_duplicates("time").set_index("time").sort_index()
    # drop obviously bad rows
    df = df[(df.high >= df.low) & (df.close > 0)]
    return df


def main():
    root, out = sys.argv[1], sys.argv[2]
    syms = sys.argv[3:] or ["xauusd", "eurusd", "gbpjpy", "usdchf", "usdjpy"]
    os.makedirs(out, exist_ok=True)
    for s in syms:
        m1 = load_symbol(root, s)
        print(s, m1.index[0], m1.index[-1], len(m1), flush=True)
        for tf, rule in RULES.items():
            r = m1.resample(rule, label="left", closed="left").agg(
                {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
            # count of 1m bars, used for data-gap reporting
            r["n1m"] = m1["close"].resample(rule, label="left", closed="left").count().reindex(r.index)
            r.to_parquet(os.path.join(out, f"{s}_{tf}.parquet"))
        # gap report: missing calendar days on weekdays
        days = m1["close"].resample("1D").count()
        wk = days[days.index.day_of_week < 5]
        gaps = wk[wk == 0]
        with open(os.path.join(out, f"{s}_gaps.txt"), "w") as fh:
            fh.write(f"first={m1.index[0]} last={m1.index[-1]} rows={len(m1)}\n")
            fh.write(f"weekday_days_without_data={len(gaps)}\n")
            # long gaps (>3 consecutive weekdays)
            g = (gaps.index.to_series().diff() != pd.Timedelta("1D")).cumsum()
            for _, grp in gaps.groupby(g):
                if len(grp) >= 3:
                    fh.write(f"gap {grp.index[0].date()} -> {grp.index[-1].date()} ({len(grp)} weekdays)\n")
        del m1


if __name__ == "__main__":
    main()
