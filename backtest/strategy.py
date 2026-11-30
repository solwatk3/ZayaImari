"""
strategy.py

The supply and demand strategy rules.

The bot feeds this file one FINISHED 5-minute candle at a time.
After each candle it answers one question: "Is there a trade to take now?"

This file does NOT place orders, size trades, or track money.
Keeping it separate means the exact same rules can be reused later
for paper trading and live trading.

The 4 steps (buy example, sells are the mirror image):
  1. Find the trend: swing highs AND swing lows are both rising.
  2. Break of structure: a STRONG candle closes above the latest swing high
     (see BOS_MIN_BODY_RATIO in settings).
  3. Zone: the last red candle at the bottom of the move that broke
     structure. Wait for price to come back and tap it.
  4. Entry (ENTRY_TYPE in settings):
     "zone_edge"    - buy at the top of the zone the moment price touches it.
     "conservative" - after the tap, a green candle closes above the zone.
"""

from dataclasses import dataclass
from datetime import time

import settings


@dataclass
class Candle:
    """One price candle. 'time' is when the candle STARTED, in local time."""
    time: object
    open: float
    high: float
    low: float
    close: float


@dataclass
class Signal:
    """A trade the strategy wants to take."""
    side: str          # "long" (buy) or "short" (sell)
    zone_high: float
    zone_low: float
    stop_price: float
    signal_time: object
    # Price to fill at on THIS candle (zone-edge entry).
    # None = fill at the next candle's open (conservative entry).
    entry_price: float = None


@dataclass
class Zone:
    """A demand zone (for buys) or supply zone (for sells)."""
    side: str          # "long" for demand, "short" for supply
    high: float
    low: float
    formed_index: int  # candle number where the break of structure happened
    tapped: bool = False


def _to_time(text):
    """Turn a string like "08:30" into a time object."""
    hours, minutes = text.split(":")
    return time(int(hours), int(minutes))


