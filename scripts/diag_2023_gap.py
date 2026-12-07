"""Temporary diagnostic: inspect the RAW downloaded eurusd files (before our
build touches them) to see whether the 2023 holes are already in the raw data.
Ad hoc investigation only. Reads data/raw/eurusd/."""
import glob
from pathlib import Path
import pandas as pd

RAW_DIR = Path(__file__).parent.parent / "data" / "raw"
PAIR = "eurusd"
GAP_START = "2023-02-20"
GAP_END = "2023-07-28"
CONTROL_START = "2022-07-01"
CONTROL_END = "2023-02-17"
SAMPLE_DAYS = ["2023-03-07", "2023-05-10", "2023-09-12"]
COLS = ["timestamp", "open", "high", "low", "close", "volume"]


def main():
    folder = RAW_DIR / PAIR
    print(f"=== ALL files in {folder} ===")
    if not folder.exists():
        print("  folder is missing")
        return
    for p in sorted(folder.iterdir()):
        print(f"  {p.name}   {p.stat().st_size} bytes")

    files = sorted(glob.glob(str(folder / "*.csv")))
    print("\n=== Each CSV: rows, first stamp, last stamp ===")
    frames = []
    for f in files:
        df = pd.read_csv(f, sep=";", header=None, names=COLS, dtype=str)
        ts = pd.to_datetime(df["timestamp"], format="%Y%m%d %H%M%S", errors="coerce")
        bad = int(ts.isna().sum())
        ts = ts.dropna()
        first = ts.min() if len(ts) else None
        last = ts.max() if len(ts) else None
        print(f"  {Path(f).name}: {len(ts)} rows, {first} -> {last}, unreadable stamps: {bad}")
        frames.append(pd.DataFrame({"ts": ts}))

    if not frames:
        print("No CSV files found.")
        return
    allts = pd.concat(frames, ignore_index=True)
    dupes = int(allts.duplicated(subset=["ts"]).sum())
    allts = allts.drop_duplicates(subset=["ts"]).sort_values("ts").reset_index(drop=True)
    print(f"\nTotal unique one-minute rows: {len(allts)}   duplicate stamps removed: {dupes}")

    print("\n=== One-minute rows per month in 2023 (a normal month is about 30,000) ===")
    m23 = allts[allts["ts"].dt.year == 2023]
    monthly = m23.groupby(m23["ts"].dt.month).size()
    for month, n in monthly.items():
        print(f"  2023-{month:02d}: {n}")

    allts["date"] = allts["ts"].dt.normalize()
    allts["hour"] = allts["ts"].dt.hour
    counts = allts.groupby(["date", "hour"]).size().unstack(fill_value=0)
    counts = counts.reindex(columns=range(24), fill_value=0)
    midweek = counts.index.dayofweek.isin([1, 2, 3])
    in_gap = (counts.index >= pd.Timestamp(GAP_START)) & (counts.index <= pd.Timestamp(GAP_END))
    in_ctrl = (counts.index >= pd.Timestamp(CONTROL_START)) & (counts.index <= pd.Timestamp(CONTROL_END))
    gap_avg = counts[midweek & in_gap].mean()
    ctrl_avg = counts[midweek & in_ctrl].mean()

    print("\n=== One-minute rows per hour (60 = full hour), hour as written in the raw file ===")
    print("  columns: gap avg (Tue-Thu) | control avg | " + " | ".join(SAMPLE_DAYS))
    for h in range(24):
        cells = []
        for day in SAMPLE_DAYS:
            d = pd.Timestamp(day)
            cells.append(f"{int(counts.loc[d, h]):3d}" if d in counts.index else "n/a")
        print(f"  {h:02d}:00   {gap_avg[h]:5.1f} | {ctrl_avg[h]:5.1f} | " + " | ".join(cells))


if __name__ == "__main__":
    main()
