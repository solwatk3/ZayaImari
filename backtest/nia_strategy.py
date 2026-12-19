"""
nia_strategy.py

Nia 2.0: the rules from the signed rulebook (docs/nia-2-rulebook-v1.1.md, v1.1),
turned into code. Section numbers in the comments point to the rulebook.

The idea in one sentence: trade only with a clear 1-hour trend. When price
breaks a 5-minute swing level and then pulls back to retest it, wait for one
candle in the trend's direction, then enter at the next candle's open.

How it works, in order:
  1. load_minutes()  - the saved QQQ 1-minute candles, as MNQ prices
  2. make_candles()  - 5-minute and 1-hour candles built from the 1-minute ones
  3. add_atr()       - the 5-minute ATR(14), Wilder version, across days
  4. hour_trends()   - the 1-hour trend after each 1-hour candle closes
  5. run_day()       - walks one day candle by candle: swings, breaks,
                       pullbacks, confirmations, entries, and the daily rules
  6. fill_trade()    - plays a trade out on the 1-minute candles (Test A and B)
  7. run_test()      - all of the above for a range of days

No lookahead: every decision uses only candles that have already closed.
A swing only counts once the 2 candles after it have closed.

This file does not touch EMA Cross or its settings.
"""
import math

import numpy as np
import pandas as pd

import nia_settings as s
from market_days import is_early_close

TICK = s.TICK_SIZE

# The two saved 1-minute files that together cover 2016-2026: (start, end) as in
# each file's name. Kept here, not in nia_settings.py, because it is plumbing,
# not a rule (and the dashboard's settings screen only handles plain values).
DATA_FILES = [("2016-01-01", "2020-12-31"), ("2021-01-01", "2026-12-06")]

# EST_COST is typed as a plain number (so the dashboard can show it); make sure
# it still equals commission in and out plus 1 tick of slippage in and out.
assert abs(s.EST_COST - (2 * s.COMMISSION_PER_SIDE + 2 * s.SLIPPAGE_TICKS * TICK * s.POINT_VALUE)) < 1e-9, \
    "EST_COST in nia_settings.py no longer matches the commission and slippage settings"


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def to_tick(price):
    """Rounds a price to the nearest MNQ tick (0.25 points)."""
    return round(round(price / TICK) * TICK, 2)


def ticks_up(points):
    """Rounds a distance UP to a whole number of ticks, so a stop is always
    at least the full distance away from the entry (rulebook section 5)."""
    return round(math.ceil(round(points / TICK, 9)) * TICK, 2)


def hhmm(ts):
    """A timestamp as "HH:MM" text."""
    return ts.strftime("%H:%M")


def day_close_time(day):
    """When the market closes on this day: 12:00 on early-close days, else 15:00."""
    return "12:00" if is_early_close(day) else "15:00"


# ---------------------------------------------------------------------------
# 1. Data (rulebook section 2)
# ---------------------------------------------------------------------------
def load_minutes(start=None, end=None):
    """Loads the saved 1-minute files, keeps regular hours (data_loader does
    that, and drops after-hours candles on early-close days), and turns QQQ
    prices into MNQ prices (x 41, rounded to the tick).
    start / end ("YYYY-MM-DD") limit which days are kept; leave them out for all."""
    from data_loader import load_candles      # only needed when reading the files
    parts = []
    for a, b in DATA_FILES:
        # Skip a file that cannot hold any day we want (saves time on short tests).
        if (end and end < a) or (start and start > b):
            continue
        parts.append(load_candles(s.SYMBOL, timeframe_minutes=1, start_date=a, end_date=b))
    t = pd.concat(parts).drop_duplicates("timestamp").sort_values("timestamp").reset_index(drop=True)
    t["day"] = t["timestamp"].dt.strftime("%Y-%m-%d")
    if start:
        t = t[t["day"] >= start]
    if end:
        t = t[t["day"] <= end]
    for col in ("open", "high", "low", "close"):
        t[col] = (t[col] * s.QQQ_TO_MNQ / TICK).round() * TICK
    # Minutes since 8:30 AM, used to build the 5-minute and 1-hour candles.
    t["mins"] = t["timestamp"].dt.hour * 60 + t["timestamp"].dt.minute - 510
    return t.reset_index(drop=True)


