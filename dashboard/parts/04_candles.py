# Part 4 of the dashboard server: Price candles (for the trade chart).
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
# ==================== Price candles (for the trade chart) ====================

DATA_DIR = os.path.join(BACKTEST_DIR, "data")
candle_cache = {}    # (symbol, minutes, file name) -> table, so only the first chart is slow
ema_cache = {}       # (symbol, file name) -> (settings file time, table with EMAs and VWAP)
FILE_DATES_RE = re.compile(r"_(\d{4}-\d{2}-\d{2})_to_(\d{4}-\d{2}-\d{2})\.csv$")


def candle_file(symbol, minutes, day=None):
    """The saved candle file to use for a symbol and candle size. With a day
    ("YYYY-MM-DD"), the newest file whose dates cover that day (None if no file
    does); without one, the newest file. Names end in their dates, so the last
    one in name order is the newest."""
    start = f"{symbol}_{minutes}min_"
    files = sorted(f for f in os.listdir(DATA_DIR)
                   if f.startswith(start) and f.endswith(".csv")) if os.path.isdir(DATA_DIR) else []
    if day:
        files = [f for f in files if (m := FILE_DATES_RE.search(f)) and m.group(1) <= day <= m.group(2)]
    return files[-1] if files else None


def load_candles(symbol, minutes=5, day=None):
    """Reads a saved candle file for a symbol and candle size (one that
    data_loader.py downloaded), in Central Time. Kept in memory after.
    With a day, uses the file that covers that day (for example 2016-2020
    trades need the 2016-2020 file, not the newest one)."""
    newest = (candle_file(symbol, minutes, day) if day else None) or candle_file(symbol, minutes)
    if not newest:
        raise ValueError(f"No saved {minutes}-minute price data for {symbol}. Run the backtest first.")
    key = (symbol, minutes, newest)
    if key not in candle_cache:
        t = pd.read_csv(os.path.join(DATA_DIR, newest))
        t["timestamp"] = pd.to_datetime(t["timestamp"], utc=True).dt.tz_convert("America/Chicago")
        # Regular market hours only, the same candles the backtests use.
        clock = t["timestamp"].dt.strftime("%H:%M")
        t = t[(clock >= "08:30") & (clock < "15:00")].reset_index(drop=True)
        t["day"] = t["timestamp"].dt.strftime("%Y-%m-%d")   # worked out once, for fast lookups
        candle_cache[key] = t
    return candle_cache[key]


def load_ema_candles(symbol, st, minutes=None, day=None):
    """The candles (1-minute unless told otherwise) in MNQ size with the
    9/21/50 EMAs and VWAP, worked out by the strategy's own code so they match
    the backtest. Worked out again if the data or ema_settings.py changes.
    With a day, uses the data file that covers that day."""
    import importlib
    if BACKTEST_DIR not in sys.path:
        sys.path.insert(0, BACKTEST_DIR)
    minutes = minutes or st["minutes"]
    raw = load_candles(symbol, minutes, day)
    newest = (candle_file(symbol, minutes, day) if day else None) or candle_file(symbol, minutes)
    stamp = os.path.getmtime(st["settings"])
    key = (symbol, minutes, newest)
    if key not in ema_cache or ema_cache[key][0] != stamp:
        import ema_settings
        import ema_strategy
        importlib.reload(ema_settings)      # pick up any settings you just saved
        importlib.reload(ema_strategy)
        t = ema_strategy.add_indicators(ema_strategy.to_mnq_prices(raw))
        ema_cache[key] = (stamp, t)
    return ema_cache[key][1]


