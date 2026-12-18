"""
ema_backtest.py

Backtests the EMA crossing strategy, Version 1 (the mentor's rules), on
1-minute candles. No real or paper orders are placed. This is a test only.

How to run it:
    cd backtest
    uv run python ema_backtest.py
(or press Run backtest in the Zaya dashboard with "EMA Cross" picked)

Every trade is saved to results/ema_trades_MNQ.csv and every day's
profit or loss to results/ema_daily_MNQ.csv.

The candle-timing rules (cautious on purpose):
  - Entries fill at the OPEN of the candle after the signal candle.
  - On each candle the stop is checked FIRST. If price touched it, the
    trade is out, even if the same candle also went our way.
  - Only after a candle closes does the stop move (breakeven, lock in,
    trail). The new stop counts from the NEXT candle.
"""

import json
import os

import pandas as pd

import ema_settings as s
from test_window import describe as window_text, in_window
from market_days import close_time
from ema_strategy import add_indicators, to_mnq_prices, filter_allows, midday_allows

# Always use the "results" folder next to this file.
RESULTS_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")

# QQQ stands in for MNQ, so its trades are labelled MNQ.
TRADE_LABEL = {"QQQ": "MNQ"}


# ---------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------

def slip():
    """Slippage per fill, in points (1 tick = 0.25 points)."""
    return s.SLIPPAGE_TICKS * s.TICK_SIZE


def to_tick(price):
    """Round a price to the nearest MNQ tick."""
    return round(round(price / s.TICK_SIZE) * s.TICK_SIZE, 2)


# ---------------------------------------------------------------
# Opening a trade
# ---------------------------------------------------------------

def open_trade(signal_row, candle, is_long=None, cross_time=None):
    """
    Try to open a trade at this candle's open, using the signal candle's
    swing for the stop. Returns (trade, None) or (None, reason skipped).
    Retest entries pass is_long (the touch candle is not a crossover) and
    cross_time (the crossover that started the setup).
    """
    if is_long is None:
        is_long = bool(signal_row.long_signal)
    side = "long" if is_long else "short"
    direction = 1 if is_long else -1

    raw_entry = candle.open
    fill = raw_entry + direction * slip()   # buys fill a tick higher, sells lower

    # Swing-based stop: latest swing CONFIRMED by the signal candle's close.
    swing = signal_row.swing_low if is_long else signal_row.swing_high
    swing_time = signal_row.swing_low_time if is_long else signal_row.swing_high_time
    if pd.isna(swing):
        return None, "no confirmed swing"
    stop = to_tick(swing - s.STOP_BUFFER_POINTS if is_long else swing + s.STOP_BUFFER_POINTS)

    # The stop must be on the losing side of the entry.
    risk_points = (fill - stop) * direction
    if risk_points <= 0:
        return None, "invalid stop (swing on the wrong side of entry)"
    if s.MAX_STOP_POINTS and risk_points > s.MAX_STOP_POINTS:
        return None, "stop too far (over MAX_STOP_POINTS)"

    reason = (f"{'Closed above' if is_long else 'Closed below'} 9 EMA; "
              f"9 {'>' if is_long else '<'} 21 {'>' if is_long else '<'} 50; "
              f"close {'above' if is_long else 'below'} VWAP")
    if s.ENTRY_MODE != "crossover":
        reason = (f"Retest of the 9 EMA ({s.ENTRY_MODE.replace('retest_', '')}) after the crossover at "
                  f"{cross_time.strftime('%H:%M')}; " + reason.split('; ', 1)[1])
    trade = {
        "side": side,
        "direction": direction,
        "signal_time": signal_row.timestamp,
        "cross_time": cross_time if cross_time is not None else signal_row.timestamp,   # crossover that started it
        "entry_time": candle.timestamp,
        "raw_entry": raw_entry,
        "entry": fill,
        "initial_stop": stop,
        "stop": stop,
        "stage": "initial stop",
        "risk_points": risk_points,
        "best": fill,              # best price reached in our favor
        "mfe_points": 0.0,         # most favorable movement, in points
        "stop_changes": [],
        "reason": reason,
        "swing_price": swing,
        "swing_time": swing_time,
        "ema_fast": signal_row.ema_fast,
        "ema_mid": signal_row.ema_mid,
        "ema_slow": signal_row.ema_slow,
        "vwap": signal_row.vwap,
    }
    return trade, None