def _group(t, size):
    """Builds candles of `size` minutes (5 or 60) starting at 8:30 each day.
    A 1-hour candle that runs past the close (2:30-3:00, or 11:30-12:00 on an
    early-close day) is shorter and is used as-is (rulebook section 2)."""
    t = t.assign(slot=t["mins"] // size)
    g = t.groupby(["day", "slot"], sort=True)
    c = g.agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
              close=("close", "last"), minutes=("open", "size"), first_ts=("timestamp", "first")).reset_index()
    # Start time = 8:30 + slot x size, on that day, in Central Time.
    c["start"] = c["first_ts"].dt.normalize() + pd.to_timedelta(510 + c["slot"] * size, unit="m")
    close_at = c["day"].map(lambda d: pd.Timedelta(hours=int(day_close_time(d)[:2])))
    c["end"] = np.minimum(c["start"] + pd.Timedelta(minutes=size), c["first_ts"].dt.normalize() + close_at)
    return c.drop(columns=["first_ts"])


def make_candles(minutes):
    """Returns (5-minute candles, 1-hour candles) built from the 1-minute ones."""
    return _group(minutes, 5), _group(minutes, 60)


def add_atr(c5):
    """Adds the 5-minute ATR(14), the standard Wilder version, worked out across
    days (the first candle of a day uses the previous day's last close).
    Each candle's ATR includes that candle, so it is known at its close."""
    h, l, c = c5["high"].to_numpy(), c5["low"].to_numpy(), c5["close"].to_numpy()
    prev = np.r_[np.nan, c[:-1]]
    tr = np.where(np.isnan(prev), h - l,
                  np.maximum(h - l, np.maximum(np.abs(h - prev), np.abs(l - prev))))
    atr = np.full(len(tr), np.nan)
    n = s.ATR_LENGTH
    if len(tr) >= n:
        atr[n - 1] = tr[:n].mean()                 # first value: plain average
        for i in range(n, len(tr)):
            atr[i] = (atr[i - 1] * (n - 1) + tr[i]) / n   # Wilder smoothing
    c5["atr"] = atr
    return c5


def add_slope(c5):
    """Adds the slope filter value (v1.1, rulebook section 3): how far the 50 EMA
    of the 5-minute closes moved over the last 12 candles, divided by the ATR.
    Positive = rising, negative = falling. Needs add_atr() first.
    Uses only this candle and earlier ones, so it is known at the candle's close."""
    ema = c5["close"].ewm(span=s.SLOPE_EMA, adjust=False).mean()
    c5["slope"] = (ema - ema.shift(s.SLOPE_CANDLES)) / c5["atr"]
    return c5


# ---------------------------------------------------------------------------
# 2. The 1-hour trend (rulebook section 3)
# ---------------------------------------------------------------------------
def _overlap(h1, l1, h2, l2):
    """Share of the smaller candle's range that two candles have in common."""
    shared = max(0.0, min(h1, h2) - max(l1, l2))
    smaller = min(h1 - l1, h2 - l2)
    if smaller <= 0:                       # a flat candle: inside = full overlap
        return 1.0 if shared > 0 or (l2 <= h1 and l1 <= h2) else 0.0
    return shared / smaller


