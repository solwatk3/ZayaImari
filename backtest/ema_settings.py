"""
ema_settings.py

Every number the EMA crossing strategy (Version 1) uses lives here.
Change a value, save the file, and run ema_backtest.py again.
These are the mentor's starting test assumptions, not final rules.

The supply-and-demand strategy keeps its own settings in settings.py.
"""

# ---------------------------------------------------------------
# MARKETS AND DATA
# ---------------------------------------------------------------

# Which symbol stands in for MNQ. Alpaca has no futures data, so QQQ
# (which follows the same Nasdaq index) is used and scaled to MNQ size.
SYMBOLS = ["QQQ"]

# Candle size in minutes. The strategy is built for 1-minute candles.
TIMEFRAME_MINUTES = 5

# Date range for the backtest, written as "YYYY-MM-DD".
# The end date comes from END_DATE in settings.py (empty = up to yesterday).
START_DATE = "2021-01-01"

# Last day of price data to load, "YYYY-MM-DD". Empty = END_DATE in
# settings.py (up to yesterday). Set it to use a data file you already
# saved, e.g. "2026-12-10" for 2021 onward or "2020-12-31" for the
# 2016-2020 file (with START_DATE "2016-01-01"). A matching saved file is
# loaded without downloading anything.
DATA_END_DATE = "2026-12-10"

# QQQ price times this number = roughly the MNQ price. Every QQQ price is
# multiplied by it and rounded to the nearest MNQ tick, so the 1-point
# stop buffer, tick slippage and $2 per point work like real MNQ.
# PLACEHOLDER: replace the whole QQQ stand-in with real MNQ data later.
QQQ_TO_MNQ = 41.0

# All times below are in this time zone.
TIMEZONE = "America/Chicago"

# ---------------------------------------------------------------
# TRADING HOURS (Central Time, 24-hour clock)
# ---------------------------------------------------------------

# New trades can only START (enter) between these two times.
ENTRY_WINDOW_START = "08:30"
ENTRY_WINDOW_END = "14:30"

# Any open trade is closed at the open of this candle. Nothing held overnight.
FORCE_CLOSE_TIME = "14:55"

# ---------------------------------------------------------------
# INDICATORS
# ---------------------------------------------------------------

# The three moving averages (EMA = exponential moving average).
# Price crossing the FAST one is the signal. The other two confirm the trend.
EMA_FAST = 9
EMA_MID = 21
EMA_SLOW = 50

# VWAP (volume-weighted average price) starts fresh at this time each day.
VWAP_RESET_TIME = "08:30"

# ---------------------------------------------------------------
# ENTRY (how the bot gets in after a 9 EMA crossover)
# ---------------------------------------------------------------

# crossover = enter at the next candle's open right after the crossover (original rule).
# retest_touch = after the crossover, wait for one candle completely past the 9 EMA,
# then a candle that touches the 9 EMA again; enter at the next candle's open (Version A).
# retest_rejection = same, but the touch candle must also close back past the 9 EMA in
# the trade direction and be green for longs / red for shorts (Version B).
ENTRY_MODE = "retest_touch"

# Retest modes only: the touch must happen within this many candles after the
# crossover candle (6 = 30 minutes, 12 = 60 minutes on 5-minute candles).
RETEST_WINDOW_CANDLES = 6

# Which trades to take: "both" = longs and shorts (original), "long" = longs
# only (short signals are still watched, so they cancel setups the same way,
# but no short trade is opened).
TRADE_DIRECTION = "both"

# ---------------------------------------------------------------
# STOP-LOSS (swing-based)
# ---------------------------------------------------------------

# How many candles on EACH side a low (or high) must beat to count as a
# swing low (or swing high). 2 = lower than the 2 before and the 2 after.
SWING_CANDLES = 2

# Extra room in MNQ points placed beyond the swing for the stop.
STOP_BUFFER_POINTS = 1.0

# ---------------------------------------------------------------
# PROFIT MANAGEMENT (R = distance from entry to the starting stop)
# ---------------------------------------------------------------

# At this much profit, move the stop to the entry price (breakeven).
BREAKEVEN_AT_R = 1.0

# At this much profit, move the stop to lock in LOCK_IN_R of profit.
LOCK_AT_R = 2.0
LOCK_IN_R = 1.0

# Once LOCK_AT_R is reached, keep the stop this many R behind the best
# price reached so far.
TRAIL_BY_R = 1.0

# Profit level (in R) where the trailing stop STARTS following price.
# 2.0 = the original rule (trail only after +2R). 1.0 = trail from +1R.
TRAIL_START_AT_R = 2.0

# Close the whole trade as soon as price reaches this much profit (in R).
# 0 = off (the original rule: no profit target, let the trailing stop run).
TAKE_PROFIT_AT_R = 2

# ---------------------------------------------------------------
# CONTRACT, COSTS AND ACCOUNT
# ---------------------------------------------------------------

# Contracts per trade. Version 1 = 1, and no adding contracts.
CONTRACTS = 1

# MNQ facts: one point is worth $2 per contract, prices move in 0.25 steps.
POINT_VALUE = 2.0
TICK_SIZE = 0.25