# ---------------------------------------------------------------
# Managing a trade, one candle at a time
# ---------------------------------------------------------------

def check_stop(trade, candle):
    """
    Step 1 on every candle: was the active stop touched?
    Returns the raw exit price if so (the stop, or the open if price
    jumped past the stop), otherwise None.
    """
    if trade["direction"] == 1 and candle.low <= trade["stop"]:
        return min(candle.open, trade["stop"])
    if trade["direction"] == -1 and candle.high >= trade["stop"]:
        return max(candle.open, trade["stop"])
    return None


def check_target(trade, candle):
    """
    If TAKE_PROFIT_AT_R is on, did this candle reach the profit target?
    Returns the raw exit price (the target, or the open if price jumped
    past it), otherwise None. Called only when the stop was NOT hit, so a
    candle that touches both the stop and the target counts as the stop.
    """
    if not s.TAKE_PROFIT_AT_R:
        return None
    d = trade["direction"]
    target = to_tick(trade["entry"] + d * s.TAKE_PROFIT_AT_R * trade["risk_points"])
    if d == 1 and candle.high >= target:
        return max(candle.open, target)
    if d == -1 and candle.low <= target:
        return min(candle.open, target)
    return None


def track_best(trade, candle):
    """Remember the best price reached in our favor (for MFE and trailing)."""
    d = trade["direction"]
    trade["best"] = max(trade["best"], candle.high) if d == 1 else min(trade["best"], candle.low)
    trade["mfe_points"] = max(trade["mfe_points"], (trade["best"] - trade["entry"]) * d)


def move_stop(trade, candle):
    """
    Step 2, after the candle closes: move the stop up (never back).
    At +1R: breakeven. At +2R: lock in +1R. After +2R: trail 1R behind
    the best price. R is always the ORIGINAL risk.
    """
    d, r, entry = trade["direction"], trade["risk_points"], trade["entry"]
    gained = (trade["best"] - entry) * d       # best profit so far, in points

    new_stop, stage = trade["stop"], trade["stage"]
    # Candidate stops, best (tightest) wins. Each is "entry + some points in our favor".
    if gained >= s.BREAKEVEN_AT_R * r:
        new_stop, stage = pick(d, new_stop, stage, entry, "breakeven")
    if gained >= s.LOCK_AT_R * r:
        new_stop, stage = pick(d, new_stop, stage, entry + d * s.LOCK_IN_R * r, "locked +1R")
    # The trail starts at TRAIL_START_AT_R (the original rule was +2R).
    if gained >= s.TRAIL_START_AT_R * r:
        new_stop, stage = pick(d, new_stop, stage, trade["best"] - d * s.TRAIL_BY_R * r, "trailing")

    new_stop = to_tick(new_stop)
    if new_stop != trade["stop"]:
        trade["stop_changes"].append(f"{candle.timestamp.strftime('%H:%M')} {stage} {new_stop:.2f}")
        trade["stop"], trade["stage"] = new_stop, stage


def pick(direction, current, current_stage, candidate, stage):
    """Keep whichever stop protects more. A stop never moves backward."""
    better = candidate > current if direction == 1 else candidate < current
    return (candidate, stage) if better else (current, current_stage)


# ---------------------------------------------------------------
# Closing a trade and recording it
# ---------------------------------------------------------------

