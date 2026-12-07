"""
settings.py

Every number the bot uses lives here.
Change a value, save the file, and run the backtest again.
You never need to touch the strategy code to try a different setting.
"""

# ---------------------------------------------------------------
# MARKETS AND DATA
# ---------------------------------------------------------------

# Which symbols to test. QQQ tracks the Nasdaq (like NQ futures),
# SPY tracks the S&P 500 (like ES futures).
SYMBOLS = ["QQQ", "SPY", "BBB"]

# Candle size in minutes. The strategy is built for 5-minute candles.
TIMEFRAME_MINUTES = 5

# Date range for the backtest, written as "YYYY-MM-DD".
# END_DATE = None means "up to yesterday".
START_DATE = "2021-01-01"
END_DATE = None

# Where Alpaca gets its price data from.
# "sip" = full market data (best). "iex" = one exchange only (backup).
# If you get a "subscription does not permit" error, change this to "iex".
DATA_FEED = "sip"

# All times below are in this time zone.
TIMEZONE = "America/Chicago"

# ---------------------------------------------------------------
# TRADING HOURS (Central Time, 24-hour clock)
# ---------------------------------------------------------------

# The bot only looks for new setups between these two times.
TRADE_WINDOW_START = "08:30"
TRADE_WINDOW_END = "11:30"   # zones also expire at this time

# Any trade still open at this time gets closed. Nothing is held overnight.
FORCE_CLOSE_TIME = "14:45"

# ---------------------------------------------------------------
# STRATEGY RULES
# ---------------------------------------------------------------

# How many candles on EACH side a peak or dip needs to count as a
# swing high or swing low. Bigger = fewer, stronger swings but slower signals.
SWING_STRENGTH = 3

# True = a candle must CLOSE past the swing level to count as a break
# of structure. False = a wick poking through is enough.
BOS_REQUIRES_CLOSE = True

# A break of structure only counts if the breaking candle is a real push.
# Its body (open to close) must be at least this fraction of a normal
# candle's size (the average high-to-low of the last BOS_AVG_CANDLES candles).
# 0.5 = at least half a normal candle. 0 = turn this check off (old behavior).
# PLACEHOLDER: confirm with mentor what a "strong" break looks like.
BOS_MIN_BODY_RATIO = 0.5
BOS_AVG_CANDLES = 20

# True = forget yesterday's swing highs, swing lows and zones at the start
# of each day, so every zone is built from today's candles only.
# False = old behavior (yesterday's swings carry over).
RESET_EACH_DAY = True

# True = only take A+ setups (no candle closes inside the zone after the tap).
# False = allow candles to close inside the zone, as long as the zone holds.
A_PLUS_ONLY = True

# Entry type:
# "zone_edge"    = enter the moment price touches the zone. Buys fill at the
#                  TOP of a demand zone, sells fill at the BOTTOM of a supply
#                  zone (like a limit order waiting there). A_PLUS_ONLY does
#                  not apply in this mode, because we are in on the touch.
# "conservative" = old behavior: wait for a candle to close in our
#                  direction, out of the zone, then enter at the next open.
ENTRY_TYPE = "zone_edge"

# ---------------------------------------------------------------
# STOPS AND TARGETS
# ---------------------------------------------------------------

# Extra room (in dollars) placed beyond the zone edge for the stop-loss.
STOP_BUFFER = 0.05

# Targets measured in "R" (R = the amount risked on the trade).
# 1.0 = make as much as you risked. 2.0 = make twice what you risked.
TARGET_1_R = 1.0
TARGET_2_R = 2.0

# What fraction of the position to sell at target 1 (0.5 = half).
TARGET_1_PORTION = 0.5

# After target 1 is hit, move the stop to the entry price so the
# rest of the trade cannot lose money.
MOVE_STOP_TO_BREAKEVEN = True

# ---------------------------------------------------------------
# RISK AND ACCOUNT
# ---------------------------------------------------------------

# Fake starting balance for the backtest (each symbol gets its own).
STARTING_CAPITAL = 100000

# Percent of the account the bot is allowed to lose on one trade.
RISK_PER_TRADE_PCT = 1.0

# Most a position can be worth compared to the account.
# 1.0 = no borrowing (position can be at most 100% of the account).
# Tight stops can call for huge share counts, so this caps them.
MAX_LEVERAGE = 1.0

# Maximum number of trades per day.
MAX_TRADES_PER_DAY = 1

# Stop trading completely if the account falls this many percent
# below the starting balance.
MAX_TOTAL_LOSS_PCT = 30

# Estimated cost per share for getting a slightly worse price than
# expected when entering or exiting (called "slippage").
SLIPPAGE_PER_SHARE = 0.01