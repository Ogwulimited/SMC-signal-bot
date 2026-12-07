"""Exam report (ONE-SHOT sealed exam). Reads data/phase4_exam/ only.

Exam window: trades FILLED on or after EXAM_START (2024-01-01) to the end of
the data. The bot replays continuously from the start of the data, so earlier
trades exist in the files but do NOT count as exam trades.

Verdict rule (fixed before the run, never changed afterwards):
  LOOKAHEAD: PASS on all pairs
  Net R above 0 and expectancy 95% CI lower bound above 0.00R
  Profit factor at least 1.30
  Max drawdown at most 22.37R
  No more than 12 losing trades in a row

Integrity checks decide whether the run is a valid exam at all (frozen config,
exam mode on, practice-match, every pair present). If they fail, the report
says RUN INVALID instead of PASS/FAIL.

Modes:
  python -m src.research.engine.report_exam             -> the exam report
  PAIR=eurusd python -m src.research.engine.report_exam --coverage
      -> checks the 2024+ M15 data of one pair for holes (writes
         data/phase4_exam/<pair>_coverage.json, exits 1 if the data is damaged)
Env: EXPECT_PAIRS (comma list, default all 28), GITHUB_STEP_SUMMARY.
Writes reports/phase4/report_exam.md
"""
import json
import math
import os
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from src import config
from src.research.engine import simulate_orders as so
from src.research.engine.report_cycle import ALL_PAIRS, NEW_PAIRS

ROOT = Path(__file__).resolve().parents[3]
EXAM_DATA = ROOT / "data" / "phase4_exam"
PROCESSED = ROOT / "data" / "processed"
NY = "America/New_York"

EXAM_START = "2024-01-01"
PRACTICE_TRADES = 566
PRACTICE_NET_R = 267.75
PRACTICE_TOL = 0.015

BAR_MIN_PF = 1.30
BAR_MAX_DD = 22.37
BAR_MAX_STREAK = 12

DONE = ["target", "stop", "stop_gap", "partial_be", "partial_target"]
TIME_COLS = ("fill_time", "exit_time")
HOLIDAY_MD = {(12, 24), (12, 25), (12, 26), (12, 31), (1, 1), (1, 2)}

FROZEN = (
    ("MANAGEMENT_MODE", "stream_opt_lock"),
    ("PRACTICE_END", "2022-07-01"),
    ("D1_RETRACE_KEEP_SCAN", True),
    ("D1_RETRACE_KEEP_PULL", False),
    ("ZONE_ALLOW_MSS_FVG_DIRECT", True),
    ("ZONE_OB_NO_IDM_REQUIRES_FVG", True),
    ("H1_ALLOW_MSS_FVG_DIRECT", True),
    ("H1_OB_NO_IDM_REQUIRES_FVG", True),
    ("MSS_MIN_DISPLACEMENT_ATR", 0.80),
    ("EXEC_GATE_NO_LONDON_SNAP_PBS", True),
    ("EXEC_GATE_FRESH_PBS_HOURS", 24.0),
    ("EXEC_GATE_MIN_PB_SELL_ROOM_R", 3.0),
    ("EXEC_GATE_NO_NY_AM_DEEP_PBS", True),
    ("EXEC_GATE_PB_BUY_TIGHT_ROOM", True),
    ("EXEC_GATE_MAX_PB_BUY_LOCAL_OTE", 79.0),
    ("EXEC_GATE_CLEAN_DEEP_ZBUY", True),
    ("H1_STREAM_ENABLED", True),
    ("ZONE_SYM_BOS_UNLOCK", True),
    ("ZONE_UNICORN_BREAKER_ENABLED", True),
    ("ENFORCE_ONE_AT_A_TIME", False),
)


def fmt(x, d=2):
    if x is None:
        return "n/a"
    try:
        x = float(x)
    except (TypeError, ValueError):
        return str(x)
    if math.isnan(x):
        return "n/a"
    if math.isinf(x):
        return "inf"
    return f"{x:.{d}f}"


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return out