def close_trade(trade, raw_exit, exit_time, reason, label):
    """Works out gross, costs and net, and returns one row for the results."""
    d, c, pv = trade["direction"], s.CONTRACTS, s.POINT_VALUE
    exit_fill = raw_exit - d * slip()        # sells fill a tick lower, buys higher

    gross = (raw_exit - trade["raw_entry"]) * d * pv * c         # before any costs
    slippage_cost = 2 * slip() * pv * c                          # in + out
    commission = 2 * s.COMMISSION_PER_SIDE * c                   # in + out
    net = (exit_fill - trade["entry"]) * d * pv * c - commission
    risk_dollars = trade["risk_points"] * pv * c
    r = trade["risk_points"]

    return {
        "symbol": label,
        "side": trade["side"],
        "signal_time": trade["signal_time"],
        "cross_time": trade["cross_time"],
        "entry_time": trade["entry_time"],
        "exit_time": exit_time,
        "contracts": c,
        "entry_price": round(trade["entry"], 2),
        "stop_price": round(trade["initial_stop"], 2),
        "final_stop": round(trade["stop"], 2),
        "avg_exit_price": round(exit_fill, 2),
        "exit_reason": reason,
        "entry_reason": trade["reason"],
        "swing_price": trade["swing_price"],
        "swing_time": trade["swing_time"],
        "stop_points": round(r, 2),
        "initial_risk": round(risk_dollars, 2),
        "ema_fast": round(trade["ema_fast"], 2),
        "ema_mid": round(trade["ema_mid"], 2),
        "ema_slow": round(trade["ema_slow"], 2),
        "vwap": round(trade["vwap"], 2),
        "mfe_points": round(trade["mfe_points"], 2),
        "mfe_r": round(trade["mfe_points"] / r, 2),
        "stop_changes": "; ".join(trade["stop_changes"]),
        "hit_target_1": trade["mfe_points"] >= r,      # reached +1R at some point
        "target_1": round(trade["entry"] + d * s.BREAKEVEN_AT_R * r, 2),
        "target_2": round(trade["entry"] + d * s.LOCK_AT_R * r, 2),
        "gross_profit": round(gross, 2),
        "commission": round(commission, 2),
        "slippage_cost": round(slippage_cost, 2),
        "profit": round(net, 2),                       # net, after all costs
        "r_multiple": round(net / risk_dollars, 2),
    }


# ---------------------------------------------------------------
# Scaling in (SCALE_IN_STOP not "off"): a second contract on winners
# ---------------------------------------------------------------

def better_stop(direction, current, candidate):
    """The stop that protects more (higher for longs, lower for shorts)."""
    return max(current, candidate) if direction == 1 else min(current, candidate)


def close_contract2(c2, raw_exit, exit_time, reason, direction):
    """Closes contract 2 and works out its gross, costs and net (1 contract)."""
    pv = s.POINT_VALUE
    exit_fill = raw_exit - direction * slip()
    c2["exit_time"], c2["raw_exit"], c2["exit_fill"], c2["exit_reason"] = exit_time, raw_exit, exit_fill, reason
    c2["gross"] = (raw_exit - c2["raw_entry"]) * direction * pv
    c2["commission"] = 2 * s.COMMISSION_PER_SIDE
    c2["slippage_cost"] = 2 * slip() * pv
    c2["net"] = (exit_fill - c2["entry"]) * direction * pv - c2["commission"]


def finish_scaled(pos):
    """When contract 1 (and contract 2, if added) are both closed, returns one
    results row for the whole trade; otherwise None."""
    row, c2 = pos.get("c1_row"), pos.get("c2")
    if row is None or (c2 is not None and "exit_time" not in c2):
        return None
    row = dict(row, c1_profit=row["profit"], c1_exit_time=row["exit_time"], c1_exit_reason=row["exit_reason"],
               add_skipped=pos.get("add_skipped", ""))
    if c2 is None:
        return row
    row.update({
        "contracts": 2,
        "add_time": c2["time"], "add_price": round(c2["entry"], 2), "add_stop": c2["initial_stop"],
        "add_final_stop": round(c2["stop"], 2), "add_exit_time": c2["exit_time"],
        "add_exit_price": round(c2["exit_fill"], 2), "add_exit_reason": c2["exit_reason"],
        "add_stop_changes": "; ".join(c2["changes"]), "add_profit": round(c2["net"], 2),
        "exit_time": max(row["exit_time"], c2["exit_time"]),
        "exit_reason": row["exit_reason"] + " | contract 2: " + c2["exit_reason"],
        "gross_profit": round(row["gross_profit"] + c2["gross"], 2),
        "commission": round(row["commission"] + c2["commission"], 2),
        "slippage_cost": round(row["slippage_cost"] + c2["slippage_cost"], 2),
        "profit": round(row["profit"] + c2["net"], 2),
    })
    row["r_multiple"] = round(row["profit"] / row["initial_risk"], 2)
    return row