def hour_trends(c1h):
    """Works out the trend after each 1-hour candle closes and adds columns:
    trend (up / down / chop / none), chop_overlap, and the swing prices used.

    Swing high: high above the 2 candles before AND the 2 after (strictly).
    It counts only from the close of the 2nd candle after it.
    Uptrend: last 2 swing highs rising, last 2 swing lows rising, and the last
    close above the latest swing low. Downtrend: the mirror image.
    Chop overrides everything: average overlap of the last 8 candles (7 pairs
    of neighbors) is 60% or more.
    Reversal: once an uptrend is on, a close below the latest swing low turns
    it off until a NEW swing high and a NEW swing low (both confirmed after
    that close) meet the uptrend rule again. Downtrends are the mirror."""
    h, l, c = c1h["high"].to_numpy(), c1h["low"].to_numpy(), c1h["close"].to_numpy()
    k = s.SWING_SIDE
    highs, lows = [], []          # confirmed swings: (price, confirmed at candle index)
    up_block = down_block = None  # index of the close that switched a trend off
    struct = "none"               # trend from swings only, before the chop check
    out_trend, out_overlap, out_sh, out_sl = [], [], [], []

    for i in range(len(c1h)):
        # Swings whose 2 right-side candles have now both closed.
        j = i - k
        if j >= k:
            if all(h[j] > h[x] for x in range(j - k, j + k + 1) if x != j):
                highs.append((h[j], i))
            if all(l[j] < l[x] for x in range(j - k, j + k + 1) if x != j):
                lows.append((l[j], i))

        # Reversal: an uptrend that was on ends on a close below the latest swing low.
        if struct == "up" and lows and c[i] < lows[-1][0]:
            up_block = i
        if struct == "down" and highs and c[i] > highs[-1][0]:
            down_block = i

        raw_up = (len(highs) >= 2 and len(lows) >= 2 and highs[-1][0] > highs[-2][0]
                  and lows[-1][0] > lows[-2][0] and c[i] > lows[-1][0])
        raw_down = (len(highs) >= 2 and len(lows) >= 2 and highs[-1][0] < highs[-2][0]
                    and lows[-1][0] < lows[-2][0] and c[i] < highs[-1][0])

        # After a reversal, both latest swings must be confirmed after it.
        if raw_up and up_block is not None:
            if highs[-1][1] > up_block and lows[-1][1] > up_block:
                up_block = None
            else:
                raw_up = False
        if raw_down and down_block is not None:
            if highs[-1][1] > down_block and lows[-1][1] > down_block:
                down_block = None
            else:
                raw_down = False
        struct = "up" if raw_up else "down" if raw_down else "none"

        # Chop check on the last 8 completed candles (needs 8 to exist).
        # Version 1.1 turns this off (CHOP_FILTER = False): the trend is the swings only.
        n = s.CHOP_CANDLES
        if not s.CHOP_FILTER:
            ov, final = np.nan, struct
        elif i >= n - 1:
            ov = np.mean([_overlap(h[x - 1], l[x - 1], h[x], l[x]) for x in range(i - n + 2, i + 1)])
            final = "chop" if ov >= s.CHOP_OVERLAP else struct
        else:
            ov, final = np.nan, "none"     # not enough history yet: no trades

        out_trend.append(final)
        out_overlap.append(ov)
        out_sh.append(highs[-1][0] if highs else np.nan)
        out_sl.append(lows[-1][0] if lows else np.nan)

    c1h = c1h.copy()
    c1h["trend"], c1h["chop_overlap"] = out_trend, out_overlap
    c1h["last_swing_high"], c1h["last_swing_low"] = out_sh, out_sl
    return c1h


def trend_at(c1h, when):
    """The trend from the latest 1-hour candle that closed at or before `when`."""
    i = c1h["end"].searchsorted(when, side="right") - 1
    return c1h["trend"].iat[i] if i >= 0 else "none"


# ---------------------------------------------------------------------------
# 3. Playing a trade out on 1-minute candles (rulebook sections 6 and 7)
# ---------------------------------------------------------------------------
def fill_trade(mins, entry_time, d, entry, dist, breakeven=False):
    """Follows one trade minute by minute and returns how it ended.
    mins: that day's 1-minute candles. d: +1 long, -1 short.
    entry: the entry fill (already includes 1 tick of slippage).
    dist: stop distance in points. breakeven=True is Test B.
    Returns a dict with exit_time, exit_level (price before slippage),
    exit_fill, exit_reason (target / stop / breakeven / 11:30)."""
    stop = entry - d * dist
    target = entry + d * s.TARGET_R * dist
    be_on, be_next = False, False
    close_at = pd.Timestamp(entry_time).normalize() + pd.Timedelta(hours=11, minutes=30)
    live = mins[(mins["timestamp"] >= entry_time) & (mins["timestamp"] < close_at)]

    for row in live.itertuples(index=False):
        if be_next:                         # breakeven starts the minute AFTER +1R
            stop, be_on, be_next = entry, True, False
        o, hi, lo = row.open, row.high, row.low
        hit_stop = lo <= stop if d > 0 else hi >= stop
        hit_target = hi >= target if d > 0 else lo <= target
        if hit_stop:                        # both in one minute: stop first (worst case)
            gapped = (o <= stop) if d > 0 else (o >= stop)
            level = o if gapped else stop
            return dict(exit_time=row.timestamp, exit_level=level, exit_fill=level - d * TICK,
                        exit_reason="breakeven" if be_on else "stop")
        if hit_target:                      # limit order: exactly the target, no slippage
            return dict(exit_time=row.timestamp, exit_level=target, exit_fill=target, exit_reason="target")
        if breakeven and not be_on:
            reached = hi >= entry + d * s.BREAKEVEN_AT_R * dist if d > 0 else lo <= entry + d * s.BREAKEVEN_AT_R * dist
            if reached:
                be_next = True

    # Still open at 11:30: close at the 11:30 price (that minute's open) - 1 tick.
    after = mins[mins["timestamp"] >= close_at]
    if len(after):
        t, level = after["timestamp"].iat[0], after["open"].iat[0]
    else:                                   # no 11:30 candle: use the last price before it
        t, level = live["timestamp"].iat[-1], live["close"].iat[-1]
    return dict(exit_time=t, exit_level=level, exit_fill=level - d * TICK, exit_reason="11:30")


