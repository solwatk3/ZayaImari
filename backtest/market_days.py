"""
market_days.py

Days the US stock market closed early (1:00 PM Eastern = 12:00 PM Central).

On these days the saved candles keep going after the close, but those are
thin after-hours trades, not the regular market. So:
  - data_loader.py removes every candle from 12:00 PM Central on, which
    also keeps the EMAs and VWAP free of after-hours prices.
  - Both backtests still trade these days, but any time setting later than
    12:00 PM moves 3 hours earlier so it keeps the same distance before the
    close: EMA entries stop at 11:30 (not 2:30) and trades close at 11:55
    (not 2:55); supply and demand closes at 11:45 (not 2:45). Decided
    Dec 11, 2026 (trade half days until the real close).

UPDATE THIS LIST EACH YEAR. The exchange publishes its early closes ahead
of time (usually the day before Independence Day, the day after
Thanksgiving, and Christmas Eve). Search "NYSE holidays and early closes".
"""

# Every early close from 2016 through 2026. 2016-2020 added Dec 15, 2026 for the
# older QQQ data (NYSE calendars; 2018 dates also checked against the candles).
EARLY_CLOSES = {
    "2016-11-25",
    "2017-07-03", "2017-11-24",
    "2018-07-03", "2018-11-23", "2018-12-24",
    "2019-07-03", "2019-11-29", "2019-12-24",
    "2020-11-27", "2020-12-24",
    "2021-11-26",
    "2022-11-25",
    "2023-07-03", "2023-11-24",
    "2024-07-03", "2024-11-29", "2024-12-24",
    "2025-07-03", "2025-11-28", "2025-12-24",
    "2026-11-27", "2026-12-24",
}

# The early close time in Central Time (the backtests' time zone).
EARLY_CLOSE_HOUR = 12


def is_early_close(day):
    """True if this day closed early. day can be "YYYY-MM-DD" text or a
    date/timestamp (only its first 10 characters are used)."""
    return str(day)[:10] in EARLY_CLOSES


def close_time(day, hhmm):
    """A time setting ("14:55") for this day: on an early-close day, a time
    later than 12:00 PM moves 3 hours earlier ("11:55") so it is the same
    distance before the close. Earlier times and normal days are unchanged."""
    if not is_early_close(day):
        return hhmm
    hour, minute = int(hhmm[:2]), int(hhmm[3:5])
    if hour * 60 + minute <= EARLY_CLOSE_HOUR * 60:
        return hhmm
    return f"{hour - 3:02d}:{minute:02d}"


def trim_early_closes(table):
    """Removes candles at or after 12:00 PM Central on early-close days.
    table needs a "timestamp" column already in Central Time."""
    day = table["timestamp"].dt.strftime("%Y-%m-%d")
    after_close = day.isin(EARLY_CLOSES) & (table["timestamp"].dt.hour >= EARLY_CLOSE_HOUR)
    return table[~after_close]