def manage_scaled(pos, candle, next_day, label):
    """
    One candle of a trade that can scale in. pos = contract 1 (the normal
    trade dict); contract 2 lives in pos["c2"]. Same cautious candle rules as
    one contract: fills at the open, stops checked first, stops move only after
    the candle closes. Returns the finished results row, or None while open.
    """
    d, r = pos["direction"], pos["risk_points"]
    pos.setdefault("c2", None)
    force_close = close_time(candle.day, s.FORCE_CLOSE_TIME)

    # 0. Contract 2 fills at this candle's open if it was triggered last candle.
    if pos.pop("add_pending", False) and pos.get("c1_row") is None and candle.clock < force_close:
        fill = candle.open + d * slip()
        stop2 = pos["entry"] if s.SCALE_IN_STOP == "entry" else (pos["entry"] + fill) / 2
        stop2 = to_tick(stop2)
        if (fill - stop2) * d > 0:
            pos["c2"] = {"raw_entry": candle.open, "entry": fill, "stop": stop2, "initial_stop": stop2,
                         "time": candle.timestamp, "trailing": False, "changes": []}
        else:
            pos["add_skipped"] = "price already back at contract 2's stop"
    c2 = pos["c2"]
    c1_open = pos.get("c1_row") is None
    c2_open = c2 is not None and "exit_time" not in c2

    # 1. End of the trading day: close whatever is open at this candle's open.
    if candle.clock >= force_close:
        reason = ("end of day (2:55 PM close)" if force_close == s.FORCE_CLOSE_TIME
                  else "end of day (half day, 11:55 AM close)")
        if c1_open:
            pos["c1_row"] = close_trade(pos, candle.open, candle.timestamp, reason, label)
        if c2_open:
            close_contract2(c2, candle.open, candle.timestamp, reason, d)
        return finish_scaled(pos)

    target = to_tick(pos["entry"] + d * s.TAKE_PROFIT_AT_R * r)
    hit_target = False
    # 2. Contract 1: exactly the one-contract rules.
    if c1_open:
        track_best(pos, candle)
        hit = check_stop(pos, candle)
        tgt = check_target(pos, candle) if hit is None else None
        if hit is not None:
            pos["c1_row"] = close_trade(pos, hit, candle.timestamp, pos["stage"] + " hit", label)
        elif tgt is not None:
            pos["c1_row"] = close_trade(pos, tgt, candle.timestamp, f"profit target (+{s.TAKE_PROFIT_AT_R:g}R) hit", label)
            hit_target = True
    # 3. Contract 2: its stop is checked first, with the stop it had when the candle opened.
    if c2_open:
        if (d == 1 and candle.low <= c2["stop"]) or (d == -1 and candle.high >= c2["stop"]):
            raw = min(candle.open, c2["stop"]) if d == 1 else max(candle.open, c2["stop"])
            close_contract2(c2, raw, candle.timestamp, "trailing stop hit" if c2["trailing"] else "starting stop hit", d)
        elif s.SCALE_IN_EXIT == "both_2r" and ((d == 1 and candle.high >= target) or (d == -1 and candle.low <= target)):
            raw = max(candle.open, target) if d == 1 else min(candle.open, target)
            close_contract2(c2, raw, candle.timestamp, f"profit target (+{s.TAKE_PROFIT_AT_R:g}R) hit", d)
    c1_open = pos.get("c1_row") is None
    c2_open = c2 is not None and "exit_time" not in c2

    # 4. Last candle of a day that closes early: out at the close.
    if next_day != candle.day:
        if c1_open:
            pos["c1_row"] = close_trade(pos, candle.close, candle.timestamp, "end of day (market closed early)", label)
        if c2_open:
            close_contract2(c2, candle.close, candle.timestamp, "end of day (market closed early)", d)
        return finish_scaled(pos)

    # 5. After the candle closes: move stops, and maybe trigger contract 2.
    if c1_open:
        move_stop(pos, candle)
        gained = (pos["best"] - pos["entry"]) * d
        if c2 is None and not pos.get("add_triggered") and gained >= s.SCALE_IN_AT_R * r:
            pos["add_triggered"] = True
            pos["add_pending"] = True                 # contract 2 buys at the next candle's open
    if c2_open and s.SCALE_IN_EXIT in ("trail_9", "trail_21"):
        if hit_target and not c2["trailing"]:
            # Contract 1 just closed at 2R: contract 2 now risks nothing on itself.
            c2["trailing"] = True
            new = better_stop(d, c2["stop"], to_tick(c2["entry"]))
            if new != c2["stop"]:
                c2["stop"] = new
                c2["changes"].append(f"{candle.timestamp.strftime('%H:%M')} own entry {new:.2f}")
        if c2["trailing"]:
            ema = candle.ema_fast if s.SCALE_IN_EXIT == "trail_9" else candle.ema_mid
            new = better_stop(d, c2["stop"], to_tick(ema - d * s.SCALE_IN_TRAIL_BUFFER_POINTS))
            if new != c2["stop"]:
                c2["stop"] = new
                c2["changes"].append(f"{candle.timestamp.strftime('%H:%M')} trail {new:.2f}")
    return finish_scaled(pos)


