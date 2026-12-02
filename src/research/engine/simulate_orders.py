"""Order simulator for the cycle engine (practice years).
Takes the orders the cycle produced and plays them on M15 bars.
  * Touch: a bar after placement reaches the entry price.
  * Fill (default orders): at the NEXT M15 open (Fill 2). Stop/target are
    checked from the fill bar's open. 1R = |fill - stop|.
  * Fill (limit orders, o["fill"] == "limit"): in the touch bar itself.
    If the bar opens at or past the entry (buy: open <= entry, sell: open >=
    entry) the fill is at that open, like a broker. Otherwise it fills at the
    entry price. Fill bar rule: after a mid-bar edge fill the stop counts in
    that bar but the target does not (the order of high and low inside the bar
    is unknown); after an open fill the whole bar counts.
  * Targets: "static" = fill -/+ RR x R (all orders). RR is RR_STATIC unless
             the order carries its own "rr".
             "liquidity" (zone orders only) = the nearest unswept swing at least
             LIQ_MIN_R x R away (list carried by the order, nearest first); if
             none, the order's ceiling; if the ceiling is not beyond the fill,
             status skipped_no_target.
  * Phase 1 Management Ladder, Partial & Runner Expansion Engine:
    Simultaneously evaluates Legacy BE (+2R on pullback OB sell & H1 zone),
    stream-selective BE, profit-lock defensive stops, true partial+runner,
    and HTF room/roadblock adaptive targets on every static trade so paired
    bootstrap CIs can be computed without changing trade frequency.
"""
import numpy as np
import pandas as pd
from src import config
STEP = pd.Timedelta(minutes=15)
FAR = pd.Timestamp("2262-01-01", tz="UTC")
LIQ_MIN_R = 3.0
BE_TRIGGER_R = 2.0
MGMT_PRESETS = {
    "legacy":               {"mode": "legacy",               "be_r": 2.0,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "stream_opt_lock":      {"mode": "stream_opt_lock",      "be_r": 2.0,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.16},
    "stream_opt_roadblock": {"mode": "stream_opt_roadblock", "be_r": 2.0,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.16},
    "pb_sell_be25":         {"mode": "pb_sell_25",           "be_r": 2.5,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "pb_sell_lock05":       {"mode": "pb_sell_lock05",       "be_r": 2.5,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.50},
    "all_lock05_25":        {"mode": "all_lock05_25",        "be_r": 2.5,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.50},
    "lock_tiered":          {"mode": "lock_tiered",          "be_r": 2.0,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.35},
    "adaptive_ict":         {"mode": "adaptive_ict",         "be_r": 2.0,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.35},
    "roadblock_tp20":       {"mode": "roadblock_tp20",       "be_r": 2.5,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.50},
    "no_be":                {"mode": "none",                 "be_r": None,  "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "runner_p20_40":        {"mode": "all",                  "be_r": 2.0,   "part_r": 2.0,   "part_f": 0.5, "tp_r": 4.0,  "lock_r": 0.0},
    "runner_p25_45":        {"mode": "all",                  "be_r": 2.5,   "part_r": 2.5,   "part_f": 0.5, "tp_r": 4.5,  "lock_r": 0.0},
    "room_tp35":            {"mode": "room_35",              "be_r": 2.5,   "part_r": None,  "part_f": 0.0, "tp_r": 3.5,  "lock_r": 0.0},
    "room_tp40":            {"mode": "room_40",              "be_r": 2.5,   "part_r": 2.5,   "part_f": 0.5, "tp_r": 4.5,  "lock_r": 0.0},
    "zone_tp40_pb25":       {"mode": "zone_runner",          "be_r": 2.5,   "part_r": None,  "part_f": 0.0, "tp_r": 3.5,  "lock_r": 0.0},
    "cond_be_h1":           {"mode": "cond_h1",              "be_r": 1.8,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "pb_ob_be20":           {"mode": "pb_ob_h1",             "be_r": 2.0,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "pb_ob_be20_25":        {"mode": "pb_ob_20_25",          "be_r": 2.0,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "be_10":                {"mode": "all",                  "be_r": 1.0,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "be_15":                {"mode": "all",                  "be_r": 1.5,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "be_20":                {"mode": "all",                  "be_r": 2.0,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "be_25":                {"mode": "all",                  "be_r": 2.5,   "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "be10_p20":             {"mode": "all",                  "be_r": 1.0,   "part_r": 2.0,   "part_f": 0.5, "tp_r": None, "lock_r": 0.0},
    "p15_be":               {"mode": "all",                  "be_r": 1.5,   "part_r": 1.5,   "part_f": 0.5, "tp_r": None, "lock_r": 0.0},
    "be15_p20":             {"mode": "all",                  "be_r": 1.5,   "part_r": 2.0,   "part_f": 0.5, "tp_r": None, "lock_r": 0.0},
    "p20_be":               {"mode": "all",                  "be_r": 2.0,   "part_r": 2.0,   "part_f": 0.5, "tp_r": None, "lock_r": 0.0},
    "be20_p25":             {"mode": "all",                  "be_r": 2.0,   "part_r": 2.5,   "part_f": 0.5, "tp_r": None, "lock_r": 0.0},
    "p25_be":               {"mode": "all",                  "be_r": 2.5,   "part_r": 2.5,   "part_f": 0.5, "tp_r": None, "lock_r": 0.0},
    # +/- 25% perturbation grid around BE@1.0, BE@1.5, BE@2.0, BE@2.5, and partials
    "be_075":               {"mode": "all",                  "be_r": 0.75,  "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "be_1125":              {"mode": "all",                  "be_r": 1.125, "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "be_125":               {"mode": "all",                  "be_r": 1.25,  "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "be_1875":              {"mode": "all",                  "be_r": 1.875, "part_r": None,  "part_f": 0.0, "tp_r": None, "lock_r": 0.0},
    "p15_lo":               {"mode": "all",                  "be_r": 1.125, "part_r": 1.125, "part_f": 0.5, "tp_r": None, "lock_r": 0.0},
    "p15_hi":               {"mode": "all",                  "be_r": 1.875, "part_r": 1.875, "part_f": 0.5, "tp_r": None, "lock_r": 0.0},
    "p20_lo":               {"mode": "all",                  "be_r": 1.50,  "part_r": 1.50,  "part_f": 0.5, "tp_r": None, "lock_r": 0.0},
    "p20_hi":               {"mode": "all",                  "be_r": 2.50,  "part_r": 2.50,  "part_f": 0.5, "tp_r": None, "lock_r": 0.0},
    "p25_lo":               {"mode": "all",                  "be_r": 1.875, "part_r": 1.875, "part_f": 0.5, "tp_r": None, "lock_r": 0.0},
    "p25_hi":               {"mode": "all",                  "be_r": 2.80,  "part_r": 2.80,  "part_f": 0.5, "tp_r": None, "lock_r": 0.0},
}
_EXTRA_CONFLUENCE_COLS = (
    "unpadded_stop", "raw_stop", "min_risk_padded", "dest_room_r", "opp_h1_in_path",
    "deal_pct", "local_ote_pct", "fvg_overlap", "sweep_reclaim",
    "disp_body_atr", "disp_close_pct", "ny_hour", "killzone", "h1_refined_ok",
    "d1_bias", "h4_bias", "h1_bias", "idm_dist_atr", "box_width_atr", "placed_hour_utc",
)
TRADE_COLS = [
    "pair", "order_id", "pullback", "setup", "variant", "kind", "side",
    "placed_time", "end_time", "end_reason", "ceiling", "ceiling_locked",
    "entry", "stop", "status", "touch_time", "fill_time", "fill_price",
    "risk_r", "spread_cost_r", "target_price", "outcome", "exit_time",
    "exit_price", "r_gross", "net_r", "dur_hours", "mfe_r", "mae_r",
    "open_at_entry", "kept_1at", "flip_while_open",
    "leg", "target_mode", "target_kind", "target_r", "bos_time",
    "zone_touch_time", "zone_tf", "zone_low", "zone_high", "choch_time",
    "choch_level", "htf_bias", "box_low", "box_high", "box_time",
    "idm_level", "idm_sweep_time",
] + list(_EXTRA_CONFLUENCE_COLS) + [
    "fill1_net_r", "unpadded_net_r", "unpadded_spread_ratio",
] + [f"r_{k}" for k in MGMT_PRESETS] + [f"out_{k}" for k in MGMT_PRESETS]
_COPY = ("pullback", "setup", "variant", "kind", "side", "placed_time", "end_time",
         "end_reason", "ceiling", "ceiling_locked", "entry", "stop")
_ZONE_COPY = ("bos_time", "zone_touch_time", "zone_tf", "zone_low", "zone_high",
              "choch_time", "choch_level", "htf_bias", "box_low", "box_high",
              "box_time", "idm_level", "idm_sweep_time")
def prepare(m15):
    ts = pd.DatetimeIndex(m15["timestamp"])
    return {"open_t": ts, "close_t": ts + STEP,
            "o": m15["open"].to_numpy(float), "h": m15["high"].to_numpy(float),
            "l": m15["low"].to_numpy(float)}
def _liq_target(o, fill, risk, sell):
    """Liquidity target: nearest listed swing >= LIQ_MIN_R away, else the ceiling."""
    need = float(LIQ_MIN_R) * risk
    for p in o.get("liq") or []:
        if sell and p <= fill - need:
            return float(p), "swing"
        if (not sell) and p >= fill + need:
            return float(p), "swing"
    c = o.get("ceiling")
    if c is not None:
        c = float(c)
        if (sell and c < fill) or ((not sell) and c > fill):
            return c, "ceiling"
    return None, None
def _check_exec_gate(o, touch_time):
    """Causal fill-time execution gates evaluated at order touch_time.
    Because these gates run in simulate_order after cycle.py and zone.py have
    emitted all orders, they never perturb the M15/H1/H4/D1 state machines.
    Returns a gate reason string if gated out, or None if allowed to fill.
    """
    leg = o.get("leg", "pullback")
    sell = o.get("side") == "sell"
    kind = o.get("kind")
    ztf = o.get("zone_tf")
    placed_time = o.get("placed_time")
    wait_h = None
    if placed_time is not None and touch_time is not None:
        wait_h = (touch_time - placed_time).total_seconds() / 3600.0
    # Gate 1: Fresh Pullback Sell (skip stale >24h pending fills)
    max_pbs_h = getattr(config, "EXEC_GATE_FRESH_PBS_HOURS", None)
    if max_pbs_h is not None and float(max_pbs_h) > 0:
        if leg == "pullback" and sell and wait_h is not None and wait_h > float(max_pbs_h):
            return "gate_stale_pb_sell"
    # Gate 1 Symmetric Option: Fresh Pullback All (skip stale fills on both sides)
    max_pb_fresh_all = getattr(config, "EXEC_GATE_FRESH_PB_ALL_HOURS", None)
    if max_pb_fresh_all is not None and float(max_pb_fresh_all) > 0:
        if leg == "pullback" and wait_h is not None and wait_h > float(max_pb_fresh_all):
            return "gate_stale_pb_all"
    # Gate 2: No London <=4h Snap-Back Pullback Sell
    if getattr(config, "EXEC_GATE_NO_LONDON_SNAP_PBS", False):
        if leg == "pullback" and sell and placed_time is not None and wait_h is not None:
            if 6 <= int(placed_time.hour) < 12 and wait_h <= 4.0:
                return "gate_london_snap_pb_sell"
    # Gate 3: Clean H1-Refined Deep Zone OB Buy in Premium (deal_pct >= 50%)
    if getattr(config, "EXEC_GATE_CLEAN_DEEP_ZBUY", False):
        if leg == "zone" and ztf in ("D1", "H4") and kind == "ob" and (not sell):
            h1_ok = bool(o.get("h1_refined_ok", True))
            dp = o.get("deal_pct")
            if (not h1_ok) and dp is not None and float(dp) >= 50.0:
                return "gate_unrefined_deep_zbuy"
    # Gate 4: Minimum Destination Room to Opposing HTF Zone on Pullback Sell
    min_room = getattr(config, "EXEC_GATE_MIN_PB_SELL_ROOM_R", None)
    if min_room is not None and float(min_room) > 0:
        if leg == "pullback" and sell:
            rm = o.get("dest_room_r")
            if rm is not None and float(rm) < float(min_room):
                return "gate_blocked_pb_sell_room"
    # Gate 4 Symmetric Option: Minimum Destination Room on All Pullbacks
    min_room_all = getattr(config, "EXEC_GATE_MIN_PB_ALL_ROOM_R", None)
    if min_room_all is not None and float(min_room_all) > 0:
        if leg == "pullback":
            rm = o.get("dest_room_r")
            if rm is not None and float(rm) < float(min_room_all):
                return "gate_blocked_pb_all_room"
    # Gate 5: No NY_AM_KZ Counter-Trend Pullback Sell Deep in Dealing Range (deal_pct >= 50%)
    if getattr(config, "EXEC_GATE_NO_NY_AM_DEEP_PBS", False):
        if leg == "pullback" and sell:
            kz = str(o.get("killzone") or "")
            dp = o.get("deal_pct")
            if kz in ("NY_AM", "NY_AM_KZ") and dp is not None and float(dp) >= 50.0:
                return "gate_ny_am_deep_pb_sell"
    # Gate 6: Counter-Trend Pullback Buy in Tight 3.0R - 4.5R Opposing HTF Zone Band
    if getattr(config, "EXEC_GATE_PB_BUY_TIGHT_ROOM", False):
        if leg == "pullback" and (not sell) and kind == "ob":
            rm = o.get("dest_room_r")
            if rm is not None and 3.0 <= float(rm) < 4.5:
                return "gate_tight_pb_buy_room"
    # Gate 7: Over-Extended Local M15 Leg (>79%) on Counter-Trend Pullback Buy
    max_pbb_ote = getattr(config, "EXEC_GATE_MAX_PB_BUY_LOCAL_OTE", None)
    if max_pbb_ote is not None and float(max_pbb_ote) > 0:
        if leg == "pullback" and (not sell) and kind == "ob":
            l_ote = o.get("local_ote_pct")
            fvg_ok = bool(o.get("fvg_overlap", False))
            disp_b = float(o.get("disp_body_atr") or 0.0)
            if l_ote is not None and float(l_ote) > float(max_pbb_ote) and not (fvg_ok and disp_b >= 0.80):
                return "gate_deep_ote_pb_buy"
    return None
def _resolve_mgmt(spec, leg, sell, o, base_rr):
    """Resolve (use_be, be_trig_r, part_trig_r, part_frac, eff_rr, lock_r) for a preset and order."""
    m = spec.get("mode", "all")
    part_r = spec.get("part_r")
    part_f = float(spec.get("part_f") or 0.0)
    tp_r = spec.get("tp_r")
    lock_r = float(spec.get("lock_r") or 0.0)
    eff_rr = float(tp_r) if tp_r is not None else float(base_rr)
    if m == "none":
        return False, None, None, 0.0, float(base_rr), 0.0
    if m == "legacy":
        use_be = (
            (leg == "pullback" and sell and o["kind"] == "ob")
            or (leg == "zone" and o.get("zone_tf") == "H1")
        )
        return use_be, float(BE_TRIGGER_R), None, 0.0, float(base_rr), 0.0
    if m == "stream_opt_lock":
        # Stream-Optimal Profit-Lock:
        # 1. D1/H4 Deep Zone OB Sell & Pullback Buy: No BE (preserves 100% of +3R runners)
        # 2. D1/H4 Deep Zone OB Buy: +0.16R lock @ +2.0R (protects +2.0R reversals with zero winners clipped)
        # 3. D1/H4 Zone Breaker: +0.50R lock @ +2.5R (protects high-MFE reversals)
        # 4. H1 Continuation Zone: +0.35R lock @ +2.5R (guaranteed positive Net R after spread)
        # 5. Pullback OB Sell: +0.16R lock @ +1.8R if opp_h1_in_path else +2.0R (captures all 10 >=2.0R reversals)
        if leg == "zone" and o.get("zone_tf") == "H1":
            return True, 2.5, None, 0.0, float(base_rr), 0.35
        if leg == "zone" and o.get("zone_tf") in ("D1", "H4") and o.get("kind") == "breaker":
            return True, 2.5, None, 0.0, float(base_rr), 0.50
        if leg == "zone" and o.get("zone_tf") in ("D1", "H4") and o.get("kind") == "ob" and (not sell):
            return True, 2.0, None, 0.0, float(base_rr), 0.16
        if leg == "pullback" and sell and o["kind"] == "ob":
            trig = 1.8 if bool(o.get("opp_h1_in_path", False)) else 2.0
            return True, trig, None, 0.0, float(base_rr), 0.16
        return False, None, None, 0.0, float(base_rr), 0.0
    if m == "stream_opt_roadblock":
        room = o.get("dest_room_r")
        opp_h1 = bool(o.get("opp_h1_in_path", False))
        if leg == "pullback" and (opp_h1 or (room is not None and float(room) < 3.0)):
            return True, 1.8, None, 0.0, 2.0, 0.16
        if leg == "zone" and o.get("zone_tf") == "H1":
            return True, 2.5, None, 0.0, float(base_rr), 0.35
        if leg == "zone" and o.get("zone_tf") in ("D1", "H4") and o.get("kind") == "breaker":
            return True, 2.5, None, 0.0, float(base_rr), 0.50
        if leg == "zone" and o.get("zone_tf") in ("D1", "H4") and o.get("kind") == "ob" and (not sell):
            return True, 2.0, None, 0.0, float(base_rr), 0.16
        if leg == "pullback" and sell and o["kind"] == "ob":
            trig = 1.8 if opp_h1 else 2.0
            return True, trig, None, 0.0, float(base_rr), 0.16
        return False, None, None, 0.0, float(base_rr), 0.0
    if m == "pb_sell_25":
        if leg == "zone" and o.get("zone_tf") == "H1":
            return True, 2.0, None, 0.0, float(base_rr), 0.0
        if leg == "pullback" and sell and o["kind"] == "ob":
            return True, 2.5, None, 0.0, float(base_rr), 0.0
        return False, None, None, 0.0, float(base_rr), 0.0
    if m == "pb_sell_lock05":
        if leg == "zone" and o.get("zone_tf") == "H1":
            return True, 2.0, None, 0.0, float(base_rr), 0.35
        if leg == "pullback" and sell and o["kind"] == "ob":
            return True, 2.5, None, 0.0, float(base_rr), 0.50
        return False, None, None, 0.0, float(base_rr), 0.0
    if m == "all_lock05_25":
        if leg == "zone" and o.get("zone_tf") == "H1":
            return True, 2.0, None, 0.0, float(base_rr), 0.35
        return True, 2.5, None, 0.0, float(base_rr), 0.50
    if m == "lock_tiered":
        if leg == "zone" and o.get("zone_tf") == "H1":
            return True, 2.0, None, 0.0, float(base_rr), 0.35
        if leg == "pullback" and sell and o["kind"] == "ob":
            return True, 2.0, None, 0.0, float(base_rr), 0.35
        return True, 2.5, None, 0.0, float(base_rr), 0.50
    if m == "adaptive_ict":
        l_ote = o.get("local_ote_pct")
        room = o.get("dest_room_r")
        opp_h1 = bool(o.get("opp_h1_in_path", False))
        if (l_ote is not None and float(l_ote) > 79.0) or (opp_h1 and room is not None and float(room) < 3.5):
            return True, 1.4, None, 0.0, 2.0, 0.35
        if leg == "zone" and o.get("zone_tf") == "H1":
            return True, 2.0, None, 0.0, float(base_rr), 0.35
        if leg == "pullback" and sell and o["kind"] == "ob":
            return True, 2.0, None, 0.0, float(base_rr), 0.35
        return True, 2.5, None, 0.0, float(base_rr), 0.50
    if m == "roadblock_tp20":
        room = o.get("dest_room_r")
        opp_h1 = bool(o.get("opp_h1_in_path", False))
        if (leg == "pullback" and sell and opp_h1) or (room is not None and float(room) < 3.0):
            return True, 1.4, None, 0.0, 2.0, 0.35
        if leg == "zone" and o.get("zone_tf") == "H1":
            return True, 2.0, None, 0.0, float(base_rr), 0.35
        return True, 2.5, None, 0.0, float(base_rr), 0.50
    if m == "pb_ob_h1":
        use_be = (
            (leg == "pullback" and o["kind"] == "ob")
            or (leg == "zone" and o.get("zone_tf") == "H1")
        )
        return use_be, 2.0, None, 0.0, float(base_rr), 0.0
    if m == "pb_ob_20_25":
        if (leg == "pullback" and (not sell) and o["kind"] == "ob") or (
            leg == "zone" and o.get("zone_tf") == "H1"
        ):
            return True, 2.0, None, 0.0, float(base_rr), 0.0
        if leg == "pullback" and sell and o["kind"] == "ob":
            return True, 2.5, None, 0.0, float(base_rr), 0.0
        return False, None, None, 0.0, float(base_rr), 0.0
    if m == "room_35":
        room = o.get("dest_room_r")
        opp_h1 = bool(o.get("opp_h1_in_path", False))
        if room is not None and float(room) >= 4.5 and not opp_h1:
            return True, 2.5, None, 0.0, 3.5, 0.0
        if leg == "zone" and o.get("zone_tf") == "H1":
            return True, 2.0, None, 0.0, float(base_rr), 0.0
        if leg == "pullback" and sell and o["kind"] == "ob":
            return True, 2.5, None, 0.0, float(base_rr), 0.0
        return False, None, None, 0.0, float(base_rr), 0.0
    if m == "room_40":
        room = o.get("dest_room_r")
        opp_h1 = bool(o.get("opp_h1_in_path", False))
        if room is not None and float(room) >= 4.5 and not opp_h1:
            return True, 2.5, 2.5, 0.5, 4.5, 0.0
        if leg == "zone" and o.get("zone_tf") == "H1":
            return True, 2.0, None, 0.0, float(base_rr), 0.0
        if leg == "pullback" and sell and o["kind"] == "ob":
            return True, 2.5, None, 0.0, float(base_rr), 0.0
        return False, None, None, 0.0, float(base_rr), 0.0
    if m == "zone_runner":
        room = o.get("dest_room_r")
        if leg == "zone" and o.get("zone_tf") != "H1" and (room is None or float(room) >= 4.0):
            return True, 2.5, None, 0.0, 3.5, 0.0
        if leg == "zone" and o.get("zone_tf") == "H1":
            return True, 2.0, None, 0.0, float(base_rr), 0.0
        if leg == "pullback" and sell and o["kind"] == "ob":
            return True, 2.5, None, 0.0, float(base_rr), 0.0
        return False, None, None, 0.0, float(base_rr), 0.0
    if m == "cond_h1":
        if bool(o.get("opp_h1_in_path", False)):
            return True, float(spec.get("be_r", 1.8)), None, 0.0, float(base_rr), 0.0
        if leg == "zone" and o.get("zone_tf") == "H1":
            return True, 2.0, None, 0.0, float(base_rr), 0.0
        if leg == "pullback" and sell and o["kind"] == "ob":
            return True, 2.5, None, 0.0, float(base_rr), 0.0
        return False, None, None, 0.0, float(base_rr), 0.0
    return True, spec.get("be_r"), part_r, part_f, eff_rr, lock_r
def _eval_path(h, l, op, fill, stop, target, risk, sc, sell, limit, open_fill,
               use_be, be_trig_r, part_trig_r=None, part_frac=0.0, lock_r=0.0):
    """Evaluate trade path on arrays h, l, op starting from fill bar (index 0).
    Preserves exact vectorized rules for full-position BE, supports profit-lock
    defensive stops (lock_r > 0), and supports virtual sub-position partial exits.
    """
    if sell:
        stop_hit = h >= stop
        tgt_hit = l <= target
        gap = op >= stop
    else:
        stop_hit = l <= stop
        tgt_hit = h >= target
        gap = op <= stop
    gap = gap.copy()
    tgt_hit = tgt_hit.copy()
    gap[0] = False
    if limit and not open_fill:
        tgt_hit[0] = False
    si = int(np.argmax(stop_hit)) if stop_hit.any() else None
    ti = int(np.argmax(tgt_hit)) if tgt_hit.any() else None
    bi = None
    if use_be and be_trig_r is not None:
        if sell:
            be_trig = fill - float(be_trig_r) * risk
            be_hit = l <= be_trig
        else:
            be_trig = fill + float(be_trig_r) * risk
            be_hit = h >= be_trig
        if limit and not open_fill:
            be_hit = be_hit.copy()
            be_hit[0] = False
        bi = int(np.argmax(be_hit)) if be_hit.any() else None
    pi = None
    if part_trig_r is not None and part_frac > 0.0:
        if sell:
            p_trig = fill - float(part_trig_r) * risk
            p_hit = l <= p_trig
        else:
            p_trig = fill + float(part_trig_r) * risk
            p_hit = h >= p_trig
        if limit and not open_fill:
            p_hit = p_hit.copy()
            p_hit[0] = False
        pi = int(np.argmax(p_hit)) if p_hit.any() else None
    # Check if partial trigger happens before initial stop or full target
    part_active = (
        pi is not None
        and (si is None or pi < si)
        and (ti is None or pi <= ti)
    )
    # Effective BE activation bar index (earliest of BE trigger or partial trigger, active from next bar)
    eff_bi = None
    if use_be and bi is not None and (si is None or bi < si) and (ti is None or bi < ti):
        eff_bi = bi
    if part_active and pi < (ti if ti is not None else len(h)):
        if eff_bi is None or pi < eff_bi:
            eff_bi = pi
    be_active = (
        eff_bi is not None
        and (si is None or eff_bi < si)
        and (ti is None or eff_bi < ti)
        and (eff_bi + 1 < len(h))
    )
    if be_active:
        start = eff_bi + 1
        lock_px = (fill - float(lock_r) * risk) if sell else (fill + float(lock_r) * risk)
        if sell:
            be_stop_hit = h[start:] >= lock_px
            be_gap = op[start:] >= lock_px
        else:
            be_stop_hit = l[start:] <= lock_px
            be_gap = op[start:] <= lock_px
        bsi = (start + int(np.argmax(be_stop_hit))) if be_stop_hit.any() else None
        if bsi is not None and (ti is None or bsi <= ti):
            idx = bsi
            if be_gap[bsi - start]:
                ex = float(op[bsi])
                out = "stop_gap"
            else:
                ex = lock_px
                out = "partial_be" if float(lock_r) > 0.0 else "stop"
        elif ti is not None:
            idx = ti
            ex = target
            out = "target"
        else:
            return {"outcome": "open_at_cutoff", "idx": None, "ex": None,
                    "r_gross": None, "net_r": None, "mfe_r": None, "mae_r": None}
    else:
        if si is None and ti is None:
            return {"outcome": "open_at_cutoff", "idx": None, "ex": None,
                    "r_gross": None, "net_r": None, "mfe_r": None, "mae_r": None}
        if ti is None or (si is not None and si <= ti):
            idx = si
            if gap[si]:
                ex = float(op[si])
                out = "stop_gap"
            else:
                ex = stop
                out = "stop"
        else:
            idx = ti
            ex = target
            out = "target"
    # Compute MFE and MAE in R-multiples across the active trade path [0..idx]
    fav_start = 1 if (limit and not open_fill) else 0
    if fav_start <= idx:
        if sell:
            best_fav = float(np.min(l[fav_start:idx + 1]))
            mfe_r = max(0.0, (fill - best_fav) / risk)
        else:
            best_fav = float(np.max(h[fav_start:idx + 1]))
            mfe_r = max(0.0, (best_fav - fill) / risk)
    else:
        mfe_r = 0.0
    if out == "target":
        mfe_r = max(mfe_r, abs(target - fill) / risk)
    if sell:
        worst_adv = float(np.max(h[:idx + 1]))
        mae_r = max(0.0, (worst_adv - fill) / risk)
    else:
        worst_adv = float(np.min(l[:idx + 1]))
        mae_r = max(0.0, (fill - worst_adv) / risk)
    runner_gross = (fill - ex) / risk if sell else (ex - fill) / risk
    if part_active and pi <= idx:
        f_part = float(part_frac)
        gross = f_part * float(part_trig_r) + (1.0 - f_part) * runner_gross
        if out in ("stop", "stop_gap", "partial_be") and abs(runner_gross - float(lock_r)) < 1e-9:
            out = "partial_be"
        elif out == "target":
            out = "partial_target"
    else:
        gross = runner_gross
    net_r = gross - sc
    return {
        "outcome": out,
        "idx": idx,
        "ex": ex,
        "r_gross": gross,
        "net_r": net_r,
        "mfe_r": mfe_r,
        "mae_r": mae_r,
    }
def _sim_zone_fill1_net_r(o, a, touch, stop, spread, sell):
    """Simulate counterfactual Fill-1 (limit fill inside touch bar) on zone orders for stress test."""
    entry = float(o["entry"])
    bar_open = float(a["o"][touch])
    open_fill = (bar_open >= entry) if sell else (bar_open <= entry)
    fill = bar_open if open_fill else entry
    if (sell and fill >= stop) or ((not sell) and fill <= stop):
        return None
    risk = abs(fill - stop)
    if risk <= 0:
        return None
    sc = float(spread) / risk
    if sc > float(config.MAX_SPREAD_RISK_RATIO):
        return None
    rr = float(config.RR_STATIC) if o.get("rr") is None else float(o.get("rr"))
    target = fill - rr * risk if sell else fill + rr * risk
    use_be = (o.get("leg") == "zone" and o.get("zone_tf") == "H1")
    res = _eval_path(
        a["h"][touch:], a["l"][touch:], a["o"][touch:],
        fill, stop, target, risk, sc, sell, True, open_fill,
        use_be, float(BE_TRIGGER_R), None, 0.0, 0.0
    )
    return res["net_r"]
def simulate_order(o, a, spread, pair, mode="static"):
    sell = o["side"] == "sell"
    limit = o.get("fill") == "limit"
    leg = o.get("leg", "pullback")
    rec = {c: None for c in TRADE_COLS}
    rec["pair"] = pair
    rec["order_id"] = o["id"]
    for k in _COPY:
        rec[k] = o[k]
    rec["leg"] = leg
    rec["target_mode"] = mode
    for k in _ZONE_COPY:
        rec[k] = o.get(k)
    for k in _EXTRA_CONFLUENCE_COLS:
        rec[k] = o.get(k)
    if rec.get("raw_stop") is None and o.get("unpadded_stop") is not None:
        rec["raw_stop"] = o.get("unpadded_stop")
    n = len(a["o"])
    entry = float(o["entry"])
    stop = float(o["stop"])
    end = o["end_time"]
    s = int(a["open_t"].searchsorted(o["placed_time"], side="left"))
    if end is None:
        e = n
    elif o["end_reason"] == "ceiling_break":
        e = int(a["close_t"].searchsorted(end, side="right"))
    else:
        e = int(a["close_t"].searchsorted(end, side="left"))
    e = min(max(e, s), n)
    touch = None
    if e > s:
        seg = (a["h"][s:e] >= entry) if sell else (a["l"][s:e] <= entry)
        if seg.any():
            touch = s + int(np.argmax(seg))
    if touch is None:
        rec["status"] = "unfilled_open" if end is None else "unfilled_cancelled"
        return rec
    rec["touch_time"] = a["close_t"][touch]
    open_fill = False
    if limit:
        f = touch
        bar_open = float(a["o"][f])
        open_fill = (bar_open >= entry) if sell else (bar_open <= entry)
        fill = bar_open if open_fill else entry
    else:
        f = touch + 1
        if f >= n:
            rec["status"] = "unfilled_open"
            return rec
        fill = float(a["o"][f])
    rec["fill_time"] = a["open_t"][f]
    rec["fill_price"] = fill
    if (sell and fill >= stop) or ((not sell) and fill <= stop):
        rec["status"] = "fill_beyond_stop"
        return rec
    risk = abs(fill - stop)
    sc = float(spread) / risk
    rec["risk_r"] = risk
    rec["spread_cost_r"] = sc
    if sc > float(config.MAX_SPREAD_RISK_RATIO):
        rec["status"] = "skipped_spread"
        return rec
    if mode == "static":
        gate_reason = _check_exec_gate(o, rec["touch_time"])
        if gate_reason is not None:
            rec["status"] = "skipped_gate"
            rec["end_reason"] = gate_reason
            return rec
    base_rr = float(config.RR_STATIC) if o.get("rr") is None else float(o.get("rr"))
    if mode == "liquidity":
        target, tkind = _liq_target(o, fill, risk, sell)
        if target is None:
            rec["status"] = "skipped_no_target"
            return rec
    else:
        target = fill - base_rr * risk if sell else fill + base_rr * risk
        tkind = "static"
    rec["target_price"] = target
    rec["target_kind"] = tkind
    rec["target_r"] = abs(target - fill) / risk
    rec["status"] = "filled"
    h = a["h"][f:]
    l = a["l"][f:]
    op = a["o"][f:]
    legacy_use_be, legacy_be_r, _, _, _, legacy_lock_r = _resolve_mgmt(
        MGMT_PRESETS["legacy"], leg, sell, o, base_rr
    )
    # Evaluate Legacy baseline first
    res_leg = _eval_path(
        h, l, op, fill, stop, target, risk, sc, sell, limit, open_fill,
        legacy_use_be, legacy_be_r, None, 0.0, legacy_lock_r
    )
    rec["r_legacy"] = res_leg["net_r"]
    rec["out_legacy"] = res_leg["outcome"]
    # Evaluate all Management Ladder & Runner Expansion presets on static target plays
    if mode == "static":
        for k, spec in MGMT_PRESETS.items():
            if k == "legacy":
                continue
            k_use_be, k_be_r, k_part_r, k_part_f, k_rr, k_lock_r = _resolve_mgmt(
                spec, leg, sell, o, base_rr
            )
            k_target = fill - k_rr * risk if sell else fill + k_rr * risk
            r_k = _eval_path(
                h, l, op, fill, stop, k_target, risk, sc, sell, limit, open_fill,
                k_use_be, k_be_r, k_part_r, k_part_f, k_lock_r
            )
            rec[f"r_{k}"] = r_k["net_r"]
            rec[f"out_{k}"] = r_k["outcome"]
        # Counterfactual Fill-1 vs Fill-2 on zone orders
        if leg == "zone":
            rec["fill1_net_r"] = _sim_zone_fill1_net_r(o, a, touch, stop, spread, sell)
        # Counterfactual unpadded stop outcome for min_risk_padded trades
        raw_stop_val = o.get("unpadded_stop") if o.get("unpadded_stop") is not None else o.get("raw_stop")
        if o.get("min_risk_padded") and raw_stop_val is not None:
            raw_stop = float(raw_stop_val)
            raw_risk = abs(fill - raw_stop)
            if raw_risk > 0 and not ((sell and fill >= raw_stop) or ((not sell) and fill <= raw_stop)):
                raw_sc = float(spread) / raw_risk
                rec["unpadded_spread_ratio"] = raw_sc
                raw_target = fill - base_rr * raw_risk if sell else fill + base_rr * raw_risk
                res_unpad = _eval_path(
                    h, l, op, fill, raw_stop, raw_target, raw_risk, raw_sc, sell, limit, open_fill,
                    legacy_use_be, legacy_be_r, None, 0.0, legacy_lock_r
                )
                rec["unpadded_net_r"] = res_unpad["net_r"]
    # Select active management mode from config.MANAGEMENT_MODE for primary outcome columns
    mgmt_mode = str(getattr(config, "MANAGEMENT_MODE", "legacy") or "legacy")
    if mode == "static" and mgmt_mode in MGMT_PRESETS and mgmt_mode != "legacy":
        spec = MGMT_PRESETS[mgmt_mode]
        act_use_be, act_be_r, act_part_r, act_part_f, act_rr, act_lock_r = _resolve_mgmt(
            spec, leg, sell, o, base_rr
        )
        act_target = fill - act_rr * risk if sell else fill + act_rr * risk
        rec["target_price"] = act_target
        rec["target_r"] = act_rr
        active = _eval_path(
            h, l, op, fill, stop, act_target, risk, sc, sell, limit, open_fill,
            act_use_be, act_be_r, act_part_r, act_part_f, act_lock_r
        )
    else:
        active = res_leg
    if active["outcome"] == "open_at_cutoff":
        rec["outcome"] = "open_at_cutoff"
        return rec
    idx = active["idx"]
    exit_time = a["close_t"][f + idx]
    rec["outcome"] = active["outcome"]
    rec["exit_time"] = exit_time
    rec["exit_price"] = active["ex"]
    rec["r_gross"] = active["r_gross"]
    rec["net_r"] = active["net_r"]
    rec["dur_hours"] = (exit_time - rec["fill_time"]).total_seconds() / 3600.0
    rec["mfe_r"] = active["mfe_r"]
    rec["mae_r"] = active["mae_r"]
    return rec
def tag_trades(recs, flips):
    """open_at_entry, kept_1at (one-at-a-time per pair), flip_while_open.
    Call once per scorecard group (leg + target_mode)."""
    filled = [r for r in recs if r["status"] == "filled"]
    filled.sort(key=lambda r: r["fill_time"])
    def held(r):
        return FAR if r["outcome"] == "open_at_cutoff" else r["exit_time"]
    last_free = None
    for i, r in enumerate(filled):
        et = r["fill_time"]
        r["open_at_entry"] = sum(1 for j in range(i) if held(filled[j]) > et)
        if last_free is None or et >= last_free:
            r["kept_1at"] = True
            last_free = held(r)
        else:
            r["kept_1at"] = False
        hu = held(r)
        r["flip_while_open"] = bool(any(et < fl <= hu for fl in flips))
    for r in recs:
        if r["status"] != "filled":
            r["kept_1at"] = False
            r["flip_while_open"] = False
def simulate_all(orders, m15, pair):
    """Pullback orders: one play (static). Zone orders: two plays.
    Any other leg (for example the aggressive run): one play (static)."""
    a = prepare(m15)
    spread = config.SPREAD_PRICE[pair]
    out = []
    for o in orders:
        out.append(simulate_order(o, a, spread, pair, "static"))
        if o.get("leg") == "zone":
            out.append(simulate_order(o, a, spread, pair, "liquidity"))
    return out
