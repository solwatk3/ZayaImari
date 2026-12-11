"""
backtest.py

Runs the strategy over past price data and reports how it would have done.
No real or paper orders are placed. This is a test only.

How to run it (in the Codespace terminal):
    python backtest.py

Results are printed on screen, and every trade is saved to the
"results" folder as a spreadsheet file (.csv).
"""

import math
import os
from dataclasses import dataclass, field
from datetime import time

import pandas as pd

import settings
from test_window import describe as window_text, in_window
from market_days import close_time   # earlier close on half days
from strategy import Candle, SupplyDemandStrategy

# Always use the "results" folder next to this file, no matter where the bot is run from.
RESULTS_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


@dataclass
class Position:
    """An open trade and everything needed to manage it."""
    side: str
    entry_time: object
    entry_price: float
    stop_price: float
    original_stop: float
    shares: int
    shares_left: int
    target_1: float
    target_2: float
    target_1_shares: int
    target_1_hit: bool = False
    exits: list = field(default_factory=list)  # list of (shares, price)
    # The zone this trade came from (saved so the dashboard can draw it).
    zone_high: float = None
    zone_low: float = None


def _to_time(text):
    """Turn a string like "14:45" into a time object."""
    hours, minutes = text.split(":")
    return time(int(hours), int(minutes))


# ---------------------------------------------------------------
# Opening and managing trades
# ---------------------------------------------------------------

def open_position(signal, candle, equity):
    """
    Conservative entry: enter at the OPEN of the candle after the signal
    (the earliest realistic fill).
    Zone-edge entry: enter at the zone edge price the signal carries.
    Then work out how many shares to buy or sell.
    Returns None if the trade cannot be taken.
    """
    is_long = signal.side == "long"
    slip = settings.SLIPPAGE_PER_SHARE
    base = signal.entry_price if signal.entry_price is not None else candle.open
    entry = base + slip if is_long else base - slip

    # Risk per share = distance from entry to stop.
    risk_per_share = entry - signal.stop_price if is_long else signal.stop_price - entry
    if risk_per_share <= 0:
        return None  # price already jumped past the stop

    # Shares so that hitting the stop loses RISK_PER_TRADE_PCT of the account,
    # but never more than the leverage cap allows.
    risk_dollars = equity * settings.RISK_PER_TRADE_PCT / 100
    shares = math.floor(risk_dollars / risk_per_share)
    max_shares = math.floor(equity * settings.MAX_LEVERAGE / entry)
    shares = min(shares, max_shares)
    if shares < 1:
        return None

    direction = 1 if is_long else -1
    return Position(
        side=signal.side,
        entry_time=candle.time,
        entry_price=entry,
        stop_price=signal.stop_price,
        original_stop=signal.stop_price,
        shares=shares,
        shares_left=shares,
        target_1=entry + direction * settings.TARGET_1_R * risk_per_share,
        target_2=entry + direction * settings.TARGET_2_R * risk_per_share,
        target_1_shares=math.floor(shares * settings.TARGET_1_PORTION),
        zone_high=signal.zone_high,
        zone_low=signal.zone_low,
    )


def _exit(position, shares, price):
    """Record selling (or buying back) some shares, with slippage."""
    slip = settings.SLIPPAGE_PER_SHARE
    fill = price - slip if position.side == "long" else price + slip
    position.exits.append((shares, fill))
    position.shares_left -= shares


def manage_position(position, candle, force_close_time, stop_only=False):
    """
    Check one candle against an open trade.
    Order of checks (cautious on purpose): force-close time, then stop,
    then targets. If the stop and a target are both touched inside the
    same candle, we assume the stop happened first.
    Returns True when the trade is fully closed.
    """
    is_long = position.side == "long"

    # 1. End of day: close everything at this candle's open.
    if candle.time.time() >= force_close_time:
        _exit(position, position.shares_left, candle.open)
        return True

    # 2. Stop-loss. If price opened past the stop, we get the open price.
    stop_hit = candle.low <= position.stop_price if is_long else candle.high >= position.stop_price
    if stop_hit:
        if is_long:
            price = min(candle.open, position.stop_price)
        else:
            price = max(candle.open, position.stop_price)
        _exit(position, position.shares_left, price)
        return True

    # On the candle a zone-edge order fills, we cannot tell if price hit a
    # target before or after our fill, so (cautious on purpose) we only
    # check the stop on that candle.
    if stop_only:
        return False

    # 3. Target 1: take part of the trade off, then protect the rest.
    if not position.target_1_hit:
        hit_1 = candle.high >= position.target_1 if is_long else candle.low <= position.target_1
        if hit_1:
            position.target_1_hit = True
            if position.target_1_shares > 0:
                _exit(position, position.target_1_shares, position.target_1)
            if settings.MOVE_STOP_TO_BREAKEVEN:
                position.stop_price = position.entry_price
            if position.shares_left == 0:
                return True

    # 4. Target 2: close whatever is left.
    if position.target_1_hit:
        hit_2 = candle.high >= position.target_2 if is_long else candle.low <= position.target_2
        if hit_2:
            _exit(position, position.shares_left, position.target_2)
            return True

    return False


