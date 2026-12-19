"""
nia_settings.py

Every number Nia 2.0 uses, in one place. These come straight from the signed
rulebook (docs/nia-2-rulebook-v1.1.md, Version 1.1, signed 2026-12-18 by Sol and J).
Version 1.1 removed the 1-hour overlap chop rule and added the 5-minute EMA slope filter.

The rulebook is frozen. Do NOT change a number here to make results look
better. A change means Version 1.1 of the rulebook, with the reason written
down, and a brand new test.

This file is separate from ema_settings.py on purpose: EMA Cross keeps its own
commission (0.62) so its old results never shift.
"""

# ---------------------------------------------------------------------------
# Market and data (rulebook section 2)
# ---------------------------------------------------------------------------
SYMBOL = "QQQ"
TIMEZONE = "America/Chicago"

# QQQ prices x 41 stand in for MNQ, rounded to the MNQ tick.
QQQ_TO_MNQ = 41.0
TICK_SIZE = 0.25          # 1 MNQ tick = 0.25 points
POINT_VALUE = 2.0         # 1 MNQ point = $2, so 1 tick = $0.50

# The test period (one period, rulebook section 2).
TEST_START = "2016-01-04"
TEST_END = "2026-12-04"

# ---------------------------------------------------------------------------
# Indicators (rulebook sections 2-4)
# ---------------------------------------------------------------------------
ATR_LENGTH = 14           # 5-minute ATR(14), Wilder version, across days
SWING_SIDE = 2            # a swing needs 2 candles on each side (1h and 5m)
CHOP_FILTER = False       # v1.1: the 1-hour overlap chop rule is OFF (v1.0 had it on)
CHOP_CANDLES = 8          # v1.0 only: chop looked at the last 8 completed 1-hour candles
CHOP_OVERLAP = 0.60       # v1.0 only: chop when their average overlap was 60% or more

# Slope filter (v1.1, rulebook section 3): the 5-minute 50 EMA must be moving.
SLOPE_EMA = 50            # 50 EMA of the 5-minute closes, running across days
SLOPE_CANDLES = 12        # how far it moved over the last 12 candles (1 hour)
SLOPE_MIN = 0.83          # in ATRs: longs need +0.83 or more, shorts -0.83 or less (Dec 13 value, not tuned)

# ---------------------------------------------------------------------------
# Setup (rulebook section 4)
# ---------------------------------------------------------------------------
PULLBACK_ATR = 0.5        # pullback low must come within 0.5 x ATR of the level
EXPIRE_BELOW_ATR = 0.5    # setup ends if a candle closes more than 0.5 x ATR past the level
PULLBACK_WINDOW = 12      # 12 five-minute candles (1 hour) to get a pullback

# ---------------------------------------------------------------------------
# Stop, target and costs (rulebook section 5)
# ---------------------------------------------------------------------------
STOP_ATR = 1.5            # stop = 1.5 x ATR away from the entry fill
TARGET_R = 2.0            # target = 2R
COMMISSION_PER_SIDE = 0.61   # Sol's AMP statement 2026-07-13, all-in
SLIPPAGE_TICKS = 1        # 1 tick on market fills (entry, stop, 11:30 close)
EST_COST = 2.22           # = 2 x $0.61 commission + 2 x 1 tick slippage ($0.50); nia_strategy checks this sum
MAX_COST_SHARE = 0.10     # skip a setup when cost is more than 10% of the dollar risk

# ---------------------------------------------------------------------------
# Breakeven (Test B only, rulebook section 7)
# ---------------------------------------------------------------------------
BREAKEVEN_AT_R = 1.0      # move the stop to the entry fill once +1R is reached

# ---------------------------------------------------------------------------
# Daily rules (rulebook section 8), times in Central Time
# ---------------------------------------------------------------------------
FIRST_ENTRY = "08:35"     # earliest entry (candle open time)
LAST_ENTRY = "11:25"      # latest entry (an entry at or after 11:30 is not allowed)
CLOSE_ALL = "11:30"       # any open trade closes at the 11:30 price
MAX_TRADES_PER_DAY = 3
MAX_LOSSES_IN_A_ROW = 2   # stop for the day after 2 stop-outs in a row
DAILY_LOSS_LIMIT_R = -2.0 # no new entries once the day's net R is -2R or worse

# ---------------------------------------------------------------------------
# Test run (which test the dashboard records)
# ---------------------------------------------------------------------------
# A = fixed stop (PRIMARY, decides pass or fail). B = breakeven at +1R (comparison).
# Both use the same entries; only how a trade ends is different (rulebook section 7).
TEST_MODE = "A"

# Starting balance, only so the dashboard can show dollar and % numbers.
# Nia is judged in R (rulebook section 10), not dollars.
STARTING_CAPITAL = 10000