# ---------------------------------------------------------------
# Retest entries (ENTRY_MODE = retest_touch or retest_rejection)
# ---------------------------------------------------------------

def retest_step(setup, candle, i):
    """
    Called when candle number i closes (only while no trade is open or
    waiting). Moves a retest setup along, one candle at a time.
    Returns (setup, entry). entry is None, or (is_long, crossover time)
    when the next candle's open should be the entry.

    Rules (longs; shorts are the mirror):
      1. A crossover signal starts a setup (only if none is active, so a
         re-cross during a setup does not restart it or its clock).
      2. On every later candle the setup is CANCELLED if: it is a new day,
         the window is over (more than RETEST_WINDOW_CANDLES candles after
         the crossover), a crossover the other way appears, or the close
         breaks the setup (9 > 21 > 50 lost, close below VWAP, or close
         below the 21 EMA).
      3. Price must first move away: one candle completely above the 9 EMA
         (its low above the 9 EMA).
      4. Then a candle whose low touches the 9 EMA (at or below it) is the
         retest. retest_touch: enter. retest_rejection: enter only if that
         candle also closes above the 9 EMA and is green; otherwise keep
         waiting for a later touch inside the window.
      5. One trade per crossover: the setup ends when it gives an entry.
    """
    if setup is not None:
        d = setup["direction"]
        n = i - setup["index"]                    # candles since the crossover candle
        if d == 1:
            aligned = candle.ema_fast > candle.ema_mid > candle.ema_slow
            opposite = bool(candle.short_signal)
        else:
            aligned = candle.ema_fast < candle.ema_mid < candle.ema_slow
            opposite = bool(candle.long_signal)
        # NaN VWAP makes this False, which cancels (no VWAP = no setup).
        valid = aligned and (candle.close - candle.vwap) * d > 0 and (candle.close - candle.ema_mid) * d > 0
        if candle.day != setup["day"] or n > s.RETEST_WINDOW_CANDLES or opposite or not valid:
            setup = None                          # cancelled, or the window ran out
        elif not setup["moved_away"]:
            beyond = candle.low > candle.ema_fast if d == 1 else candle.high < candle.ema_fast
            if beyond:
                setup["moved_away"] = True        # a whole candle past the 9 EMA
        else:
            touched = candle.low <= candle.ema_fast if d == 1 else candle.high >= candle.ema_fast
            confirmed = True
            if s.ENTRY_MODE == "retest_rejection":
                # Closes back past the 9 EMA in the trade direction, green for longs / red for shorts.
                confirmed = (candle.close - candle.ema_fast) * d > 0 and (candle.close - candle.open) * d > 0
            if touched and confirmed:
                return None, (d == 1, setup["cross_time"])
    # A new crossover starts a setup when none is active (also right after a cancel).
    if setup is None and (candle.long_signal or candle.short_signal):
        setup = {"direction": 1 if candle.long_signal else -1, "index": i, "day": candle.day,
                 "cross_time": candle.timestamp, "moved_away": False}
    return setup, None


