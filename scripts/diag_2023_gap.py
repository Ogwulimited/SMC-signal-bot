"""Temporary diagnostic: show WHICH hours of the day are missing from the
processed M15 data during the 2023 gap, compared with normal periods.
Reads data/processed/<pair>_m15.parquet. Ad hoc investigation only."""
import pandas as pd
from pathlib import Path

PROCESSED_DIR = Path(__file__).parent.parent / "data" / "processed"
PAIRS = ["eurusd", "gbpusd"]
GAP_START = "2023-02-20"
GAP_END = "2023-07-28"
SAMPLE_DAYS = ["2023-03-07", "2023-05-10"]
NY = "America/New_York"


def load_have(pair):
    f = PROCESSED_DIR / f"{pair}_m15.parquet"
    if not f.exists():
        return None
    df = pd.read_parquet(f)
    if "timestamp" in df.columns:
        ts = df["timestamp"]
    else:
        ts = df.index.to_series()
    ts = pd.to_datetime(ts, utc=True)
    return pd.DatetimeIndex(ts.unique()).sort_values()


def expected_grid():
    grid = pd.date_range("2022-07-01", "2023-12-31 23:45", freq="15min", tz="UTC")
    ny = grid.tz_convert(NY)
    wd = ny.weekday
    hr = ny.hour
    keep = (wd <= 3) | ((wd == 4) & (hr < 17)) | ((wd == 6) & (hr >= 17))
    return grid[keep]


def runs_text(times):
    if len(times) == 0:
        return "none"
    times = sorted(times)
    out = []
    start = prev = times[0]
    for t in times[1:]:
        if (t - prev) > pd.Timedelta(minutes=15):
            out.append((start, prev))
            start = t
        prev = t
    out.append((start, prev))
    return ", ".join(
        f"{a.strftime('%H:%M')}-{(b + pd.Timedelta(minutes=15)).strftime('%H:%M')}"
        for a, b in out
    )


def main():
    grid = expected_grid()
    ny = grid.tz_convert(NY)
    base = pd.DataFrame({
        "ts": grid,
        "ny": ny,
        "date": ny.tz_localize(None).normalize(),
        "hour": ny.hour,
    })
    in_gap = (base["date"] >= pd.Timestamp(GAP_START)) & (base["date"] <= pd.Timestamp(GAP_END))
    ctrl = (~in_gap) & (base["date"] <= pd.Timestamp("2023-12-15"))

    for pair in PAIRS:
        have = load_have(pair)
        if have is None:
            print(f"\n=== {pair}: no processed M15 file found ===")
            continue
        d = base.copy()
        d["missing"] = ~d["ts"].isin(have)
        print(f"\n=== {pair}: {len(have)} bars, first {have.min()}, last {have.max()} ===")
        print("Share of expected bars MISSING, by New York hour")
        print(f"(gap = {GAP_START} to {GAP_END}; other = rest of 2022-07 to 2023-12-15)")
        for h in range(24):
            g = d[in_gap & (d["hour"] == h)]["missing"].mean() * 100
            c = d[ctrl & (d["hour"] == h)]["missing"].mean() * 100
            print(f"  {h:02d}:00 NY   gap {g:5.1f}%   other {c:5.1f}%")
        if pair == "eurusd":
            for day in SAMPLE_DAYS:
                m = d[(d["date"] == pd.Timestamp(day)) & d["missing"]]["ny"].tolist()
                print(f"  Missing on {day} (NY time): {runs_text(m)}")


if __name__ == "__main__":
    main()
