"""SMC Research Engine Configuration."""
# ----- Pairs (28 total: 11 original + 17 crosses) -----
PAIRS = [
    # Original 11
    "eurusd", "gbpusd", "usdjpy", "audusd", "usdcad", "usdchf", "nzdusd", "eurjpy", "gbpjpy", "eurgbp", "audjpy",
    # New 17 Crosses
    "eurchf", "eurcad", "euraud", "eurnzd", "gbpchf", "gbpcad", "gbpaud", "gbpnzd",
    "audcad", "audchf", "audnzd", "nzdjpy", "nzdcad", "nzdchf", "cadjpy", "cadchf", "chfjpy"
]
PAIR_GROUPS = {
    "eurusd": "usd_major", "gbpusd": "usd_major", "usdjpy": "usd_major", "audusd": "usd_major",
    "usdcad": "usd_major", "usdchf": "usd_major", "nzdusd": "usd_major",
    "eurgbp": "eur_cross", "eurjpy": "eur_cross", "eurchf": "eur_cross", "eurcad": "eur_cross",
    "euraud": "eur_cross", "eurnzd": "eur_cross",
    "gbpchf": "gbp_cross", "gbpcad": "gbp_cross", "gbpaud": "gbp_cross", "gbpnzd": "gbp_cross",
    "audjpy": "jpy_cross", "gbpjpy": "jpy_cross", "nzdjpy": "nzd_cross" if False else "jpy_cross", "cadjpy": "jpy_cross", "chfjpy": "jpy_cross",
    "audcad": "commodity_cross", "audchf": "commodity_cross", "audnzd": "commodity_cross",
    "nzdcad": "commodity_cross", "nzdchf": "commodity_cross", "cadchf": "commodity_cross"
}
PAIR_COHORTS = {p: ("original_11" if p in PAIRS[:11] else "new_17") for p in PAIRS}
GRANULARITY = 900
ATR_PERIOD = 14
STRUCTURE_SWING_N = 2
LIQUIDITY_SWING_N = 2
FVG_MIN_SIZE_ATR = 0.05
EQ_LOWS_TOLERANCE_ATR = 0.15
EQ_LOWS_MIN_BARS = 4
EQ_LOWS_MAX_BARS = 120
EQ_LOWS_MIN_CLUSTER = 2
SWING_POOL_MAX_AGE_H1 = 240
SWING_POOL_MAX_AGE_H4 = 60
PDH_PDL_LOOKBACK_DAYS = 3
PWH_PWL_LOOKBACK_WEEKS = 2
PMH_PML_LOOKBACK_MONTHS = 2
OB_MITIGATION_START_OFFSET = 3
OB_SEARCH_BACK_MAX = 5
OB_BREAKER_SEARCH_BACK = 10
SWEEP_RECLAIM_WINDOW = 3
REPORTS_DIR = "reports"
D1_SWING_N = 3
# --- Practice / exam split (LOCKED, never move) ---
# Practice years: 2016-01-03 up to (not including) PRACTICE_END -- free tuning.
# Exam years: PRACTICE_END onward -- sealed, run once per locked strategy version.
# The Phase 4 practice runner only loads bars that have fully CLOSED by this time.
PRACTICE_END = "2022-07-01"
# --- Phase 4: assumed typical retail spreads (NOT real broker data) ---
# Values are in raw price units (already pip-size-adjusted per pair),
# i.e. directly comparable to price differences in OHLC data.
SPREAD_PRICE = {
    # Original 11
    "eurusd": 0.00010,  # 1.0 pip
    "gbpusd": 0.00015,  # 1.5 pip
    "usdjpy": 0.010,    # 1.0 pip (JPY pip = 0.01)
    "audusd": 0.00012,  # 1.2 pip
    "usdcad": 0.00015,  # 1.5 pip
    "usdchf": 0.00018,  # 1.8 pip
    "nzdusd": 0.00020,  # 2.0 pip
    "eurjpy": 0.020,    # 2.0 pip
    "gbpjpy": 0.030,    # 3.0 pip
    "eurgbp": 0.00018,  # 1.8 pip
    "audjpy": 0.020,    # 2.0 pip
    # New 17 Crosses (typical retail spread ~2.0 pips)
    "eurchf": 0.00020,
    "eurcad": 0.00020,
    "euraud": 0.00020,
    "eurnzd": 0.00020,
    "gbpchf": 0.00020,
    "gbpcad": 0.00020,
    "gbpaud": 0.00020,
    "gbpnzd": 0.00020,
    "audcad": 0.00020,
    "audchf": 0.00020,
    "audnzd": 0.00020,
    "nzdjpy": 0.020,
    "nzdcad": 0.00020,
    "nzdchf": 0.00020,
    "cadjpy": 0.020,
    "cadchf": 0.020,
    "chfjpy": 0.020,
}
MAX_SPREAD_RISK_RATIO = 0.15
MIN_TARGET_R = 3.0
TIME_STOP_H1_BARS = 48
# ======================================================================
# Phase 4 rebuild (SMC cycle engine) -- ADDITIONS ONLY, nothing above changed
# ======================================================================
STOP_BUFFER_ATR = 0.2          # stop = far edge -/+ 0.2 x ATR(H1,14) (replaces the old 0.1)
H4_SWING_N = 2                 # candles each side for H4 swings
LTF_TF = "M15"                 # lower timeframe of the cycle
LTF_SWING_N = 2                # candles each side for M15 swings
BIAS_FIRST_READ_SWINGS = 5     # counted swings for the first read of bias
RR_STATIC = 3.0                # static target = 3R
# --- Switches (defaults; each one is measured, not guessed) ---
TRADE_USED_POIS = False            # False = fresh POIs only; True = used POIs may trade too
PULLBACK_SELL_REQUIRES_FVG = False # FVG not needed for the pullback sell
OB_NO_IDM_REQUIRES_FVG = True      # OB entry without inducement needs an FVG in the CHoCH leg
LTF_STACK_ENTRIES = False          # LTF stack-breaker buys: off by default, measured
ALLOW_STACKING = True              # several zone buys may be open at once
WRONG_COLOUR_SEARCH_DIRECTION = "back"  # assumption 21: look back for the right-colour candle
# --- Bias timeframes (V3 test; default keeps V1 behaviour) ---
# "both" = D1 and H4 must agree.  "h4" = H4 alone decides the bias.
BIAS_TIMEFRAMES = "both"
# ======================================================================
# MAJOR-SWING REBUILD (his chart rules) -- ADDITIONS ONLY
# MAJOR_HTF is False by default, so every old variant and old test behaves
# exactly as before. A new variant in run_cycle.py turns it on.
# ======================================================================
MAJOR_HTF = False              # True = H4/D1 use Major swings (N below) and the 3-swing first read
MAJOR_H4_SWING_N = 8           # same N as his approved TradingView chart
MAJOR_D1_SWING_N = 8
MAJOR_BIAS_FIRST_READ = 3      # his choice A: 3 counted Major swings for the first read
ZONE_CANCEL_PIPS = 150         # cancel a pending zone order if price runs this far from entry
# ======================================================================
# PHASE 1-4 ICT/SMC QUANT UPGRADE CONTROLS
# ======================================================================
# --- Phase 1 & 2: Trade Management, Profit-Lock & Adaptive Target Ladder ---
# Options:
#   "legacy"               : Baseline asymmetric BE@2.0R (only PB OB Sell & H1 Zone)
#   "stream_opt_lock"      : Stream-Optimal Profit-Lock (+0.16R lock @ 1.8R/2.0R on PB Sell, +0.16R @ 2.0R on D1/H4 OB Buy, +0.35R @ 2.5R on H1 Zone; No BE on D1/H4 OB Sell & PB Buy)
#   "stream_opt_roadblock" : Roadblock-Adaptive Profit-Lock: lock +0.35R @ 1.8R if opposing H1 roadblock, else standard stream_opt_lock
#   "pb_sell_be25"         : Stream BE@2.5R on PB OB Sell & BE@2.0R on H1 Zone; all others No BE
#   "pb_sell_lock05"       : Profit-Lock +0.50R @ +2.5R on PB Sell & +0.35R @ +2.0R on H1 Zone (No spread loss!)
#   "all_lock05_25"        : Profit-Lock +0.50R @ +2.5R on All Streams (+0.35R @ +2.0R on H1 Zone)
#   "lock_tiered"          : Tiered Profit-Lock (+0.35R @ +2.0R on PB Sell/H1, +1.0R @ +2.5R on All Streams)
#   "adaptive_ict"         : Adaptive +2.0R TP on Deep Local Leg (>79%) / Tight H1 Roadblock + Profit-Lock
#   "roadblock_tp20"       : Scale TP to +2.0R when opp_h1_in_path or dest_room_r < 3.5R + Profit-Lock
#   "no_be"                : Pure static 1:3 on all streams (no break-even)
#   "runner_p20_40"        : 50% Partial at +2.0R + BE@2.0R, 50% Runner to +4.0R
#   "runner_p25_45"        : 50% Partial at +2.5R + BE@2.5R, 50% Runner to +4.5R
#   "room_tp35"            : Expand Target to +3.5R when HTF dest_room_r >= 4.5R (+ pb_sell_be25)
#   "room_tp40"            : Expand Target to +4.0R when HTF dest_room_r >= 5.0R (+ pb_sell_be25)
#   "zone_tp40_pb25"       : Expand D1/H4 Deep Zone Target to +4.0R + PB Sell BE@2.5R
#   "cond_be_h1"           : Defensive BE@1.8R ONLY when opp_h1_in_path == True (+ pb_sell_be25)
MANAGEMENT_MODE = "stream_opt_lock"
# --- Phase 2: Stop Hygiene, H1 Zone Refinement & Destination Room ---
SKIP_MIN_RISK_PADDED = False       # True = skip tight-stop orders that fail spread ratio instead of padding stop
ZONE_PAD_STOP_FROM_EDGE = False    # False = preserve full mid +/- min_risk stop distance on D1/H4 & H1 Zone OBs
PB_BUY_MIN_RISK_PADDING = False    # True = also pad min_risk on Pullback OB Buy orders (optional)
ZONE_H1_REFINEMENT = False         # True = refine D1/H4 zones down to clean H1 POI in zone.py
ZONE_CLEAN_BUY_ONLY = False        # False in zone.py so state machine is unperturbed; gated causally at fill in simulate_orders.py
PB_REQUIRE_DEST_ROOM = False       # True = require Pullback 3R target to sit before opposing D1/H4 zone
PB_DEST_ROOM_BUFFER_R = 0.0        # Extra R buffer before opposing D1/H4 zone edge (0.0R or 0.5R)
PB_BLOCK_OPPOSING_H1_PATH = False  # True = skip pullback if a fresh opposing H1 zone sits in path to 3R
# --- Phase 3: ICT Confluences & Symmetry A/B Switches ---
ZONE_REQUIRE_DISCOUNT_PREMIUM = False  # True = Zone Buy in lower 50% (Discount), Zone Sell in upper 50% (Premium)
PB_REQUIRE_DISCOUNT_PREMIUM = False    # True = Pullback entry must be >= 50% into dealing range
PB_REQUIRE_OTE = False                 # True = Pullback entry must be in >= 62% OTE zone
PB_MIN_LOCAL_OTE_PCT = 0.0             # > 0.0 = skip Pullback orders with local_ote_pct < threshold
PB_MAX_LOCAL_OTE_PCT = 0.0             # > 0.0 = skip Pullback orders with local_ote_pct > threshold (both sides)
PB_BUY_MAX_LOCAL_OTE_PCT = 0.0         # 0.0 = do not perturb cycle.py state machine pre-order
PB_SELL_EXPIRY_HOURS = 48              # Keep 48h in cycle.py state machine; fresh <=24h gated causally at fill in simulate_orders.py
PB_REQUIRE_FVG_OVERLAP = False         # True = M15 OB must overlap an M15 FVG
PB_REQUIRE_SWEEP_RECLAIM = False       # True = Impulse ceiling must sweep & reclaim a prior liquidity level
PB_MIN_DISP_BODY_ATR = 0.0             # > 0.0 = require CHoCH displacement candle body >= X * ATR
KILLZONE_ONLY = False                  # True = only place orders inside London/NY/Asian Killzones (NY local time)
SYM_SAME_BAR_SKIP_BOTH = False         # True = apply same-bar touch skip symmetrically to both Buy and Sell
SYM_SPENT_ZONE_BOTH = False            # True = apply spent-zone early exit symmetrically to Zone Buy and Sell
SYM_EXPIRY_48H_BOTH = False            # True = apply 48h pending order expiry symmetrically to PB Buy and Sell
# --- Causal Fill-Time Execution Gates (applied in simulate_orders.py without perturbing state machines) ---
# TEST 2 (sell-side gates removed). To revert to Test 1 master: NO_LONDON_SNAP_PBS=True, FRESH_PBS_HOURS=24.0, MIN_PB_SELL_ROOM_R=3.0, NO_NY_AM_DEEP_PBS=True
EXEC_GATE_NO_LONDON_SNAP_PBS = False   # Skip Counter-Trend PB Sell placed in London (06-12 UTC) that snaps back to fill in <= 4h (Test 1: True)
EXEC_GATE_FRESH_PBS_HOURS = 48.0       # Skip Counter-Trend PB Sell when touch_time - placed_time > X hours (Test 1: 24.0; 48.0 = same as state machine expiry)
EXEC_GATE_FRESH_PB_ALL_HOURS = 0.0     # > 0.0 = skip any Pullback (Buy or Sell) when touch_time - placed_time > X hours (0.0 = disabled)
EXEC_GATE_CLEAN_DEEP_ZBUY = True       # Skip D1/H4 Zone OB Buy when not h1_refined_ok AND in Premium (deal_pct >= 50%)
EXEC_GATE_MIN_PB_SELL_ROOM_R = 0.0     # Skip Counter-Trend PB Sell when opposing HTF zone blocks < X target room (Test 1: 3.0; 0.0 = disabled)
EXEC_GATE_MIN_PB_ALL_ROOM_R = 0.0      # > 0.0 = skip any Pullback (Buy or Sell) when opposing HTF zone blocks < X target room (0.0 = disabled)
EXEC_GATE_NO_NY_AM_DEEP_PBS = False    # Skip Counter-Trend PB Sell in NY_AM_KZ when deep in dealing range (deal_pct >= 50%) (Test 1: True)
EXEC_GATE_PB_BUY_TIGHT_ROOM = True     # Skip Counter-Trend PB Buy when opposing HTF zone sits in tight 3.0R - 4.5R band
EXEC_GATE_MAX_PB_BUY_LOCAL_OTE = 79.0  # Skip Counter-Trend PB Buy when local_ote_pct > 79% without FVG overlap
# --- Phase 4: Stream Expansion & Portfolio Controls ---
H1_STREAM_ENABLED = True               # False = cleanly disable H1 continuation stream
H1_CONTINUATION_EXPANDED = False       # False = strict 48h fresh H1 zone / 24h scan / 0.50 ATR IDM (produces +8.1R to +9.1R on H1 stream)
ZONE_SYM_BOS_UNLOCK = True             # True = unlock _zbos symmetrically on Bullish D1/H4 zones (fixes z_bos_cleared_by_choch=2964 bottleneck)
ZONE_UNICORN_BREAKER_ENABLED = True    # True = allow high-win-rate Unicorn (Breaker + FVG overlap) entries inside With-Trend D1/H4 & H1 Zones
ENFORCE_ONE_AT_A_TIME = False          # True = use kept_1at (one trade at a time per pair) as main scorecard
# --- SMC Bottleneck Upgrade Controls (D1 Macro Retracement & Direct MSS/FVG Entries) ---
D1_RETRACE_KEEP_SCAN = True            # True = retain scan_mode when H4 retraces into fresh D1 OB (preserves macro D1 bias)
D1_RETRACE_KEEP_PULL = False           # True = retain pullback tracking when H4 retraces into fresh D1 OB (TESTED, REJECTED: -53.96R vs Test 1, keep False)
ZONE_ALLOW_MSS_FVG_DIRECT = True       # True = allow M15 MSS/CHoCH direct entry in D1/H4 zones when backed by sweep + high-displacement FVG
ZONE_OB_NO_IDM_REQUIRES_FVG = True     # True = require FVG in CHoCH leg for direct M15 MSS Zone OB entry
H1_ALLOW_MSS_FVG_DIRECT = True         # True = allow M15 MSS/CHoCH direct entry in H1 zones when backed by sweep + high-displacement FVG
H1_OB_NO_IDM_REQUIRES_FVG = True       # True = require FVG in CHoCH leg for direct M15 MSS H1 OB entry
MSS_MIN_DISPLACEMENT_ATR = 0.80        # Minimum FVG size / impulse displacement (in H1 ATR) required for direct MSS entry without secondary IDM