def trade_record(symbol, position, exit_time):
    """Turn a closed trade into one row for the results table."""
    direction = 1 if position.side == "long" else -1
    profit = sum(direction * shares * (price - position.entry_price)
                 for shares, price in position.exits)
    risked = position.shares * abs(position.entry_price - position.original_stop)
    shares_out = sum(shares for shares, _ in position.exits)
    avg_exit = sum(shares * price for shares, price in position.exits) / shares_out
    return {
        "symbol": symbol,
        "side": position.side,
        "entry_time": position.entry_time,
        "exit_time": exit_time,
        "shares": position.shares,
        "entry_price": round(position.entry_price, 2),
        "stop_price": round(position.original_stop, 2),
        "avg_exit_price": round(avg_exit, 2),
        "hit_target_1": position.target_1_hit,
        "profit": round(profit, 2),
        "r_multiple": round(profit / risked, 2) if risked else 0.0,
        # Extra columns for the dashboard trade chart.
        "target_1": round(position.target_1, 2),
        "target_2": round(position.target_2, 2),
        "zone_high": round(position.zone_high, 2),
        "zone_low": round(position.zone_low, 2),
    }


# ---------------------------------------------------------------
# The main loop
# ---------------------------------------------------------------

def run_backtest(symbol, table):
    """Replay every candle in order, exactly as the bot would see them live."""
    strategy = SupplyDemandStrategy()
    force_close_time = _to_time(settings.FORCE_CLOSE_TIME)
    shutoff_level = settings.STARTING_CAPITAL * (1 - settings.MAX_TOTAL_LOSS_PCT / 100)

    equity = settings.STARTING_CAPITAL
    position = None
    pending_signal = None
    trades = []
    shutoff_date = None

    for row in table.itertuples(index=False):
        candle = Candle(time=row.timestamp, open=row.open, high=row.high,
                        low=row.low, close=row.close)

        # A. Fill a signal from the previous candle at this candle's open.
        #    Signals never carry over into a new day.
        if pending_signal is not None:
            if (position is None and candle.time.date() == pending_signal.signal_time.date()
                    and in_window(candle.time)):
                position = open_position(pending_signal, candle, equity)
            pending_signal = None

        # B. Manage the open trade with this candle.
        if position is not None:
            # On early-close (half) days the force close moves 3 hours earlier (see market_days.py).
            close_at = _to_time(close_time(str(candle.time)[:10], settings.FORCE_CLOSE_TIME))
            if manage_position(position, candle, close_at):
                record = trade_record(symbol, position, candle.time)
                trades.append(record)
                equity += record["profit"]
                position = None

                # Total-loss shutoff.
                if equity <= shutoff_level:
                    shutoff_date = candle.time.date()
                    break

        # C. Let the strategy see the finished candle.
        signal = strategy.on_candle(candle)
        # Signals outside the test window are ignored (the strategy still saw the candle).
        if signal is not None and position is None and in_window(candle.time):
            if signal.entry_price is None:
                # Conservative entry: fill at the next candle's open (step A).
                pending_signal = signal
            else:
                # Zone-edge entry: filled on THIS candle at the zone edge.
                position = open_position(signal, candle, equity)
                # Same-candle stop check: price may have run through the zone.
                if position is not None and manage_position(
                        position, candle, force_close_time, stop_only=True):
                    record = trade_record(symbol, position, candle.time)
                    trades.append(record)
                    equity += record["profit"]
                    position = None
                    if equity <= shutoff_level:
                        shutoff_date = candle.time.date()
                        break

    return pd.DataFrame(trades), equity, shutoff_date


# ---------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------

def summarize(symbol, trades, final_equity, shutoff_date):
    """Print the key numbers in plain English."""
    start = settings.STARTING_CAPITAL
    print(f"\n========== {symbol} ==========")

    if trades.empty:
        print("No trades were taken. The rules never lined up.")
        return

    wins = trades[trades["profit"] > 0]
    losses = trades[trades["profit"] < 0]
    gross_win = wins["profit"].sum()
    gross_loss = -losses["profit"].sum()

    # Biggest drop from a high point in the account (max drawdown).
    curve = start + trades["profit"].cumsum()
    peak = curve.cummax().clip(lower=start)
    drawdown_pct = ((peak - curve) / peak * 100).max()

    # Longest run of losing trades in a row.
    streak = longest = 0
    for profit in trades["profit"]:
        streak = streak + 1 if profit < 0 else 0
        longest = max(longest, streak)

    first_day = trades["entry_time"].min().date()
    last_day = trades["entry_time"].max().date()

    print(f"Period tested:        {first_day} to {last_day}")
    print(f"Trades taken:         {len(trades)}")
    print(f"Win rate:             {len(wins) / len(trades) * 100:.1f}%")
    print(f"Wins / losses / even: {len(wins)} / {len(losses)} / "
          f"{len(trades) - len(wins) - len(losses)}")
    print(f"Average result:       {trades['r_multiple'].mean():+.2f} R per trade")
    if gross_loss > 0:
        print(f"Profit factor:        {gross_win / gross_loss:.2f}  (above 1.0 = made money)")
    print(f"Total profit:         ${final_equity - start:+,.2f}")
    print(f"Return:               {(final_equity - start) / start * 100:+.1f}%")
    print(f"Worst drawdown:       {drawdown_pct:.1f}%")
    print(f"Longest losing run:   {longest} trades")
    if shutoff_date:
        print(f"!! 30% shutoff triggered on {shutoff_date}. Trading stopped.")


def main():
    # Imported here so the rest of this file works without alpaca-py.
    from data_loader import load_candles

    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    print("Running backtest...")
    print(f"Trades taken from {window_text()}")

    for symbol in settings.SYMBOLS:
        table = load_candles(symbol)
        trades, final_equity, shutoff_date = run_backtest(symbol, table)
        summarize(symbol, trades, final_equity, shutoff_date)

        out_file = os.path.join(RESULTS_FOLDER, f"trades_{symbol}.csv")
        trades.to_csv(out_file, index=False)
        print(f"Every trade saved to {out_file}")

    print("\nReminder: past results do not guarantee future results.")


if __name__ == "__main__":
    main()