# ---------------------------------------------------------------
# The main loop
# ---------------------------------------------------------------

def run_backtest(symbol, table):
    """Replay every 1-minute candle in order, as the bot would see them live.
    Returns (trades table, daily table, skipped counts)."""
    label = TRADE_LABEL.get(symbol, symbol)
    t = add_indicators(to_mnq_prices(table))
    t["day"] = t["timestamp"].dt.strftime("%Y-%m-%d")
    # The first open of each day (8:30 candle), used by the midday with_day rule.
    t["day_open"] = t.groupby("day")["open"].transform("first")
    t["clock"] = t["timestamp"].dt.strftime("%H:%M")
    rows = list(t.itertuples(index=False))

    trades, skipped = [], {}
    daily = {}                 # day -> net profit so far
    position = None            # the open trade, or None
    pending = None             # signal candle waiting to be filled next candle
    pending_long = None        # its direction (retest touch candles are not crossovers)
    pending_cross = None       # the crossover that started it
    setup = None               # a retest setup in progress (retest modes only)
    if s.SCALE_IN_STOP not in ("off", "entry", "halfway") or s.SCALE_IN_EXIT not in ("both_2r", "trail_9", "trail_21"):
        raise ValueError("SCALE_IN_STOP must be off, entry or halfway; SCALE_IN_EXIT must be both_2r, trail_9 or trail_21")
    if s.SCALE_IN_STOP != "off" and (s.CONTRACTS != 1 or not s.TAKE_PROFIT_AT_R):
        raise ValueError("Scaling in needs CONTRACTS = 1 and a TAKE_PROFIT_AT_R target")
    if s.ENTRY_MODE not in ("crossover", "retest_touch", "retest_rejection"):
        raise ValueError(f"ENTRY_MODE must be crossover, retest_touch or retest_rejection, not {s.ENTRY_MODE!r}")
    # Name used in the skipped counts when the trend vs chop filter blocks a trade.
    FILTER_SKIP = f"trend vs chop filter ({s.REGIME_FILTER})"
    # Name used in the skipped counts when the midday rule blocks a trade.
    MIDDAY_SKIP = f"midday rule ({s.MIDDAY_RULE})"

    for i, candle in enumerate(rows):
        day_net = daily.setdefault(candle.day, 0.0)
        next_day = rows[i + 1].day if i + 1 < len(rows) else None

        # A. Fill a signal from the previous candle at this candle's open.
        if pending is not None:
            if not pending_long and s.TRADE_DIRECTION == "long":
                # Longs only: the short signal is not traded (everything else is unchanged).
                skipped["short signal (longs only)"] = skipped.get("short signal (longs only)", 0) + 1
            # On early-close (half) days entries stop 3 hours earlier (see market_days.py).
            elif (position is None and candle.day == pending.day and in_window(candle.day)
                    and s.ENTRY_WINDOW_START <= candle.clock <= close_time(candle.day, s.ENTRY_WINDOW_END)):
                position, why = open_trade(pending, candle, pending_long, pending_cross)
                if why:
                    skipped[why] = skipped.get(why, 0) + 1
            pending = None

        # B. Manage the open trade with this candle.
        if position is not None and s.SCALE_IN_STOP != "off":
            # Scaling in: contract 1 and contract 2 together (see manage_scaled).
            row = manage_scaled(position, candle, next_day, label)
            if row is not None:
                trades.append(row)
                daily[candle.day] = day_net + row["profit"]
                position = None
        if position is not None and s.SCALE_IN_STOP == "off":
            exit_price, reason = None, None
            force_close = close_time(candle.day, s.FORCE_CLOSE_TIME)    # 11:55 on half days
            if candle.clock >= force_close:
                exit_price, reason = candle.open, ("end of day (2:55 PM close)" if force_close == s.FORCE_CLOSE_TIME
                                                   else "end of day (half day, 11:55 AM close)")
            else:
                track_best(position, candle)
                hit = check_stop(position, candle)
                target = check_target(position, candle) if hit is None else None
                if hit is not None:
                    exit_price, reason = hit, position["stage"] + " hit"
                elif target is not None:
                    exit_price, reason = target, f"profit target (+{s.TAKE_PROFIT_AT_R:g}R) hit"
                elif next_day != candle.day:
                    # Last candle of the day (early-close days): out at the close.
                    exit_price, reason = candle.close, "end of day (market closed early)"
                else:
                    move_stop(position, candle)
            if exit_price is not None:
                row = close_trade(position, exit_price, candle.timestamp, reason, label)
                trades.append(row)
                daily[candle.day] = day_net + row["profit"]
                position = None

        # C. Look for a new signal when this candle closes.
        limit_hit = s.DAILY_LOSS_LIMIT and daily[candle.day] <= -s.DAILY_LOSS_LIMIT
        if s.ENTRY_MODE == "crossover":
            # Original rule: enter right after the crossover.
            if position is None and pending is None and (candle.long_signal or candle.short_signal):
                if limit_hit:
                    skipped["daily loss limit"] = skipped.get("daily loss limit", 0) + 1
                elif not filter_allows(candle, bool(candle.long_signal)):
                    # Trend vs chop filter says choppy: skip (see REGIME_FILTER).
                    skipped[FILTER_SKIP] = skipped.get(FILTER_SKIP, 0) + 1
                elif not midday_allows(candle, bool(candle.long_signal)):
                    # Midday rule says no (see MIDDAY_RULE).
                    skipped[MIDDAY_SKIP] = skipped.get(MIDDAY_SKIP, 0) + 1
                else:
                    pending, pending_long, pending_cross = candle, bool(candle.long_signal), candle.timestamp
        elif position is None and pending is None:
            # Retest rules (see retest_step). Crossovers while a trade is open are skipped.
            setup, entry = retest_step(setup, candle, i)
            if entry is not None:
                if limit_hit:
                    skipped["daily loss limit"] = skipped.get("daily loss limit", 0) + 1
                elif not filter_allows(candle, entry[0]):
                    # Trend vs chop filter says choppy: skip. The setup is used up
                    # (one trade per crossover), so it is not replaced.
                    skipped[FILTER_SKIP] = skipped.get(FILTER_SKIP, 0) + 1
                elif not midday_allows(candle, entry[0]):
                    # Midday rule says no. Like the filter, the setup is used up.
                    skipped[MIDDAY_SKIP] = skipped.get(MIDDAY_SKIP, 0) + 1
                else:
                    pending, (pending_long, pending_cross) = candle, entry

    trades = pd.DataFrame(trades)
    # Only days inside the test window (see test_window.py).
    days = pd.DataFrame([{"date": d, "net_profit": round(v, 2)} for d, v in daily.items() if in_window(d)])
    if not trades.empty:
        counts = trades.groupby(trades["entry_time"].dt.strftime("%Y-%m-%d")).size()
        days["trades"] = days["date"].map(counts).fillna(0).astype(int)
    return trades, days, skipped


