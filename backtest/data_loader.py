"""
data_loader.py

Downloads past 5-minute candles from Alpaca and saves them to the
"data" folder, so the next run loads instantly instead of downloading again.

Your API keys are read from the private .env file in the main
ZayaImari folder (ALPACA_API_KEY and ALPACA_SECRET_KEY).
The .env file is listed in .gitignore, so it never goes to GitHub.
"""

import os
from datetime import datetime, timedelta, time

import pandas as pd
from dotenv import load_dotenv

import settings
from market_days import trim_early_closes

# Load the API keys from the .env file in the main ZayaImari folder
# (one level up from this backtest folder).
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

# Always use the "data" folder next to this file, no matter where the bot is run from.
DATA_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# Regular US market hours in Central Time (8:30 AM to 3:00 PM).
MARKET_OPEN = time(8, 30)
MARKET_CLOSE = time(15, 0)


def _end_date():
    """Use the END_DATE setting, or yesterday if it is empty."""
    if settings.END_DATE:
        return settings.END_DATE
    return (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")


def _download(symbol, start, end, minutes):
    """Ask Alpaca for the candles and return them as a table.
    minutes = candle size (5 for the supply-and-demand test, 1 for EMA)."""
    # These imports live here so the rest of the bot still loads
    # even before alpaca-py is installed.
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
    from alpaca.data.enums import DataFeed, Adjustment

    key = os.getenv("ALPACA_API_KEY")
    secret = os.getenv("ALPACA_SECRET_KEY")
    if not key or not secret:
        raise SystemExit("Alpaca keys not found. Check your .env file in the ZayaImari folder.")

    client = StockHistoricalDataClient(key, secret)
    feed = DataFeed.SIP if settings.DATA_FEED == "sip" else DataFeed.IEX

    request = StockBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=TimeFrame(minutes, TimeFrameUnit.Minute),
        start=datetime.strptime(start, "%Y-%m-%d"),
        end=datetime.strptime(end, "%Y-%m-%d") + timedelta(days=1),
        feed=feed,
        adjustment=Adjustment.SPLIT,
    )

    print(f"  Downloading {symbol} from Alpaca (this can take a minute)...")
    table = client.get_stock_bars(request).df
    if table.empty:
        raise SystemExit(f"Alpaca returned no data for {symbol}.")

    # Alpaca returns a two-level index (symbol, timestamp). Flatten it.
    table = table.reset_index()
    return table[["timestamp", "open", "high", "low", "close", "volume"]]


def load_candles(symbol, timeframe_minutes=None, start_date=None, end_date=None):
    """
    Return a table of regular-hours candles for one symbol,
    with times converted to Central Time.
    timeframe_minutes and start_date are optional. Left out, they come
    from settings.py (the supply-and-demand test). The EMA test passes
    its own (1-minute candles).
    """
    minutes = timeframe_minutes or settings.TIMEFRAME_MINUTES
    start = start_date or settings.START_DATE
    end = end_date or _end_date()     # end_date given = use that saved range
    os.makedirs(DATA_FOLDER, exist_ok=True)
    cache_file = os.path.join(
        DATA_FOLDER, f"{symbol}_{minutes}min_{start}_to_{end}.csv")

    # Use the saved copy if we already downloaded this exact range.
    if os.path.exists(cache_file):
        print(f"  Loading saved data for {symbol}")
        table = pd.read_csv(cache_file)
    else:
        table = _download(symbol, start, end, minutes)
        table.to_csv(cache_file, index=False)

    # Convert times from UTC to Central Time.
    table["timestamp"] = pd.to_datetime(table["timestamp"], utc=True)
    table["timestamp"] = table["timestamp"].dt.tz_convert(settings.TIMEZONE)

    # Keep only regular market hours (skip pre-market and after-hours).
    clock = table["timestamp"].dt.time
    table = table[(clock >= MARKET_OPEN) & (clock < MARKET_CLOSE)]

    # On early-close days, drop the after-hours candles after 12:00 PM (see market_days.py).
    table = trim_early_closes(table)

    return table.sort_values("timestamp").reset_index(drop=True)