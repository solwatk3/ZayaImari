"""
ema_strategy.py

The EMA crossing strategy, Version 1 (the mentor's rules).
This file only FINDS things on the chart: the indicators, the swing
highs and lows, and the crossing signals. ema_backtest.py decides what
to do with them (entries, stops, exits, costs).

Long signal (buy), checked when a 1-minute candle closes:
  - the previous candle closed AT OR BELOW its 9 EMA, and
  - this candle closed ABOVE its 9 EMA ("crossed the fence"), and
  - 9 EMA > 21 EMA > 50 EMA, and
  - this candle closed above the day's VWAP.
Short signal (sell) is the exact reverse.
"""

import numpy as np
import pandas as pd

import ema_settings as s


def to_mnq_prices(table):
    """
    Turn QQQ prices into MNQ-sized prices: multiply by QQQ_TO_MNQ and
    round to the nearest MNQ tick (0.25). Volume is left as it is.
    Returns a new table; the one passed in is not changed.
    """
    table = table.copy()
    for col in ("open", "high", "low", "close"):
        table[col] = (table[col] * s.QQQ_TO_MNQ / s.TICK_SIZE).round() * s.TICK_SIZE
    return table


def add_indicators(table):
    """
    Adds these columns to the table (one value per candle):
      ema_fast, ema_mid, ema_slow  - the 9, 21 and 50 EMAs of the close
      vwap                         - the day's volume-weighted average price
      swing_low, swing_high        - the most recent CONFIRMED swing price
      swing_low_time, swing_high_time - when that swing candle happened
      long_signal, short_signal    - True on a candle that gives a signal
    """
    t = table.copy()
    close = t["close"]

    # EMAs run straight through from day to day (they are not reset).
    t["ema_fast"] = close.ewm(span=s.EMA_FAST, adjust=False).mean()
    t["ema_mid"] = close.ewm(span=s.EMA_MID, adjust=False).mean()
    t["ema_slow"] = close.ewm(span=s.EMA_SLOW, adjust=False).mean()

    # VWAP: starts fresh each day at VWAP_RESET_TIME.
    # Each candle's "typical price" (high + low + close) / 3, weighted by volume.
    day = t["timestamp"].dt.strftime("%Y-%m-%d")
    after_reset = t["timestamp"].dt.strftime("%H:%M") >= s.VWAP_RESET_TIME
    typical = (t["high"] + t["low"] + t["close"]) / 3
    pv = (typical * t["volume"]).where(after_reset, 0.0)
    vol = t["volume"].where(after_reset, 0.0)
    cum_vol = vol.groupby(day).cumsum()
    t["vwap"] = (pv.groupby(day).cumsum() / cum_vol.replace(0, np.nan))

    # Swings. A swing low is a candle whose low is LOWER than the lows of the
    # SWING_CANDLES candles before it AND the SWING_CANDLES candles after it.
    # Swing highs are the mirror. Equal lows do not count (must be lower).
    k = s.SWING_CANDLES
    is_low = pd.Series(True, index=t.index)
    is_high = pd.Series(True, index=t.index)
    for n in range(1, k + 1):
        is_low &= (t["low"] < t["low"].shift(n)) & (t["low"] < t["low"].shift(-n))
        is_high &= (t["high"] > t["high"].shift(n)) & (t["high"] > t["high"].shift(-n))

    # A swing is only CONFIRMED once the k candles after it have closed.
    # So its price is "known" from candle (swing + k) onward. Shifting by k
    # moves each swing to the candle that confirms it, then the last known
    # swing is carried forward until a newer one is confirmed.
    t["swing_low"] = t["low"].where(is_low).shift(k).ffill()
    t["swing_high"] = t["high"].where(is_high).shift(k).ffill()
    t["swing_low_time"] = t["timestamp"].where(is_low).shift(k).ffill()
    t["swing_high_time"] = t["timestamp"].where(is_high).shift(k).ffill()

    # The crossing. "prev" = the candle just before, on the SAME day
    # (a cross from yesterday's last candle to today's first does not count).
    prev_close = close.shift(1)
    prev_ema = t["ema_fast"].shift(1)
    same_day = day == day.shift(1)

    crossed_up = same_day & (prev_close <= prev_ema) & (close > t["ema_fast"])
    crossed_down = same_day & (prev_close >= prev_ema) & (close < t["ema_fast"])

    trend_up = (t["ema_fast"] > t["ema_mid"]) & (t["ema_mid"] > t["ema_slow"])
    trend_down = (t["ema_fast"] < t["ema_mid"]) & (t["ema_mid"] < t["ema_slow"])

    t["long_signal"] = crossed_up & trend_up & (close > t["vwap"])
    t["short_signal"] = crossed_down & trend_down & (close < t["vwap"])
    return t