# ---------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------

def summarize(label, trades, days, skipped):
    """Print the key numbers in plain English."""
    print(f"\n========== {label} (EMA crossing, Version 1) ==========")
    if trades.empty:
        print("No trades were taken. The rules never lined up.")
        return

    wins = trades[trades["profit"] > 0]
    losses = trades[trades["profit"] < 0]
    gross_win, gross_loss = wins["profit"].sum(), -losses["profit"].sum()

    curve = s.STARTING_CAPITAL + trades["profit"].cumsum()
    peak = curve.cummax().clip(lower=s.STARTING_CAPITAL)
    dd_dollars = (peak - curve).max()
    dd_pct = ((peak - curve) / peak * 100).max()
    traded_days = days[days["trades"] > 0] if "trades" in days else days

    print(f"Period tested:        {trades['entry_time'].min().date()} to {trades['entry_time'].max().date()}")
    print(f"Trades taken:         {len(trades)}  (about {len(trades) / max(len(traded_days), 1):.1f} per trading day)")
    print(f"Win rate:             {len(wins) / len(trades) * 100:.1f}%")
    print(f"Average win:          ${wins['profit'].mean() if len(wins) else 0:,.2f}")
    print(f"Average loss:         ${-losses['profit'].mean() if len(losses) else 0:,.2f}")
    if gross_loss > 0:
        print(f"Profit factor:        {gross_win / gross_loss:.2f}  (above 1.0 = made money)")
    print(f"Gross profit/loss:    ${trades['gross_profit'].sum():+,.2f}  (before costs)")
    print(f"Commissions:          ${trades['commission'].sum():,.2f}")
    print(f"Slippage:             ${trades['slippage_cost'].sum():,.2f}")
    print(f"Net profit/loss:      ${trades['profit'].sum():+,.2f}  (after costs)")
    print(f"Worst drawdown:       ${dd_dollars:,.2f}  ({dd_pct:.1f}% of ${s.STARTING_CAPITAL:,})")
    print(f"Worst day:            ${days['net_profit'].min():+,.2f}   Best day: ${days['net_profit'].max():+,.2f}")
    print(f"Stop distance:        typical {trades['stop_points'].median():.2f} pts "
          f"(${trades['initial_risk'].median():,.2f}), 90% under {trades['stop_points'].quantile(0.9):.2f} pts, "
          f"biggest {trades['stop_points'].max():.2f} pts")
    print("How trades ended:     " + ", ".join(f"{k} {v}" for k, v in trades["exit_reason"].value_counts().items()))
    if skipped:
        print("Signals skipped:      " + ", ".join(f"{k} {v}" for k, v in skipped.items()))