def read_trades(pair):
    p = EXAM_DATA / f"{pair}_trades.csv"
    if not p.exists():
        return None
    try:
        df = pd.read_csv(p, low_memory=False)
    except pd.errors.EmptyDataError:
        df = pd.DataFrame(columns=so.TRADE_COLS)
    for c in so.TRADE_COLS:
        if c not in df.columns:
            df[c] = np.nan
    for c in ("net_r", "spread_cost_r", "r_gross"):
        if c not in df.columns:
            df[c] = np.nan
    if "kept_1at" not in df.columns:
        df["kept_1at"] = "False"
    df["leg"] = df["leg"].fillna("pullback")
    df["target_mode"] = df["target_mode"].fillna("static")
    for c in TIME_COLS:
        df[c] = pd.to_datetime(df[c], utc=True, errors="coerce")
    for c in ("net_r", "spread_cost_r", "r_gross"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["kept_1at"] = df["kept_1at"].astype(str).eq("True")
    return df


def stats(t):
    r = t["net_r"].astype(float).dropna()
    n = len(r)
    if n == 0:
        return {"n": 0, "net": 0.0, "pf": np.nan, "exp": np.nan, "pos_wr": np.nan}
    pos = r[r > 0].sum()
    neg = -r[r < 0].sum()
    pf = pos / neg if neg > 0 else (np.inf if pos > 0 else np.nan)
    return {"n": n, "net": float(r.sum()), "pf": float(pf),
            "exp": float(r.mean()), "pos_wr": float((r > 0).mean() * 100)}


def dd_streak(t):
    if len(t) == 0:
        return 0.0, 0
    s = t.sort_values(["exit_time", "fill_time"])["net_r"].astype(float).dropna().to_numpy()
    if len(s) == 0:
        return 0.0, 0
    cum = np.cumsum(s)
    peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    dd = float((peak - cum).max())
    streak = best = 0
    for x in s:
        if x < 0:
            streak += 1
            best = max(best, streak)
        else:
            streak = 0
    return dd, best


def exp_ci(r_arr, n_boot=2000, seed=42):
    r = np.asarray(r_arr, dtype=float)
    r = r[~np.isnan(r)]
    n = len(r)
    if n < 2:
        val = float(r.mean()) if n == 1 else 0.0
        return val, val
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    means = r[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def select_resolved(full):
    """Same selection as the practice MAIN card: zone static + pullback static,
    resolved trades only."""
    m = (full["target_mode"] == "static") & full["leg"].isin(["zone", "pullback"]) \
        & full["outcome"].isin(DONE)
    res = full[m]
    if bool(getattr(config, "ENFORCE_ONE_AT_A_TIME", False)):
        res = res[res["kept_1at"]]
    return res


def frozen_check():
    rows, ok = [], True
    for name, exp in FROZEN:
        if not hasattr(config, name):
            rows.append([name, exp, "not found", "not checked"])
            continue
        val = getattr(config, name)
        if isinstance(exp, bool):
            same = bool(val) == exp
        elif isinstance(exp, (int, float)):
            try:
                same = abs(float(val) - float(exp)) < 1e-9
            except (TypeError, ValueError):
                same = False
        else:
            same = str(val) == str(exp)
        if not same:
            ok = False
        rows.append([name, exp, val, "ok" if same else "MISMATCH"])
    return ok, rows


# ---------------------------------------------------------------- coverage
def coverage(pair):
    f = PROCESSED / f"{pair}_m15.parquet"
    if not f.exists():
        return {"pair": pair, "error": "processed M15 file missing", "flag": True}
    df = pd.read_parquet(f)
    ts = pd.to_datetime(df["timestamp"], utc=True).drop_duplicates().sort_values()
    start = pd.Timestamp(EXAM_START, tz="UTC")
    last = ts.max()
    have = pd.DatetimeIndex(ts[ts >= start].unique())
    expected = pd.date_range(start, last, freq="15min")
    loc = expected.tz_convert(NY)
    dow = loc.day_of_week
    hr = loc.hour
    outside = (dow == 5) | ((dow == 6) & (hr < 17)) | ((dow == 4) & (hr >= 17))
    expected = expected[~np.asarray(outside)]
    missing = expected[~expected.isin(have)]
    damaged = 0
    if len(missing):
        ny_dates = (missing.tz_convert(NY) + pd.Timedelta(hours=7)).date
        per_day = pd.Series(ny_dates).value_counts()
        for d, c in per_day.items():
            if 20 <= c < 90 and (d.month, d.day) not in HOLIDAY_MD:
                damaged += 1
    pct = (len(missing) / len(expected) * 100.0) if len(expected) else 100.0
    flag = bool(pct > 3.0 or damaged > 10)
    return {"pair": pair, "first_exam_bar": str(have.min()) if len(have) else "none",
            "last_bar": str(last), "expected": int(len(expected)),
            "have": int(len(expected) - len(missing)), "missing": int(len(missing)),
            "missing_pct": round(pct, 3), "damaged_days": int(damaged), "flag": flag}


def coverage_main():
    pair = os.environ.get("PAIR", "eurusd")
    info = coverage(pair)
    EXAM_DATA.mkdir(parents=True, exist_ok=True)
    (EXAM_DATA / f"{pair}_coverage.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info, indent=1))
    if info["flag"]:
        print(f"[{pair}] COVERAGE FAIL: the 2024+ data has too many holes "
              f"(over 3% missing, or more than 10 damaged days). Exam must not run.")
        sys.exit(1)
    print(f"[{pair}] coverage ok.")


# ------------------------------------------------------------------- main
def main():
    if "--coverage" in sys.argv:
        coverage_main()
        return
    expect = [p for p in os.environ.get("EXPECT_PAIRS", "").split(",") if p] or ALL_PAIRS
    cutoff = pd.Timestamp(config.PRACTICE_END, tz="UTC")
    start = pd.Timestamp(EXAM_START, tz="UTC")

    frames, funnels, looks, covs = [], {}, {}, {}
    for p in expect:
        df = read_trades(p)
        if df is not None:
            frames.append(df)
        fp = EXAM_DATA / f"{p}_funnel.json"
        if fp.exists():
            funnels[p] = json.loads(fp.read_text())
        lp = EXAM_DATA / f"{p}_lookahead.json"
        if lp.exists():
            looks[p] = json.loads(lp.read_text())
        cp = EXAM_DATA / f"{p}_coverage.json"
        if cp.exists():
            covs[p] = json.loads(cp.read_text())

    full = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=so.TRADE_COLS)
    if frames:
        for c in TIME_COLS:
            full[c] = pd.to_datetime(full[c], utc=True, errors="coerce")
    else:
        for c in ("net_r", "spread_cost_r", "r_gross"):
            full[c] = pd.Series(dtype=float)
        full["kept_1at"] = pd.Series(dtype=bool)
        for c in TIME_COLS:
            full[c] = pd.to_datetime(pd.Series(dtype=object), utc=True)
    res = select_resolved(full)

    # ---- integrity checks
    missing_trades = [p for p in expect if not (EXAM_DATA / f"{p}_trades.csv").exists()]
    missing_look = [p for p in expect if p not in looks]
    missing_fun = [p for p in expect if p not in funnels]
    bad_flags = []
    for p, fj in funnels.items():
        if not fj.get("exam_mode"):
            bad_flags.append(f"{p}: exam_mode off")
        if str(fj.get("variant")) != "mz":
            bad_flags.append(f"{p}: variant {fj.get('variant')}")
        if str(fj.get("management_mode")) != "stream_opt_lock":
            bad_flags.append(f"{p}: management {fj.get('management_mode')}")
        if str(fj.get("practice_end")) != "2022-07-01":
            bad_flags.append(f"{p}: practice_end {fj.get('practice_end')}")
    last_closes = [pd.Timestamp(fj["last_close"]) for fj in funnels.values() if fj.get("last_close")]
    if last_closes:
        lc_min, lc_max = min(last_closes), max(last_closes)
        lc_spread_days = (lc_max - lc_min).total_seconds() / 86400.0
    else:
        lc_min = lc_max = None
        lc_spread_days = float("nan")

    prac = res[res["exit_time"] <= cutoff]
    ps = stats(prac)
    straddle = int(((full["fill_time"] < cutoff) & (full["exit_time"] > cutoff)
                    & (full["target_mode"] == "static")).sum())
    prac_ok = (ps["n"] == PRACTICE_TRADES) and (abs(ps["net"] - PRACTICE_NET_R) <= PRACTICE_TOL)
    frozen_ok, frozen_rows = frozen_check()

    integrity = [
        ["All 28 pairs have a trades file", "none missing",
         ", ".join(missing_trades) or "none missing", not missing_trades],
        ["All pairs have lookahead + funnel files", "none missing",
         ", ".join(sorted(set(missing_look) | set(missing_fun))) or "none missing",
         not missing_look and not missing_fun],
        ["Run flags: exam mode on, variant mz, stream_opt_lock, practice end 2022-07-01",
         "all pairs", "; ".join(bad_flags) or "all pairs ok", not bad_flags),
        ["Frozen config values equal the locked Test 1 setup", "no mismatch",
         "no mismatch" if frozen_ok else "MISMATCH (see table)", frozen_ok],
        [f"Practice-match: trades exited by {config.PRACTICE_END} equal the practice run",
         f"{PRACTICE_TRADES} trades, {PRACTICE_NET_R} R",
         f"{ps['n']} trades, {fmt(ps['net'])} R", prac_ok],
        ["All pairs end on (nearly) the same last bar", "within 3 days",
         f"{fmt(lc_spread_days, 1)} days apart", (lc_spread_days == lc_spread_days and lc_spread_days <= 3.0)],
    ]
    integrity_ok = all(r[3] for r in integrity)

    # ---- exam trades and the pass bar
    ex = res[res["fill_time"] >= start]
    st = stats(ex)
    dd, streak = dd_streak(ex)
    lo, hi = exp_ci(ex["net_r"].to_numpy()) if len(ex) else (np.nan, np.nan)
    look_ok = (not missing_look) and bool(looks) and all(v.get("pass") for v in looks.values())
    failed_look = [p for p, v in looks.items() if not v.get("pass")]
    end_ts = lc_max if lc_max is not None else start
    exam_months = max((end_ts - start).days / 30.44, 0.0)
    tpm = st["n"] / exam_months if exam_months > 0 else np.nan

    bar = [
        ["LOOKAHEAD: PASS on every pair", "PASS",
         "PASS" if look_ok else f"FAIL / missing ({', '.join(failed_look + missing_look) or 'none'})", look_ok],
        ["Exam trades exist", "> 0", st["n"], st["n"] > 0],
        ["Net R above 0", "> 0.00 R", fmt(st["net"]) + " R", st["net"] > 0],
        ["Expectancy 95% CI lower bound above 0", "> 0.000 R", fmt(lo, 3) + " R", (lo == lo) and lo > 0],
        ["Profit factor", f">= {BAR_MIN_PF:.2f}", fmt(st["pf"]), (st["pf"] == st["pf"]) and st["pf"] >= BAR_MIN_PF],
        ["Max drawdown", f"<= {BAR_MAX_DD:.2f} R", fmt(dd) + " R", dd <= BAR_MAX_DD + 1e-9],
        ["Longest losing streak", f"<= {BAR_MAX_STREAK}", streak, streak <= BAR_MAX_STREAK],
    ]
    bar_ok = all(r[3] for r in bar)

    if not integrity_ok:
        verdict = "RUN INVALID - an integrity check failed. This is NOT an exam result. See the integrity table."
    elif bar_ok:
        verdict = "EXAM PASSED - every line of the fixed pass bar is met."
    else:
        failed_names = [r[0] for r in bar if not r[3]]
        verdict = "EXAM FAILED - not met: " + "; ".join(failed_names) + "."

    # ---- write the report
    L = ["# Sealed exam report (one run, frozen Test 1 setup)", ""]
    L.append(f"## VERDICT: {verdict}")
    L.append("")
    L.append(f"- Exam window: trades filled from {EXAM_START} to the last bar "
             f"({lc_max if lc_max is not None else 'n/a'}), about {fmt(exam_months, 1)} months.")
    L.append("- 2023 is skipped on purpose: the downloaded raw data for 2023-02-20 to 2023-07-28 "
             "is missing about half of each trading day. The bot still replays through 2023 "
             "to keep its market context, but no 2023 trade counts.")
    L.append("- Only the verdict table decides the result. Everything else is descriptive.")
    L.append("- The result is final. No tuning and no second run.")
    L.append("")
    L += ["## 1. Fixed pass bar (set before the run)"]
    L += table(["Requirement", "Needed", "Actual", "Met?"],
               [[r[0], r[1], r[2], "YES" if r[3] else "NO"] for r in bar])
    L.append("")
    L += ["## 2. Integrity checks (is this a valid exam run?)"]
    L += table(["Check", "Needed", "Actual", "OK?"],
               [[r[0], r[1], r[2], "YES" if r[3] else "NO"] for r in integrity])
    L.append("")
    L.append(f"- Trades filled before the practice cutoff but still open at it: {straddle} "
             f"(excluded from the practice run, so they are excluded from the match above).")
    L.append("")
    L += ["## 3. Exam scorecard (descriptive)"]
    L += table(["Metric", "Value"], [
        ["Exam trades", st["n"]],
        ["Trades per month", fmt(tpm, 2)],
        ["Net R", fmt(st["net"])],
        ["Expectancy (R per trade)", fmt(st["exp"], 3)],
        ["Expectancy 95% CI", f"[{fmt(lo, 3)}, {fmt(hi, 3)}]"],
        ["Profit factor", fmt(st["pf"])],
        ["Positive-R trade rate %", fmt(st["pos_wr"], 1)],
        ["Max drawdown R", fmt(dd)],
        ["Longest losing streak", streak],
        ["Net R if spreads were twice as wide",
         fmt(float(ex["net_r"].sum() - ex["spread_cost_r"].sum())) if len(ex) else "n/a"],
        ["Practice run for comparison", "+267.75 R, 566 trades, PF 1.72, 7.27 trades/month"],
    ])
    L.append("")
    L += ["## 4. By year (by fill year, descriptive)"]
    yrows = []
    for y in (2024, 2025, 2026):
        sy = ex[ex["fill_time"].dt.year == y]
        s_y = stats(sy)
        yrows.append([y, s_y["n"], fmt(s_y["net"]), fmt(s_y["pf"]), fmt(s_y["exp"], 3)])
    L += table(["Year", "Trades", "Net R", "PF", "Expectancy"], yrows)
    L.append("")
    L += ["## 5. By stream (descriptive)"]
    srows = []
    for name, sub in (
        ("Zone (static 1:3)", ex[ex["leg"] == "zone"]),
        ("Pullback (static 1:3)", ex[ex["leg"] == "pullback"]),
        ("Pullback Buy", ex[(ex["leg"] == "pullback") & (ex["side"] == "buy")]),
        ("Pullback Sell", ex[(ex["leg"] == "pullback") & (ex["side"] == "sell")]),
    ):
        s_s = stats(sub)
        srows.append([name, s_s["n"], fmt(s_s["net"]), fmt(s_s["pf"]), fmt(s_s["exp"], 3)])
    L += table(["Stream", "Trades", "Net R", "PF", "Expectancy"], srows)
    L.append("")
    L += ["## 6. By pair (descriptive)"]
    prow = []
    for p in expect:
        sp = stats(ex[ex["pair"] == p]) if len(ex) else stats(ex)
        prow.append([p + (" (assumed spread)" if p in NEW_PAIRS else ""), sp["n"], fmt(sp["net"])])
    L += table(["Pair", "Trades", "Net R"], prow)
    L.append("")
    L += ["## 7. Trades before the exam window (not counted)"]
    pre = res[(res["fill_time"] >= cutoff) & (res["fill_time"] < start)]
    s_pre = stats(pre)
    L.append(f"- Filled {config.PRACTICE_END} to {EXAM_START} (includes the damaged 2023 stretch): "
             f"{s_pre['n']} trades, {fmt(s_pre['net'])} R. Shown for information only.")
    L.append("")
    L += ["## 8. Data coverage of the exam window (checked before the run)"]
    if covs:
        crow = []
        for p in expect:
            c = covs.get(p)
            if c is None:
                crow.append([p, "n/a", "n/a", "n/a", "n/a", "not checked"])
            elif "error" in c:
                crow.append([p, "n/a", "n/a", "n/a", "n/a", c["error"]])
            else:
                crow.append([p, c["expected"], c["have"], c["missing_pct"], c["damaged_days"],
                             "FLAGGED" if c["flag"] else "ok"])
        L += table(["Pair", "Expected M15 bars", "Present", "Missing %", "Damaged days", "Status"], crow)
    else:
        L.append("- No coverage files were found.")
    L.append("")
    L += ["## 9. Frozen config values read at report time"]
    L += table(["Setting", "Expected", "Found", "Status"], frozen_rows)
    L.append("")

    md = "\n".join(L)
    out = ROOT / "reports" / "phase4"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report_exam.md").write_text(md)
    print(md)
    gh = os.environ.get("GITHUB_STEP_SUMMARY")
    if gh:
        with open(gh, "a") as f:
            f.write(md + "\n")


if __name__ == "__main__":
    main()