# Commission in dollars per contract, each way (in and out).
# PLACEHOLDER: replace with your real AMP Futures rate.
COMMISSION_PER_SIDE = 0.62

# Slippage: how many ticks worse than expected each fill gets, each way.
SLIPPAGE_TICKS = 1

# Fake starting balance for the backtest (used for the % numbers).
STARTING_CAPITAL = 10000

# ---------------------------------------------------------------
# SAFETY LIMITS (off for the first backtest, per the mentor)
# ---------------------------------------------------------------

# Stop taking new trades for the day after losing this many dollars
# (after costs). 0 = off.
DAILY_LOSS_LIMIT = 0

# Skip any trade whose starting stop is more than this many MNQ points
# away. 0 = off.
MAX_STOP_POINTS = 0

# ---------------------------------------------------------------
# TREND VS CHOP FILTER (mentor approved the definitions Dec 13, 2026)
# ---------------------------------------------------------------

# Skips a trade when the market looks choppy at the moment of entry.
# Measured on the close of the candle that triggers the entry (no look-ahead).
# Entries, stops, targets and costs do not change. A skipped setup is not
# replaced. Choices: off = no filter (the normal strategy), ema_slope = the
# 50 EMA must be sloping firmly in the trade direction, adx = ADX must show a
# strong trend, chop = the Choppiness Index must not show sideways chop.
REGIME_FILTER = "off"

# How many candles the trend indicators look back (ATR, ADX and the
# Choppiness Index). 14 is the standard textbook value.
FILTER_PERIOD = 14

# EMA slope filter: the 50 EMA move over this many candles (12 = 1 hour on
# 5-minute candles), divided by ATR (the average candle size) so it means the
# same thing at any price level.
SLOPE_CANDLES = 12

# EMA slope filter: the smallest slope (in ATRs, in the trade direction) that
# still counts as a firm trend. LOCKED: the median slope of all entry-window
# candles in 2021-2024 (market data only, never trade results). Do not tune.
# Worked out Dec 13, 2026: median 0.833 over 73,101 candles, rounded to 0.83.
EMA_SLOPE_MIN = 0.83

# ADX filter: take the trade only if ADX is at or above this. 25 is the
# standard textbook "trending" level. LOCKED for the Dec 13 tests.
ADX_MIN = 25

# Choppiness filter: skip the trade if the Choppiness Index is above this.
# It scores 0 (smooth trend) to 100 (sideways). 61.8 is the standard
# "choppy" level. LOCKED for the Dec 13 tests.
CHOP_MAX = 61.8

# ---------------------------------------------------------------
# MIDDAY RULE (mentor approved Dec 14, 2026)
# ---------------------------------------------------------------

# Extra rule for entries that would fill between MIDDAY_START and MIDDAY_END.
# Checked on the close of the candle that triggers the entry; the window uses
# the entry's fill time (the next candle's open). Other times are unchanged.
# Choices: off = no midday rule (the normal strategy), skip = no new entries
# in the window, stricter_slope = the 50 EMA slope must be at least
# MIDDAY_SLOPE_MIN in the window, with_day = longs only if price is above the
# day's 8:30 open and shorts only if below it, in the window.
MIDDAY_RULE = "off"

# The midday window, Central Time. The end time itself is outside the window
# (10:00 to 12:00 = entries filling from 10:00 through 11:55).
MIDDAY_START = "10:00"
MIDDAY_END = "12:00"

# stricter_slope only: the smallest 50 EMA slope (in ATRs, in the trade
# direction) allowed in the window. LOCKED at 1.25 for the Dec 15 tests.
MIDDAY_SLOPE_MIN = 1.25

# ---------------------------------------------------------------
# SCALING IN (mentor approved Dec 14, 2026; a separate test)
# ---------------------------------------------------------------

# Adds a second contract to a winning trade. When contract 1 reaches
# SCALE_IN_AT_R (the same moment its stop moves to breakeven), contract 2 is
# bought at the next candle's open, with its own commission and slippage.
# Skipped if price is already back at contract 2's stop. While either contract
# is open, no new trade starts (one position at a time). Choices for contract 2's
# starting stop: off = no scaling in (the normal one-contract strategy),
# entry = contract 1's entry price (both share one stop), halfway = halfway
# between contract 1's entry and contract 2's entry (about +0.5R, tighter).
SCALE_IN_STOP = "off"

# How the two contracts exit. both_2r = both close at contract 1's original 2R
# target. trail_9 / trail_21 = contract 1 closes at 2R; at that moment
# contract 2's stop moves to at least its own entry price, then after each
# candle closes it moves to the 9 (or 21) EMA minus SCALE_IN_TRAIL_BUFFER_POINTS
# (plus for shorts), never backward. Anything still open closes at the end of day.
SCALE_IN_EXIT = "both_2r"

# Profit level (in contract 1's R) that adds contract 2. LOCKED at 1.0.
SCALE_IN_AT_R = 1.0

# Room in MNQ points between the EMA and contract 2's trailing stop.
SCALE_IN_TRAIL_BUFFER_POINTS = 1.0