def main():
    # Imported here so the rest of this file works without alpaca-py.
    from data_loader import load_candles

    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    print("Running EMA crossing backtest (1-minute candles)...")
    print(f"Trades taken from {window_text()}")
    print(f"Entry mode: {s.ENTRY_MODE}" + (f" (retest window {s.RETEST_WINDOW_CANDLES} candles)" if s.ENTRY_MODE != "crossover" else "")
          + ("  |  LONGS ONLY" if s.TRADE_DIRECTION == "long" else "")
          + (f"  |  FILTER: {s.REGIME_FILTER}" if s.REGIME_FILTER != "off" else "")
          + (f"  |  MIDDAY: {s.MIDDAY_RULE}" if s.MIDDAY_RULE != "off" else ""))
    if s.QQQ_TO_MNQ:
        print(f"Note: QQQ prices x {s.QQQ_TO_MNQ} stand in for MNQ until real MNQ data is added.")

    for symbol in s.SYMBOLS:
        # DATA_END_DATE (if set) picks a saved data file instead of "up to yesterday".
        table = load_candles(symbol, timeframe_minutes=s.TIMEFRAME_MINUTES, start_date=s.START_DATE,
                             end_date=getattr(s, "DATA_END_DATE", "") or None)
        trades, days, skipped = run_backtest(symbol, table)
        label = TRADE_LABEL.get(symbol, symbol)
        summarize(label, trades, days, skipped)

        trades.to_csv(os.path.join(RESULTS_FOLDER, f"ema_trades_{label}.csv"), index=False)
        days.to_csv(os.path.join(RESULTS_FOLDER, f"ema_daily_{label}.csv"), index=False)
        # Signals that were skipped and why, so the dashboard can show them in Compare.
        with open(os.path.join(RESULTS_FOLDER, f"ema_skipped_{label}.json"), "w") as f:
            json.dump(skipped, f)
        print(f"Every trade saved to results/ema_trades_{label}.csv")

    print("\nReminder: past results do not guarantee future results.")


if __name__ == "__main__":
    main()
