# Part 1 of the dashboard server: Settings.
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
# ==================== Settings ====================

HOST = "127.0.0.1"
PORT = 4848                      # BookedUp uses 4747, so both can run at once
IDLE_MINUTES = 120               # stop after this long with no button presses

DASH_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(DASH_DIR)                       # ZayaImari
BACKTEST_DIR = os.path.join(PROJECT_DIR, "backtest")
RESULTS_DIR = os.path.join(BACKTEST_DIR, "results")
SETTINGS_FILE = os.path.join(BACKTEST_DIR, "settings.py")

TOKEN_FILE = os.path.join(DASH_DIR, ".token")                 # gitignored
STARS_FILE = os.path.join(DASH_DIR, "stars.json")             # trades starred for mentor review
HISTORY_FILE = os.path.join(DASH_DIR, "run-history.jsonl")    # one line per backtest run
PINS_FILE = os.path.join(DASH_DIR, "pins.json")               # settings pinned to the Key settings card, per strategy

# Pinned settings for a strategy that has never been pinned (the ones its tests change most).
DEFAULT_PINS = {
    "ema": ["ENTRY_MODE", "RETEST_WINDOW_CANDLES", "TRADE_DIRECTION", "TAKE_PROFIT_AT_R", "TRAIL_START_AT_R", "BREAKEVEN_AT_R",
            "MAX_STOP_POINTS", "DAILY_LOSS_LIMIT", "TIMEFRAME_MINUTES"],
    "nia": ["TEST_MODE", "SLOPE_MIN", "STOP_ATR", "TARGET_R", "MAX_COST_SHARE", "MAX_TRADES_PER_DAY"],
    "sd": ["ENTRY_TYPE", "A_PLUS_ONLY", "TRADE_WINDOW_START", "TRADE_WINDOW_END", "RISK_PER_TRADE_PCT",
           "MAX_TRADES_PER_DAY", "MOVE_STOP_TO_BREAKEVEN", "TIMEFRAME_MINUTES"],
}
REVIEW_FILE = os.path.join(PROJECT_DIR, "docs", "mentor-review.md")

# The strategies the dashboard can show. Each has its own settings file,
# backtest script, results files, starred trades and mentor review list.
STRATEGIES = {
    "sd": {
        "name": "Supply & Demand",
        "folder": "Supply and Demand",           # mentor-packages/Supply and Demand/
        "detail": "5-min candles, QQQ and SPY",
        "settings": SETTINGS_FILE,
        "script": "backtest.py",
        "prefix": "trades_",                     # results/trades_QQQ.csv
        "stars": STARS_FILE,
        "review": REVIEW_FILE,
        "minutes": 5,
    },
    "ema": {
        "name": "EMA Cross",
        "folder": "EMA Cross",                   # mentor-packages/EMA Cross/
        "detail": "1-min candles, MNQ (QQQ stand-in)",
        "settings": os.path.join(BACKTEST_DIR, "ema_settings.py"),
        "script": "ema_backtest.py",
        "prefix": "ema_trades_",                 # results/ema_trades_MNQ.csv
        "stars": os.path.join(DASH_DIR, "stars-ema.json"),
        "review": os.path.join(PROJECT_DIR, "docs", "mentor-review-ema.md"),
        "minutes": 1,
    },
    "nia": {
        "name": "Nia 2.0",
        "folder": "Nia 2.0",                     # mentor-packages/Nia 2.0/
        "detail": "5-min setups, 1-min fills, MNQ (QQQ stand-in)",
        "settings": os.path.join(BACKTEST_DIR, "nia_settings.py"),
        "script": "nia_backtest.py",
        "prefix": "nia_trades_",                 # results/nia_trades_MNQ.csv
        "stars": os.path.join(DASH_DIR, "stars-nia.json"),
        "review": os.path.join(PROJECT_DIR, "docs", "mentor-review-nia.md"),
        "minutes": 5,
    },
}

# Trades labelled MNQ were run on this stand-in symbol's price data.
DATA_SYMBOL = {"MNQ": "QQQ"}


def get_strategy(body):
    """The strategy a button press is about (Supply & Demand if not given)."""
    key = body.get("strategy") or "sd"
    if key not in STRATEGIES:
        raise ValueError("Unknown strategy.")
    return dict(STRATEGIES[key], key=key, name=strategy_name(key))


# Your own names for the strategies (Rename strategy in the Strategy menu).
# Only the name shown changes: the code, settings files and the
# mentor-packages folder stay the same.
STRATEGY_NAMES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "strategy-names.json")


def strategy_name(key):
    """The strategy's name: your renamed one, or the built-in one."""
    return read_json(STRATEGY_NAMES_FILE, {}).get(key) or STRATEGIES[key]["name"]


# Apps opened from Spotlight get a bare PATH, so add Homebrew's folders
# (git lives there).
ENV = dict(os.environ)
ENV["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
ENV["PYTHONUNBUFFERED"] = "1"    # backtest output shows up line by line

# Settings that only allow certain words, shown as drop-downs on the page.
CHOICES = {
    "ENTRY_TYPE": ["zone_edge", "conservative"],
    "DATA_FEED": ["sip", "iex"],
    "ENTRY_MODE": ["crossover", "retest_touch", "retest_rejection"],
    "TRADE_DIRECTION": ["both", "long"],
    "REGIME_FILTER": ["off", "ema_slope", "adx", "chop"],
    "MIDDAY_RULE": ["off", "skip", "stricter_slope", "with_day"],
    "SCALE_IN_STOP": ["off", "entry", "halfway"],
    "SCALE_IN_EXIT": ["both_2r", "trail_9", "trail_21"],
}

# Settings that can be left empty (saved as None).
CAN_BE_EMPTY = {"END_DATE"}

# Warn about possible overfitting after this many runs in 7 days.
TWEAK_WARNING_RUNS = 5

# New secret code for this run.
TOKEN = secrets.token_hex(16)
last_used = time.time()

# The backtest or a GitHub save running in the background (only one at a time).
job = None
job_lock = threading.Lock()
job_proc = None       # the program the current job is running (so Stop can end it)