def score(d, entry, dist, ex):
    """Adds the results to an exit: price R (before exit slippage and
    commission), net dollars and net R (after both)."""
    risk_usd = dist * s.POINT_VALUE
    net_usd = d * (ex["exit_fill"] - entry) * s.POINT_VALUE - 2 * s.COMMISSION_PER_SIDE
    ex = dict(ex)
    ex["price_R"] = round(d * (ex["exit_level"] - entry) / dist, 4)
    ex["net_usd"] = round(net_usd, 2)
    ex["net_R"] = round(net_usd / risk_usd, 4)
    return ex


# ---------------------------------------------------------------------------
# 4. One day, candle by candle (rulebook sections 4, 5 and 8)
# ---------------------------------------------------------------------------
def run_day(day, c5d, mins_d, c1h, prev_day):
    """Walks one day's 5-minute candles and returns (trades, skipped, log).
    c5d: today's 5-minute candles (with atr). mins_d: today's 1-minute candles.
    prev_day: dict with the previous day's high, low, close (for reference)."""
    # Only candles that start before 11:30 matter: no entry can happen after that.
    c5d = c5d[c5d["start"].dt.strftime("%H:%M") < s.CLOSE_ALL].reset_index(drop=True)
    o, h, l, c = (c5d[x].to_numpy() for x in ("open", "high", "low", "close"))
    atr = c5d["atr"].to_numpy()
    slope = c5d["slope"].to_numpy()
    k = s.SWING_SIDE
    trades, skipped, log = [], [], []

    def note(i, text, kind="", price=None, side=0):
        """Adds one line to the day's step-by-step log. kind / price / side are
        tags the hand-check charts use to draw the event (side +1 long, -1 short)."""
        log.append(dict(day=day, time=hhmm(c5d["end"].iat[i]), candle=hhmm(c5d["start"].iat[i]), event=text,
                        kind=kind, price=price, side=side, idx=i))

    # Latest confirmed swing in each direction: dict(price, at=candle idx, conf=idx, broken=bool)
    last = {1: None, -1: None}
    armed = {1: None, -1: None}     # the qualifying level being watched, per direction
    busy_until = -1                 # 5-minute candle index where the open trade ends
    n_trades, losses_row, day_R = 0, 0, 0.0
    stopped = ""                    # why the day stopped (empty = still trading)

    for i in range(len(c5d)):
        end = c5d["end"].iat[i]
        trend = trend_at(c1h, end)
        if i == 0:
            note(i, f"Day starts. 1h trend from earlier candles: {trend}")

        # Step 1: 5-minute swings confirmed at this close (today's candles only).
        j = i - k
        if j >= k:
            if all(h[j] > h[x] for x in range(j - k, j + k + 1) if x != j):
                last[1] = dict(price=h[j], at=j, conf=i, broken=False)
                note(i, f"Swing high {h[j]:.2f} confirmed (candle {hhmm(c5d['start'].iat[j])})", "swing", h[j], 1)
            if all(l[j] < l[x] for x in range(j - k, j + k + 1) if x != j):
                last[-1] = dict(price=l[j], at=j, conf=i, broken=False)
                note(i, f"Swing low {l[j]:.2f} confirmed (candle {hhmm(c5d['start'].iat[j])})", "swing", l[j], -1)

        in_trade = i <= busy_until
        entered = False                 # True once this candle confirms an entry

        # Steps 3-5 for a level that is already armed.
        for d in (1, -1):
            a = armed[d]
            if a is None or in_trade or i <= a["brk"]:
                continue
            side_trend = "up" if d > 0 else "down"
            name = "long" if d > 0 else "short"
            red = c[i] < o[i] if d > 0 else c[i] > o[i]      # candle against the trade
            green = c[i] > o[i] if d > 0 else c[i] < o[i]    # candle with the trade
            if stopped:
                note(i, f"{name} level {a['level']:.2f} dropped: day stopped ({stopped})")
                armed[d] = None
            elif trend != side_trend:
                note(i, f"{name} level {a['level']:.2f} expired: 1h trend is now {trend}", "expired", a["level"], d)
                armed[d] = None
            elif (c[i] < a["level"] - s.EXPIRE_BELOW_ATR * atr[i]) if d > 0 else (c[i] > a["level"] + s.EXPIRE_BELOW_ATR * atr[i]):
                note(i, f"{name} level {a['level']:.2f} expired: closed more than 0.5 ATR past it "
                        f"(close {c[i]:.2f}, ATR {atr[i]:.2f})", "expired", a["level"], d)
                armed[d] = None
            elif a["pull"] is None:
                near = (l[i] <= a["level"] + s.PULLBACK_ATR * atr[i]) if d > 0 else (h[i] >= a["level"] - s.PULLBACK_ATR * atr[i])
                if red and near:
                    a["pull"] = i
                    note(i, f"{name} pullback to {a['level']:.2f} ({'low' if d > 0 else 'high'} "
                            f"{(l[i] if d > 0 else h[i]):.2f}, limit {a['level'] + d * s.PULLBACK_ATR * atr[i]:.2f})",
                         "pullback", a["level"], d)
                elif i - a["brk"] >= s.PULLBACK_WINDOW:
                    note(i, f"{name} level {a['level']:.2f} expired: no pullback in 12 candles", "expired", a["level"], d)
                    armed[d] = None
            else:
                # The very next candle after the pullback must go our way.
                if not green:
                    note(i, f"{name} level {a['level']:.2f} expired: candle after the pullback was not "
                            f"{'green' if d > 0 else 'red'}", "expired", a["level"], d)
                    armed[d] = None
                    continue
                armed[d] = None                       # this level is used either way now
                after = mins_d[mins_d["timestamp"] >= end]
                if not len(after) or hhmm(after["timestamp"].iat[0]) >= s.CLOSE_ALL:
                    note(i, f"{name} confirmed but the entry would be at or after 11:30: expired", "expired", a["level"], d)
                    continue
                entry_time = after["timestamp"].iat[0]
                if hhmm(entry_time) < s.FIRST_ENTRY or hhmm(entry_time) > s.LAST_ENTRY:
                    note(i, f"{name} confirmed but entry {hhmm(entry_time)} is outside 8:35-11:25: expired",
                         "expired", a["level"], d)
                    continue
                dist = ticks_up(s.STOP_ATR * atr[i])
                risk_usd = dist * s.POINT_VALUE
                cost_share = s.EST_COST / risk_usd
                base = dict(day=day, direction=name, level=a["level"], break_time=hhmm(c5d["start"].iat[a["brk"]]),
                            pullback_time=hhmm(c5d["start"].iat[a["pull"]]), confirm_time=hhmm(c5d["start"].iat[i]),
                            entry_time=entry_time, atr=round(atr[i], 4), stop_points=dist, risk_usd=risk_usd,
                            est_cost=round(s.EST_COST, 2), cost_pct=round(100 * cost_share, 1), trend_1h=trend,
                            slope=round(slope[i], 4))
                # Slope filter (v1.1): checked at the close of the confirmation candle.
                if not d * slope[i] >= s.SLOPE_MIN:
                    skipped.append(dict(base, reason="slope"))
                    note(i, f"{name} ended by the slope filter: 50 EMA slope {slope[i]:+.2f} "
                            f"(needs {'+' if d > 0 else '-'}{s.SLOPE_MIN:.2f} or more in the trade direction)",
                         "slope", a["level"], d)
                    continue
                if cost_share > s.MAX_COST_SHARE:
                    skipped.append(dict(base, reason="cost"))
                    note(i, f"{name} SKIPPED by cost filter: stop {dist:.2f} pts = ${risk_usd:.2f} risk, "
                            f"cost $2.22 = {100 * cost_share:.1f}% (limit 10%)", "skipped", a["level"], d)
                    continue

                # Enter at the next candle's open + 1 tick.
                entry = after["open"].iat[0] + d * TICK
                a_ex = score(d, entry, dist, fill_trade(mins_d, entry_time, d, entry, dist, False))
                b_ex = score(d, entry, dist, fill_trade(mins_d, entry_time, d, entry, dist, True))
                t = dict(base, entry_price=entry, stop_price=entry - d * dist,
                         target_price=entry + d * s.TARGET_R * dist,
                         prev_high=prev_day.get("high"), prev_low=prev_day.get("low"), prev_close=prev_day.get("close"))
                for tag, ex in (("A", a_ex), ("B", b_ex)):
                    for key, val in ex.items():
                        t[f"{tag}_{key}"] = val
                trades.append(t)
                n_trades += 1
                entered = True
                note(i, f"{name} ENTRY at {hhmm(entry_time)} {entry:.2f}, stop {t['stop_price']:.2f}, "
                        f"target {t['target_price']:.2f} ({dist:.2f} pts, ${risk_usd:.2f} risk)", "entry", a["level"], d)
                note(i, f"  Test A: {a_ex['exit_reason']} at {hhmm(a_ex['exit_time'])} fill {a_ex['exit_fill']:.2f}, "
                        f"net {a_ex['net_R']:+.2f}R (${a_ex['net_usd']:+.2f})")
                note(i, f"  Test B: {b_ex['exit_reason']} at {hhmm(b_ex['exit_time'])} fill {b_ex['exit_fill']:.2f}, "
                        f"net {b_ex['net_R']:+.2f}R (${b_ex['net_usd']:+.2f})")

                # The trade blocks new setups until the 5-minute candle holding its exit is done.
                busy_until = int(c5d.index[c5d["start"] <= a_ex["exit_time"]][-1])
                armed = {1: None, -1: None}

                # Daily rules use Test A (the primary test).
                day_R += a_ex["net_R"]
                if a_ex["exit_reason"] == "stop":
                    losses_row += 1
                elif a_ex["exit_reason"] == "target":
                    losses_row = 0
                if n_trades >= s.MAX_TRADES_PER_DAY:
                    stopped = "3 trades taken"
                elif losses_row >= s.MAX_LOSSES_IN_A_ROW:
                    stopped = "2 losses in a row"
                elif day_R <= s.DAILY_LOSS_LIMIT_R:
                    stopped = f"day at {day_R:+.2f}R"
                if stopped:
                    note(i, f"Day stopped: {stopped}")
                break

        # Step 2: a close past the most recent confirmed swing = a break.
        for d in (1, -1):
            sw = last[d]
            if sw is None or sw["broken"] or i <= sw["conf"]:
                continue
            if not ((c[i] > sw["price"]) if d > 0 else (c[i] < sw["price"])):
                continue
            sw["broken"] = True                       # each level breaks once a day
            name = "long" if d > 0 else "short"
            side_trend = "up" if d > 0 else "down"
            if in_trade or entered:
                note(i, f"Break of {sw['price']:.2f} ignored: a trade is open")
            elif stopped:
                note(i, f"Break of {sw['price']:.2f} ignored: day stopped ({stopped})")
            elif trend != side_trend:
                note(i, f"Break of {sw['price']:.2f} ignored: 1h trend is {trend}")
            else:
                if armed[d] is not None:
                    note(i, f"Newer {name} level replaces {armed[d]['level']:.2f}")
                armed[d] = dict(level=sw["price"], brk=i, pull=None)
                note(i, f"{name} ARMED: close {c[i]:.2f} broke swing {sw['price']:.2f} (ATR {atr[i]:.2f})",
                     "armed", sw["price"], d)

    return trades, skipped, log


