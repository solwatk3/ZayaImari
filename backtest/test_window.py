"""
test_window.py

The date window a backtest is allowed to take trades in.

The dashboard sets it with two environment variables, ZAYA_TEST_START and
ZAYA_TEST_END (each "YYYY-MM-DD"), so several runs can share exactly the
same dates. Empty = no limit (the old behavior).

All the price data is still loaded and every indicator (EMAs, VWAP,
zones, swings) is worked out from all of it. Only the TRADES are limited
to the window. That way every run sees the same chart on the same day,
and the first trades are not thrown off by indicators starting from zero.
"""

import os

# Read once when a backtest starts.
START = os.environ.get("ZAYA_TEST_START", "").strip()
END = os.environ.get("ZAYA_TEST_END", "").strip()


def in_window(day):
    """True if this day is inside the window. day can be "YYYY-MM-DD"
    text or a date/timestamp (only its first 10 characters are used)."""
    day = str(day)[:10]
    return (not START or day >= START) and (not END or day <= END)


def describe():
    """The window in plain words, for the printed summary."""
    return f"{START or 'start of data'} to {END or 'end of data'}"