class SupplyDemandStrategy:
    """Holds everything the strategy remembers between candles."""

    def __init__(self):
        self.candles = []            # every candle seen so far
        self.swing_highs = []        # list of (candle number, price)
        self.swing_lows = []
        self.used_high_index = None  # swing high already broken (cannot break twice)
        self.used_low_index = None
        self.zone = None             # the one active zone, or None
        self.current_day = None
        self.signals_today = 0

        self.window_start = _to_time(settings.TRADE_WINDOW_START)
        self.window_end = _to_time(settings.TRADE_WINDOW_END)

    # -----------------------------------------------------------
    # Main entry point
    # -----------------------------------------------------------

    def on_candle(self, candle):
        """
        Process one finished candle.
        Returns a Signal if a trade should be taken, otherwise None.
        """
        # Reset daily counters when a new day starts.
        today = candle.time.date()
        if today != self.current_day:
            self.current_day = today
            self.zone = None
            self.signals_today = 0
            # Start fresh each morning: forget yesterday's candles and swings
            # so no zone or break of structure is built from yesterday.
            if settings.RESET_EACH_DAY:
                self.candles = []
                self.swing_highs = []
                self.swing_lows = []
                self.used_high_index = None
                self.used_low_index = None

        self.candles.append(candle)
        index = len(self.candles) - 1

        # Step 1 support: update swing highs and lows.
        self._update_swings(index)

        in_window = self.window_start <= candle.time.time() < self.window_end

        # Zones expire once the trading window closes.
        if not in_window:
            self.zone = None

        # Steps 3 and 4: check the existing zone for a tap and entry.
        # Only zones formed on an EARLIER candle can be tapped.
        if in_window and self.zone is not None and index > self.zone.formed_index:
            signal = self._check_zone(candle)
            if signal is not None:
                return signal

        # Step 2: look for a break of structure.
        # This runs on every candle so old levels get marked as "used",
        # but new zones are only created inside the trading window.
        self._check_break_of_structure(index, in_window)

        return None

    # -----------------------------------------------------------
    # Step 1: swings and trend
    # -----------------------------------------------------------

    def _update_swings(self, index):
        """
        A swing high is a candle whose high is above the highs of the
        SWING_STRENGTH candles on each side. We can only know that once
        the candles on the right side have finished, so we check the
        candle that is SWING_STRENGTH candles back.
        """
        n = settings.SWING_STRENGTH
        middle = index - n
        if middle < n:
            return  # not enough candles yet

        left = self.candles[middle - n:middle]
        right = self.candles[middle + 1:index + 1]
        mid = self.candles[middle]

        if mid.high > max(c.high for c in left) and mid.high >= max(c.high for c in right):
            self.swing_highs.append((middle, mid.high))

        if mid.low < min(c.low for c in left) and mid.low <= min(c.low for c in right):
            self.swing_lows.append((middle, mid.low))

    def trend(self):
        """
        "up"   = last two swing highs rising AND last two swing lows rising
        "down" = last two swing highs falling AND last two swing lows falling
        None   = mixed signals, which we treat as sideways chop (no trade)
        """
        if len(self.swing_highs) < 2 or len(self.swing_lows) < 2:
            return None

        prev_high, last_high = self.swing_highs[-2][1], self.swing_highs[-1][1]
        prev_low, last_low = self.swing_lows[-2][1], self.swing_lows[-1][1]

        if last_high > prev_high and last_low > prev_low:
            return "up"
        if last_high < prev_high and last_low < prev_low:
            return "down"
        return None

    # -----------------------------------------------------------
    # Step 2: break of structure
    # -----------------------------------------------------------

    def _check_break_of_structure(self, index, in_window):
        """Look for price breaking the latest swing level in the trend direction."""
        candle = self.candles[index]
        direction = self.trend()

        # A weak, crawling candle does not count as a break at all.
        # The level stays unused, so a later strong candle can still break it.
        if not self._is_strong_candle(index):
            return

        # Bullish break: price goes above the latest unused swing high.
        if direction == "up" and self.swing_highs:
            level_index, level_price = self.swing_highs[-1]
            price = candle.close if settings.BOS_REQUIRES_CLOSE else candle.high
            if level_index != self.used_high_index and price > level_price:
                self.used_high_index = level_index
                if in_window:
                    self.zone = self._find_zone("long", level_index, index)

        # Bearish break: price goes below the latest unused swing low.
        if direction == "down" and self.swing_lows:
            level_index, level_price = self.swing_lows[-1]
            price = candle.close if settings.BOS_REQUIRES_CLOSE else candle.low
            if level_index != self.used_low_index and price < level_price:
                self.used_low_index = level_index
                if in_window:
                    self.zone = self._find_zone("short", level_index, index)

    def _is_strong_candle(self, index):
        """
        True if this candle's body (open to close) is at least
        BOS_MIN_BODY_RATIO times a normal candle's size, where "normal"
        is the average high-to-low of the candles just before it.
        """
        if settings.BOS_MIN_BODY_RATIO <= 0:
            return True  # check turned off

        candle = self.candles[index]
        earlier = self.candles[max(0, index - settings.BOS_AVG_CANDLES):index]
        if not earlier:
            return False  # nothing to compare against yet

        normal_size = sum(c.high - c.low for c in earlier) / len(earlier)
        body = abs(candle.close - candle.open)
        return body >= settings.BOS_MIN_BODY_RATIO * normal_size

    # -----------------------------------------------------------
    # Step 3: find and mark the zone
    # -----------------------------------------------------------

    def _find_zone(self, side, level_index, bos_index):
        """
        For buys: find the lowest point between the broken swing high and
        the break, then take the last red candle at or before that point.
        The zone runs from that candle's top wick to its bottom wick.
        Sells are the mirror: highest point, last green candle.
        """
        section = range(level_index, bos_index + 1)

        if side == "long":
            extreme = min(section, key=lambda i: self.candles[i].low)
            is_opposite = lambda c: c.close < c.open   # red candle
        else:
            extreme = max(section, key=lambda i: self.candles[i].high)
            is_opposite = lambda c: c.close > c.open   # green candle

        # Walk backwards from the extreme to find the opposite-color candle.
        zone_index = extreme
        for i in range(extreme, level_index - 1, -1):
            if is_opposite(self.candles[i]):
                zone_index = i
                break

        zone_candle = self.candles[zone_index]
        return Zone(side=side, high=zone_candle.high, low=zone_candle.low,
                    formed_index=bos_index)

    # -----------------------------------------------------------
    # Steps 3 and 4: tap and conservative entry
    # -----------------------------------------------------------

    def _check_zone(self, candle):
        """Check the active zone against the newest candle."""
        if self.signals_today >= settings.MAX_TRADES_PER_DAY:
            return None

        zone = self.zone
        is_long = zone.side == "long"

        # Zone-edge entry: fill the moment price touches the zone.
        # Checked BEFORE the "zone is dead" rule, because a real order
        # waiting at the zone edge would already be filled on the touch.
        if settings.ENTRY_TYPE == "zone_edge":
            return self._zone_edge_entry(candle, zone, is_long)

        # The zone is dead if a candle closes all the way through it.
        if (is_long and candle.close < zone.low) or (not is_long and candle.close > zone.high):
            self.zone = None
            return None

        # Step 3: wait for the tap (price touches the zone).
        if not zone.tapped:
            touched = candle.low <= zone.high if is_long else candle.high >= zone.low
            if not touched:
                return None
            zone.tapped = True

        # A+ filter: a candle closing INSIDE the zone ruins the A+ setup.
        closed_inside = zone.low <= candle.close <= zone.high
        if closed_inside:
            if settings.A_PLUS_ONLY:
                self.zone = None
            return None

        # Step 4: conservative entry. Candle closes in our direction, out of the zone.
        if is_long:
            confirmed = candle.close > candle.open and candle.close > zone.high
            stop = zone.low - settings.STOP_BUFFER
        else:
            confirmed = candle.close < candle.open and candle.close < zone.low
            stop = zone.high + settings.STOP_BUFFER

        if not confirmed:
            return None

        self.zone = None
        self.signals_today += 1
        return Signal(side=zone.side, zone_high=zone.high, zone_low=zone.low,
                      stop_price=stop, signal_time=candle.time)

    def _zone_edge_entry(self, candle, zone, is_long):
        """
        Zone-edge entry (ENTRY_TYPE = "zone_edge").
        Buys fill at the TOP of a demand zone, sells at the BOTTOM of a
        supply zone, on the first candle that touches it.
        If the candle opened already past the edge (a gap), we fill at
        the open instead, since that is the first price we could get.
        """
        if is_long:
            touched = candle.low <= zone.high
            entry = min(candle.open, zone.high)
            stop = zone.low - settings.STOP_BUFFER
        else:
            touched = candle.high >= zone.low
            entry = max(candle.open, zone.low)
            stop = zone.high + settings.STOP_BUFFER

        if not touched:
            return None

        # Used up either way: one touch, one chance.
        self.zone = None

        # Price opened beyond the stop, so the setup is already broken.
        if (is_long and entry <= stop) or (not is_long and entry >= stop):
            return None

        self.signals_today += 1
        return Signal(side=zone.side, zone_high=zone.high, zone_low=zone.low,
                      stop_price=stop, signal_time=candle.time, entry_price=entry)