# ---------------------------------------------------------------------------
# 5. Many days
# ---------------------------------------------------------------------------
def run_test(minutes, first_day=None, last_day=None):
    """Runs Nia 2.0 on every day from first_day to last_day (inclusive).
    minutes: 1-minute candles from load_minutes(). Earlier days in it are used
    only to warm up the ATR and the 1-hour trend.
    Returns (trades table, skipped table, log table, 5-minute candles, 1-hour candles)."""
    c5, c1h = make_candles(minutes)
    c5 = add_slope(add_atr(c5))
    c1h = hour_trends(c1h)
    daily = minutes.groupby("day").agg(high=("high", "max"), low=("low", "min"), close=("close", "last"))
    days = list(daily.index)
    mins_by_day = dict(tuple(minutes.groupby("day")))
    c5_by_day = dict(tuple(c5.groupby("day")))

    trades, skipped, log = [], [], []
    for n, day in enumerate(days):
        if (first_day and day < first_day) or (last_day and day > last_day):
            continue
        prev = daily.iloc[n - 1].to_dict() if n > 0 else {}
        t, sk, lg = run_day(day, c5_by_day[day], mins_by_day[day], c1h, prev)
        trades += t
        skipped += sk
        log += lg
    return pd.DataFrame(trades), pd.DataFrame(skipped), pd.DataFrame(log), c5, c1h
