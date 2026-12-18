"""
Zaya dashboard server (dashboard/server.py)

A tiny web server that runs ONLY on Sol's Mac and serves the Zaya
dashboard page (index.html) at http://127.0.0.1:4848. The page's buttons
call this server, and this server does the real work: reads backtest
results, edits backtest/settings.py, runs the backtest, keeps a run
history, and saves to GitHub.

Uses only what comes with Python, plus pandas (already in the project).
Nothing new to install.

Safety (same rules as the BookedUp dashboard):
  - Listens on 127.0.0.1 only, so no other computer can reach it.
  - Makes a new secret code every time it starts. Every button sends
    that code, so a random website open in your browser cannot press
    the buttons for you.
  - Commands run with fixed arguments (never pasted into a shell), and
    every value from the page is checked first.
  - Never pushes to GitHub unless you tick the box and confirm.
  - Stops by itself after 2 hours of no use, or with the Quit button.

Start it with the Zaya app (Spotlight), or in Terminal:
  cd ~/Claude_Projects/ZayaImari && .venv/bin/python dashboard/server.py
"""

import ast
import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pandas as pd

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


# ==================== Small helpers ====================

def run(args, cwd=PROJECT_DIR):
    """Runs a program with fixed arguments and returns its output.
    Raises an error with the program's own message if it fails."""
    p = subprocess.run(args, cwd=cwd, env=ENV, capture_output=True, text=True, timeout=120)
    out = (p.stdout + p.stderr).strip()
    if p.returncode != 0:
        raise ValueError(out or "Command failed: " + " ".join(args))
    return out


def read_json(path, default):
    """Reads a JSON file, or returns default if it is missing or broken."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Writes data to a JSON file, nicely spaced so git diffs are readable."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


# ==================== Results (from the trade CSV files) ====================

def load_trades(st, folder=None):
    """Reads every results file for this strategy (for example
    backtest/results/trades_<SYMBOL>.csv) into one table.
    folder = an archived run's folder instead of the latest results.
    Returns an empty table if there are no results yet."""
    folder = folder or RESULTS_DIR
    tables = []
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            if name.startswith(st["prefix"]) and name.endswith(".csv"):
                try:
                    t = pd.read_csv(os.path.join(folder, name))
                except (OSError, ValueError, pd.errors.EmptyDataError):
                    continue  # empty file = that symbol took no trades
                if not t.empty:
                    tables.append(t)
    if not tables:
        return pd.DataFrame()
    trades = pd.concat(tables, ignore_index=True)
    # Times have -05:00 and -06:00 mixed (daylight saving), so read them as
    # UTC first, then show them in Central Time like the settings use.
    for col in ("entry_time", "exit_time"):
        trades[col] = pd.to_datetime(trades[col], utc=True).dt.tz_convert("America/Chicago")
    return trades.sort_values("entry_time").reset_index(drop=True)


def starting_capital(st):
    """Reads STARTING_CAPITAL from the strategy's settings (100000 if not found)."""
    for s in read_settings(st):
        if s["name"] == "STARTING_CAPITAL":
            return float(s["value"])
    return 100000.0


def summarize(trades, start):
    """Same numbers backtest.py prints, for one symbol's trades."""
    wins = trades[trades["profit"] > 0]
    losses = trades[trades["profit"] < 0]
    gross_win = wins["profit"].sum()
    gross_loss = -losses["profit"].sum()

    # Account balance after each trade, and the biggest drop from a high point.
    curve = start + trades["profit"].cumsum()
    peak = curve.cummax().clip(lower=start)
    drawdown = float(((peak - curve) / peak * 100).max())

    # Longest run of losing trades in a row.
    streak = longest = 0
    for p in trades["profit"]:
        streak = streak + 1 if p < 0 else 0
        longest = max(longest, streak)

    total = float(trades["profit"].sum())
    # Costs, only in results files that record them (the EMA test does).
    costs = None
    if "commission" in trades and "slippage_cost" in trades:
        costs = round(float(trades["commission"].sum() + trades["slippage_cost"].sum()), 2)
    return {
        "avgWin": round(float(wins["profit"].mean()), 2) if len(wins) else 0.0,
        "avgLoss": round(float(-losses["profit"].mean()), 2) if len(losses) else 0.0,
        "costs": costs,
        "trades": int(len(trades)),
        "wins": int(len(wins)),
        "losses": int(len(losses)),
        "even": int(len(trades) - len(wins) - len(losses)),
        "winRate": round(len(wins) / len(trades) * 100, 1),
        "avgR": round(float(trades["r_multiple"].mean()), 2),
        "profitFactor": round(float(gross_win / gross_loss), 2) if gross_loss > 0 else None,
        "profit": round(total, 2),
        "returnPct": round(total / start * 100, 1),
        "drawdown": round(drawdown, 1),
        "longestLosing": longest,
        "first": trades["entry_time"].min().strftime("%Y-%m-%d"),
        "last": trades["entry_time"].max().strftime("%Y-%m-%d"),
        # Equity curve points for the chart: [date, balance after that trade].
        "curve": [[t.strftime("%Y-%m-%d"), round(float(v), 2)]
                  for t, v in zip(trades["entry_time"], curve)],
    }


def results(st, folder=None):
    """Everything the Results and Trades tabs need, for one strategy.
    folder = an archived run's folder instead of the latest results."""
    folder = folder or RESULTS_DIR
    trades = load_trades(st, folder)
    if trades.empty:
        return {"symbols": {}, "trades": [], "byHour": {}, "lastRun": None}

    start = starting_capital(st)
    symbols = {sym: summarize(t.reset_index(drop=True), start)
               for sym, t in trades.groupby("symbol", sort=True)}

    # Wins and losses by the hour the trade started (helps with "first hour only?").
    # Every hour of the trading window is listed, even ones with no trades.
    sets = {s["name"]: s["value"] for s in read_settings(st)}
    first_hour = int(str(sets.get("TRADE_WINDOW_START", sets.get("ENTRY_WINDOW_START", "08:30")))[:2])
    last_hour = int(str(sets.get("TRADE_WINDOW_END", sets.get("ENTRY_WINDOW_END", "11:30")))[:2])
    hours = set(range(first_hour, last_hour + 1)) | set(trades["entry_time"].dt.hour)
    by_hour = {}
    for hour in sorted(hours):
        t = trades[trades["entry_time"].dt.hour == hour]
        label = f"{(hour - 1) % 12 + 1} {'AM' if hour < 12 else 'PM'}"   # 13 -> "1 PM"
        by_hour[label] = {"won": int((t["profit"] > 0).sum()),
                          "lost": int((t["profit"] < 0).sum()),
                          "trades": int(len(t))}

    stars = read_json(st["stars"], {})
    rows = []
    for r in trades.itertuples(index=False):
        key = trade_key(r.symbol, r.entry_time)
        rows.append({
            "key": key,
            "symbol": r.symbol,
            "side": r.side,
            "entry": r.entry_time.strftime("%Y-%m-%d %H:%M"),
            "exit": r.exit_time.strftime("%H:%M"),
            "shares": int(getattr(r, "shares", getattr(r, "contracts", 0))),
            "entryPrice": float(r.entry_price),
            "stopPrice": float(r.stop_price),
            "exitPrice": float(r.avg_exit_price),
            "hitT1": bool(r.hit_target_1),
            "profit": float(r.profit),
            "r": float(r.r_multiple),
            "star": key in stars,
            "note": stars.get(key, {}).get("note", ""),
            # Only in results made after backtest.py started saving them.
            "target1": number_or_none(r, "target_1"),
            "target2": number_or_none(r, "target_2"),
            "zoneHigh": number_or_none(r, "zone_high"),
            "zoneLow": number_or_none(r, "zone_low"),
            # Only in the EMA test's results.
            "reason": text_or_empty(r, "exit_reason"),
            "stopChanges": text_or_empty(r, "stop_changes"),
            "mfeR": number_or_none(r, "mfe_r"),
            "gross": number_or_none(r, "gross_profit"),
            "costs": (number_or_none(r, "commission") or 0) + (number_or_none(r, "slippage_cost") or 0),
            "swingPrice": number_or_none(r, "swing_price"),
            "swingTime": text_or_empty(r, "swing_time")[11:16],
        })

    # When the results were last written (newest CSV file).
    newest = max(os.path.getmtime(os.path.join(folder, n))
                 for n in os.listdir(folder) if n.startswith(st["prefix"]) and n.endswith(".csv"))
    return {"symbols": symbols, "trades": rows, "byHour": by_hour,
            "lastRun": datetime.fromtimestamp(newest).strftime("%b %d, %Y %I:%M %p")}


def trade_key(symbol, entry_time):
    """A trade's name for starring: symbol plus its start time."""
    return f"{symbol} {entry_time.strftime('%Y-%m-%d %H:%M')}"


def number_or_none(row, column):
    """A number from a trade row, or None if that column is missing or empty
    (older results files do not have the zone and target columns)."""
    value = getattr(row, column, None)
    return None if value is None or pd.isna(value) else float(value)


def text_or_empty(row, column):
    """Text from a trade row, or "" if that column is missing or empty."""
    value = getattr(row, column, None)
    return "" if value is None or (not isinstance(value, str) and pd.isna(value)) else str(value)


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


# ==================== settings.py (read and edit) ====================

ASSIGN_RE = re.compile(r"^([A-Z][A-Z0-9_]*)\s*=\s*(.+)$")


def split_value(rhs):
    """Splits the right side of 'NAME = value  # note' into (value, note).
    Tries each # from left to right until the part before it is a valid
    Python value, so a # inside quotes is never mistaken for a note."""
    for i, ch in enumerate(rhs):
        if ch == "#":
            try:
                ast.literal_eval(rhs[:i].strip())
                return rhs[:i].strip(), rhs[i:].strip()
            except (ValueError, SyntaxError):
                continue
    # No note on this line.
    ast.literal_eval(rhs.strip())  # raises an error if it is not a plain value
    return rhs.strip(), ""


def read_settings(st):
    """Reads settings.py into a list of settings, each with its section,
    plain-English help (the comment lines above it), value and type."""
    with open(st["settings"], encoding="utf-8") as f:
        lines = f.read().split("\n")

    out = []
    section = ""
    comments = []
    last_help = ""      # help of the setting just above (for pairs like START/END)
    prev_was_setting = False
    for i, line in enumerate(lines):
        s = line.strip()
        # Section titles sit between two lines of dashes.
        if (s.startswith("#") and not s.startswith("# -") and 0 < i < len(lines) - 1
                and lines[i - 1].strip().startswith("# -")
                and lines[i + 1].strip().startswith("# -")):
            section = s.lstrip("# ").title()
            comments = []
            continue
        if s.startswith("# -"):
            continue
        if s.startswith("#"):
            comments.append(s.lstrip("#").strip())
            prev_was_setting = False
            continue
        if not s:
            comments = []
            prev_was_setting = False
            continue
        m = ASSIGN_RE.match(line)
        if m:
            value_text, note = split_value(m.group(2))
            value = ast.literal_eval(value_text)
            # A setting right under another one (no comment of its own)
            # shares that one's help, like START_DATE and END_DATE.
            help_text = " ".join(comments) if comments else (last_help if prev_was_setting else "")
            last_help = help_text
            prev_was_setting = True
            if note:
                help_text = (help_text + " (" + note.lstrip("# ").strip() + ")").strip()
            out.append({
                "name": m.group(1),
                "section": section,
                "help": help_text,
                "value": value,
                "type": type(value).__name__,     # bool, int, float, str, list, NoneType
                "choices": CHOICES.get(m.group(1)),
                "canBeEmpty": m.group(1) in CAN_BE_EMPTY,
            })
        comments = []
    return out


def to_python(name, new, old):
    """Checks a value from the page and turns it into Python text for
    settings.py. Raises a plain-English error if it does not fit."""
    if new is None or new == "":
        if name in CAN_BE_EMPTY:
            return "None"
        raise ValueError(f"{name} cannot be empty.")
    if name in CHOICES and new not in CHOICES[name]:
        raise ValueError(f"{name} must be one of: {', '.join(CHOICES[name])}.")
    if isinstance(old, bool):
        if not isinstance(new, bool):
            raise ValueError(f"{name} must be on or off.")
        return "True" if new else "False"
    if isinstance(old, (int, float)):
        if isinstance(new, bool) or not isinstance(new, (int, float)):
            raise ValueError(f"{name} must be a number.")
        if new < 0:
            raise ValueError(f"{name} cannot be negative.")
        return str(int(new)) if isinstance(old, int) and float(new).is_integer() else repr(float(new))
    if isinstance(old, list):
        if not isinstance(new, list) or not new:
            raise ValueError(f"{name} needs at least one symbol.")
        for sym in new:
            if not re.fullmatch(r"[A-Z]{1,6}", str(sym)):
                raise ValueError(f"'{sym}' does not look like a ticker symbol (capital letters only).")
        return "[" + ", ".join(json.dumps(sym) for sym in new) + "]"
    # Text (or a setting that is empty right now but can hold text).
    if not isinstance(new, str):
        raise ValueError(f"{name} must be text.")
    if name.endswith("_DATE") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", new):
        raise ValueError(f"{name} must look like 2021-01-01.")
    if ("TIME" in name or "WINDOW" in name) and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", new):
        raise ValueError(f"{name} must be a 24-hour time like 08:30.")
    if not re.fullmatch(r"[A-Za-z0-9_:\-. ]{1,40}", new):
        raise ValueError(f"{name} has characters that are not allowed.")
    return json.dumps(new)


def save_settings(changes, st):
    """Changes only the value part of each edited line in the settings file.
    Comments, spacing and every other line stay exactly as they were."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("Nothing to save.")
    current = {s["name"]: s["value"] for s in read_settings(st)}
    new_text = {}
    for name, value in changes.items():
        if name not in current:
            raise ValueError(f"Unknown setting: {name}")
        new_text[name] = to_python(name, value, current[name])

    with open(st["settings"], encoding="utf-8") as f:
        lines = f.read().split("\n")
    for i, line in enumerate(lines):
        m = ASSIGN_RE.match(line)
        if m and m.group(1) in new_text:
            value_text, _ = split_value(m.group(2))
            # Keep "NAME = " and everything after the value (spacing and any
            # note) exactly as written. Only the value itself is swapped.
            rest = m.group(2)[len(value_text):]
            lines[i] = line[: m.start(2)] + new_text[m.group(1)] + rest
    with open(st["settings"], "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    name = os.path.basename(st["settings"])
    return {"message": f"Saved {len(new_text)} setting(s) to {name}. Run the backtest to see the effect."}


def settings_snapshot(st):
    """Every setting's current value, for the run history."""
    return {s["name"]: s["value"] for s in read_settings(st)}


# ==================== Variations (named sets of settings) ====================
#
# A variation is a saved copy of every setting for one strategy, with a
# name (for example "Mentor exit test"). Picking one on the Settings tab
# writes its values into the strategy's settings file. Saved in
# dashboard/variations-<strategy>.json, which goes to GitHub.
# Variations only change settings. New RULES still need a code change.

def variations_file(st):
    """Where this strategy's variations are saved."""
    return os.path.join(DASH_DIR, f"variations-{st['key']}.json")


def read_variations(st):
    """Returns {"active": name, "list": {name: {setting: value}}}.
    The first time, it makes one variation called "Original" from the
    settings file as it is right now."""
    data = read_json(variations_file(st), None)
    if not isinstance(data, dict) or not data.get("list"):
        data = {"active": "Original", "list": {"Original": settings_snapshot(st)}}
        write_json(variations_file(st), data)
    if data.get("active") not in data["list"]:
        data["active"] = next(iter(data["list"]))     # the active one was removed by hand
    return data


def variation_differences(st, data=None):
    """Settings where the settings file no longer matches the active
    variation (for example after editing the file in VS Code)."""
    data = data or read_variations(st)
    saved = data["list"][data["active"]]
    return [k for k, v in settings_snapshot(st).items() if k in saved and saved[k] != v]


UNGROUPED = "Ungrouped"     # group shown for variations not put in any group


def variation_group(data, name):
    """The group a variation is in (UNGROUPED if none)."""
    return (data.get("groups") or {}).get(name) or UNGROUPED


def setting_label(name):
    """MAX_STOP_POINTS -> 'Max stop points'; keeps trading terms in capitals (R, EMA, VWAP, MNQ, QQQ)."""
    words = name.lower().split("_")
    caps = {"r": "R", "ema": "EMA", "vwap": "VWAP", "mnq": "MNQ", "qqq": "QQQ"}
    words = [caps.get(w, w) for w in words]
    return (words[0][:1].upper() + words[0][1:] + " " + " ".join(words[1:])).strip()


def variation_notes(data):
    """One short line per variation saying what makes it different: the
    settings where it differs from the value most variations use.
    Example: "Entry mode: retest_touch, Retest window candles: 6"."""
    lists = data["list"]
    common = {}
    for k in {k for v in lists.values() for k in v}:
        values = [json.dumps(v.get(k)) for v in lists.values() if k in v]
        common[k] = max(set(values), key=values.count)     # the value most variations use
    notes = {}
    for name, v in lists.items():
        diffs = [f"{setting_label(k)}: {v[k]}" for k in v if json.dumps(v[k]) != common.get(k)]
        notes[name] = ", ".join(diffs[:4]) + (f" (+{len(diffs) - 4} more)" if len(diffs) > 4 else "") if diffs \
            else "Uses the most common settings"
    return notes


def variations_info(st):
    """What the Settings tab needs: every name, the active one, any settings
    that drifted from it, and how they are organized (groups, archive, notes)."""
    data = read_variations(st)
    names = list(data["list"])
    groups = {n: variation_group(data, n) for n in names}
    # Every saved group, even empty ones (made with New group), in their saved order.
    order = [g for g in data.get("groupOrder", []) if g != UNGROUPED]
    order += [g for g in dict.fromkeys(groups.values()) if g not in order and g != UNGROUPED]
    if UNGROUPED in groups.values():
        order.append(UNGROUPED)                 # ungrouped always last
    return {"active": data["active"], "names": names, "differs": variation_differences(st, data),
            "groups": groups, "groupOrder": order, "archived": [n for n in data.get("archived", []) if n in data["list"]],
            "notes": variation_notes(data), "created": {n: (data.get("created") or {}).get(n, "") for n in names},
            "groupTests": group_tests(st, groups)}


OVERFIT_WARN_AT = 5     # warn when MORE than this many variations of one group ran on the same dates


def group_tests(st, groups):
    """For each group: the test dates its variations were run on most, and
    how many different variations of the group ran on those dates. The more
    you try on the same dates, the more likely the best one is just luck.
    Returns {group: {"dates": ..., "count": n, "warn": bool}}."""
    tried = {}                                     # (group, dates) -> set of variations
    for r in read_history():
        name = (r.get("variation") or "").replace(" (edited)", "")
        if r.get("strategy", "sd") == st["key"] and name in groups:
            tried.setdefault((groups[name], window_label(r)), set()).add(name)
    out = {}
    for (g, dates), names in tried.items():
        if g not in out or len(names) > out[g]["count"]:
            out[g] = {"dates": dates, "count": len(names), "warn": len(names) > OVERFIT_WARN_AT}
    return out


variation_stats_cache = {}     # (strategy, run id) -> stats, so Browse stays quick


def act_variation_stats(body):
    """Each variation's most recent run in History (from its saved trades):
    net after costs, profit factor, max drawdown, trades, win rate, when it
    ran and its test dates. None = never run (or its trades were not saved)."""
    st = get_strategy(body)
    names = list(read_variations(st)["list"])
    latest = {}
    for r in read_history():                       # oldest first, so the last match wins
        label = (r.get("variation") or "").replace(" (edited)", "")
        if r.get("strategy", "sd") == st["key"] and label in names:
            latest[label] = r
    out = {}
    for name in names:
        r = latest.get(name)
        if r is None:
            out[name] = None
            continue
        key = (st["key"], run_id(r))
        if key not in variation_stats_cache:
            folder = os.path.join(ARCHIVE_DIR, st["key"], run_id(r))
            trades = load_trades(st, folder) if os.path.isdir(folder) else pd.DataFrame()
            if trades.empty:
                variation_stats_cache[key] = None
            else:
                start = float((r.get("settings") or {}).get("STARTING_CAPITAL") or starting_capital(st))
                s_ = compare_stats(trades, start)          # all symbols together
                variation_stats_cache[key] = {k: s_[k] for k in ("net", "returnPct", "profitFactor", "drawdown", "drawdownPct", "trades", "winRate")}
        stats = variation_stats_cache[key]
        out[name] = dict(stats, when=r["when"], window=window_label(r), edited="(edited)" in (r.get("variation") or "")) if stats else None
    windows = {v["window"] for v in out.values() if v}
    return {"stats": out, "sameWindow": len(windows) <= 1}


def check_group_name(name):
    """A group name must be short plain text. Returns it trimmed."""
    name = str(name or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9 +_().,:&\-]{1,40}", name):
        raise ValueError("Give the group a name of up to 40 letters, numbers, spaces or + - _ ( ) . , : &")
    return name


def act_move_variation(body):
    """Puts a variation in a group (a new group is created by typing its name)."""
    no_changes_while_running()
    st = get_strategy(body)
    data = read_variations(st)
    name = str(body.get("name", ""))
    if name not in data["list"]:
        raise ValueError("That variation does not exist anymore.")
    group = check_group_name(body.get("group"))
    data.setdefault("groups", {})
    if group == UNGROUPED:
        data["groups"].pop(name, None)
    else:
        data["groups"][name] = group
        data.setdefault("groupOrder", [])
        if group not in data["groupOrder"]:
            data["groupOrder"].append(group)   # new groups go at the end
    write_json(variations_file(st), data)
    return {"message": f"Moved \"{name}\" to the group \"{group}\"."}


def act_rename_group(body):
    """Renames a group (every variation in it follows)."""
    no_changes_while_running()
    st = get_strategy(body)
    data = read_variations(st)
    old = str(body.get("old", ""))
    new = check_group_name(body.get("name"))
    if old == UNGROUPED:
        raise ValueError("Ungrouped is not a real group. Move variations into a named group instead.")
    groups = data.get("groups") or {}
    if old not in groups.values() and old not in data.get("groupOrder", []):
        raise ValueError("That group does not exist anymore.")
    if new != old and new in groups.values():
        raise ValueError(f"There is already a group called \"{new}\". Move the variations into it instead.")
    data["groups"] = {n: (new if g == old else g) for n, g in groups.items()}
    data["groupOrder"] = [new if g == old else g for g in data.get("groupOrder", [])]
    write_json(variations_file(st), data)
    return {"message": f"Renamed the group \"{old}\" to \"{new}\"."}


def act_create_group(body):
    """Makes a new, empty group (variations can be moved into it later)."""
    no_changes_while_running()
    st = get_strategy(body)
    data = read_variations(st)
    name = check_group_name(body.get("name"))
    if name == UNGROUPED or name in data.get("groupOrder", []) or name in (data.get("groups") or {}).values():
        raise ValueError(f"There is already a group called \"{name}\".")
    data.setdefault("groupOrder", []).append(name)
    write_json(variations_file(st), data)
    return {"message": f"Made the group \"{name}\". Use Move on a variation to put it there."}


def act_delete_group(body):
    """Deletes a group, only when it is empty (nothing else is touched)."""
    no_changes_while_running()
    st = get_strategy(body)
    data = read_variations(st)
    name = str(body.get("name", ""))
    if name in (data.get("groups") or {}).values():
        raise ValueError("Only empty groups can be deleted. Move its variations to another group first.")
    data["groupOrder"] = [g for g in data.get("groupOrder", []) if g != name]
    write_json(variations_file(st), data)
    return {"message": f"Deleted the empty group \"{name}\"."}


def act_archive_variation(body):
    """Hides a variation from the menu (archive) or brings it back. Nothing
    is deleted: archived variations stay in Browse under Show archived."""
    no_changes_while_running()
    st = get_strategy(body)
    data = read_variations(st)
    name = str(body.get("name", ""))
    if name not in data["list"]:
        raise ValueError("That variation does not exist anymore.")
    archived = [n for n in data.get("archived", []) if n != name]
    if body.get("archive"):
        if name == data["active"]:
            raise ValueError("Switch to another variation before archiving this one.")
        archived.append(name)
    data["archived"] = archived
    write_json(variations_file(st), data)
    return {"message": f"{'Archived' if body.get('archive') else 'Brought back'} \"{name}\"."}


def active_variation_label(st):
    """The active variation's name for History, with "(edited)" if the
    settings file does not match it."""
    data = read_variations(st)
    return data["active"] + (" (edited)" if variation_differences(st, data) else "")


def sync_active_variation(st):
    """Copies the settings file's current values into the active variation,
    so saving settings on the page also saves them to the variation."""
    data = read_variations(st)
    data["list"][data["active"]] = settings_snapshot(st)
    write_json(variations_file(st), data)
    return data["active"]


def check_variation_name(name):
    """A variation name must be short plain text. Returns it trimmed."""
    name = str(name or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9 +_().,:\-]{1,40}", name):
        raise ValueError("Give the variation a name of up to 40 letters, numbers, spaces or + - _ ( ) . , :")
    return name


def job_running():
    """True while a backtest, batch run or GitHub save is running."""
    return bool(job and job["status"] == "running")


def no_changes_while_running():
    """Settings must not change while a run is using them."""
    if job_running():
        raise ValueError("A run is going. Wait for it to finish before changing settings.")


def act_choose_variation(body):
    """Makes a variation active (the Variation menu)."""
    no_changes_while_running()
    st = get_strategy(body)
    count = apply_variation(st, str(body.get("name", "")))
    return {"message": f"Switched to the variation \"{body.get('name')}\" ({count} setting(s) changed)."}


def apply_variation(st, name):
    """Writes a variation's values into the settings file and makes it the
    active one. Settings the variation does not have (added later) keep
    their value. Returns how many settings changed."""
    data = read_variations(st)
    if name not in data["list"]:
        raise ValueError("That variation does not exist anymore.")
    current = settings_snapshot(st)
    changes = {k: v for k, v in data["list"][name].items() if k in current and current[k] != v}
    if changes:
        save_settings(changes, st)
    data["active"] = name
    write_json(variations_file(st), data)
    return len(changes)


def act_save_variation_as(body):
    """Saves any unsaved edits to the settings file, then stores the result
    as a new variation and makes it the active one."""
    no_changes_while_running()
    st = get_strategy(body)
    name = check_variation_name(body.get("name"))
    data = read_variations(st)
    if name in data["list"]:
        raise ValueError(f"There is already a variation called \"{name}\". Pick another name.")
    group = check_group_name(body.get("group")) if body.get("group") else variation_group(data, data["active"])
    if body.get("changes"):
        save_settings(body["changes"], st)
    data["list"][name] = settings_snapshot(st)
    data.setdefault("created", {})[name] = datetime.now().strftime("%Y-%m-%d %H:%M")   # when it was made
    if group != UNGROUPED:
        data.setdefault("groups", {})[name] = group
        data.setdefault("groupOrder", [])
        if group not in data["groupOrder"]:
            data["groupOrder"].append(group)
    data["active"] = name
    write_json(variations_file(st), data)
    return {"message": f"Saved the variation \"{name}\" in the group \"{group}\". It is now the active one."}


def act_rename_variation(body):
    """Renames a variation, keeping its place in the menu. Past runs in
    History are renamed too, so Compare and the run list stay consistent.
    Packages already made keep the name they were made with."""
    no_changes_while_running()
    st = get_strategy(body)
    data = read_variations(st)
    old = str(body.get("old", ""))
    new = check_variation_name(body.get("name"))
    if old not in data["list"]:
        raise ValueError("That variation does not exist anymore.")
    if new == old:
        return {"message": "The name did not change."}
    if new in data["list"]:
        raise ValueError(f"There is already a variation called \"{new}\". Pick another name.")
    # Rebuild the list in the same order with the new name in the old one's place.
    data["list"] = {(new if k == old else k): v for k, v in data["list"].items()}
    if data["active"] == old:
        data["active"] = new
    if old in (data.get("groups") or {}):
        data["groups"][new] = data["groups"].pop(old)          # keeps its group
    if old in (data.get("created") or {}):
        data["created"][new] = data["created"].pop(old)        # keeps its creation date
    data["archived"] = [new if n == old else n for n in data.get("archived", [])]
    write_json(variations_file(st), data)

    # History: "old" and "old (edited)" become "new" and "new (edited)".
    runs, changed = read_history(), 0
    for r in runs:
        v = r.get("variation") or ""
        if r.get("strategy", "sd") == st["key"] and v in (old, old + " (edited)"):
            r["variation"] = new + v[len(old):]
            changed += 1
    if changed:
        tmp = HISTORY_FILE + ".tmp"          # write a copy first, then swap it in (crash-safe)
        with open(tmp, "w", encoding="utf-8") as f:
            for r in runs:
                f.write(json.dumps(r) + "\n")
        os.replace(tmp, HISTORY_FILE)
    return {"message": f"Renamed \"{old}\" to \"{new}\" ({changed} past run(s) in History updated)."}


def act_rename_strategy(body):
    """Renames a strategy on the dashboard. Only the name shown changes."""
    no_changes_while_running()
    st = get_strategy(body)
    name = str(body.get("name") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9 +_().,:&\-]{1,40}", name):
        raise ValueError("Give the strategy a name of up to 40 letters, numbers, spaces or + - _ ( ) . , : &")
    others = [strategy_name(k) for k in STRATEGIES if k != st["key"]]
    if name in others:
        raise ValueError(f"Another strategy is already called \"{name}\".")
    names = read_json(STRATEGY_NAMES_FILE, {})
    names[st["key"]] = name
    write_json(STRATEGY_NAMES_FILE, names)
    return {"message": f"Renamed the strategy to \"{name}\". Its packages still go to mentor-packages/{st['folder']}/."}


def act_delete_variation(body):
    """Deletes one variation (never the active one). The page asks first."""
    st = get_strategy(body)
    data = read_variations(st)
    name = str(body.get("name", ""))
    if name not in data["list"]:
        raise ValueError("That variation does not exist anymore.")
    if name == data["active"]:
        raise ValueError("Switch to another variation before deleting this one.")
    del data["list"][name]
    (data.get("groups") or {}).pop(name, None)
    (data.get("created") or {}).pop(name, None)
    data["archived"] = [n for n in data.get("archived", []) if n != name]
    write_json(variations_file(st), data)
    return {"message": f"Deleted the variation \"{name}\". Past runs in History are kept."}


# ==================== Run history (overfitting guard) ====================

def read_history():
    """Every past run, oldest first."""
    runs = []
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        runs.append(json.loads(line))
                    except ValueError:
                        pass
    return runs


ARCHIVE_DIR = os.path.join(DASH_DIR, "run-archive")    # gitignored: each run's trade files
KEEP_RUNS = 50                                          # saved runs per strategy; older copies are trimmed


def run_id(entry):
    """A run's id. Runs logged before ids existed use their time."""
    return entry.get("id") or ("old " + entry["when"])


def archive_run(st, rid):
    """Copies this strategy's latest results files into
    dashboard/run-archive/<strategy>/<run id>/, so the run can still be
    packaged after later runs overwrite the results. Keeps the newest
    KEEP_RUNS runs and removes older copies."""
    dest = os.path.join(ARCHIVE_DIR, st["key"], rid)
    os.makedirs(dest, exist_ok=True)
    for f in os.listdir(RESULTS_DIR):
        if (f.endswith(".csv") and (f.startswith(st["prefix"]) or (st["key"] == "ema" and f.startswith("ema_daily_")))) \
                or (st["key"] == "ema" and f.startswith("ema_skipped_") and f.endswith(".json")):
            shutil.copy2(os.path.join(RESULTS_DIR, f), os.path.join(dest, f))   # copy2 keeps the file times
    saved = sorted(os.listdir(os.path.join(ARCHIVE_DIR, st["key"])))          # ids sort oldest first
    for old in saved[:-KEEP_RUNS]:
        shutil.rmtree(os.path.join(ARCHIVE_DIR, st["key"], old), ignore_errors=True)


def strategy_runs(st):
    """This strategy's logged runs, oldest first."""
    return [r for r in read_history() if r.get("strategy", "sd") == st["key"]]


def run_folder(st, entry, current_headline=None):
    """Where a run's trade files are: its saved copy, or (for the newest run,
    if its numbers still match) the latest results. None = not saved."""
    saved = os.path.join(ARCHIVE_DIR, st["key"], run_id(entry))
    if os.path.isdir(saved) and os.listdir(saved):
        return saved
    runs = strategy_runs(st)
    if runs and run_id(runs[-1]) == run_id(entry):
        if current_headline is None:
            current_headline = headline_numbers(results(st))
        if entry.get("results") == current_headline:
            return RESULTS_DIR
    return None


def run_context(body):
    """(strategy, results folder, run entry) for a button press. With no
    "run" in the request it is the latest results (folder and entry None)."""
    st = get_strategy(body)
    rid = body.get("run")
    if not rid:
        return st, None, None
    entry = next((r for r in strategy_runs(st) if run_id(r) == str(rid)), None)
    if entry is None:
        raise ValueError("That run is not in History anymore.")
    folder = run_folder(st, entry)
    if folder is None:
        raise ValueError("This run's trades were not saved (it is from before runs were saved), so it cannot be packaged.")
    return st, folder, entry


def add_history(note, st, window=None, backfill=False):
    """Logs a finished run: which strategy, when, why, the test dates, the
    settings used, what changed since that strategy's last run, and the
    headline numbers. Returns the new entry.
    backfill=True marks a re-run of a test that was first run outside the
    dashboard; those do not count toward the weekly tweak warning."""
    runs = [r for r in read_history() if r.get("strategy", "sd") == st["key"]]
    snap = settings_snapshot(st)
    prev = runs[-1]["settings"] if runs else {}
    changed = {k: [prev.get(k), v] for k, v in snap.items() if prev and prev.get(k) != v}
    r = results(st)
    rid = datetime.now().strftime("%Y%m%d-%H%M%S")
    # Two runs can finish in the same second in a batch: keep ids unique.
    taken = {run_id(x) for x in read_history() if x.get("strategy", "sd") == st["key"]}
    base, n = rid, 2
    while rid in taken or os.path.exists(os.path.join(ARCHIVE_DIR, st["key"], rid)):
        rid, n = f"{base}-{n}", n + 1
    entry = {
        "id": rid,
        "strategy": st["key"],
        "when": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "note": note,
        "variation": active_variation_label(st),   # which named set of settings was used
        "window": window or {"start": "", "end": ""},   # test dates ("" = no limit)
        "first": not runs,          # nothing to compare the first run to
        "changed": changed,
        "results": headline_numbers(r),
        "settings": snap,
        # The written analysis (verdict + findings), compared with this strategy's run before.
        "analysis": analyze(st, r, runs[-1] if runs else None, changed),
    }
    if backfill:
        entry["backfill"] = True
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    archive_run(st, rid)
    return entry


def history(st):
    """One strategy's past runs (newest first) plus how many happened in
    the last 7 days."""
    runs = [r for r in read_history() if r.get("strategy", "sd") == st["key"]]
    week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M")
    # Back-filled re-runs are records of past tests, not new tweaks.
    recent = [r for r in runs if r["when"] >= week_ago and not r.get("backfill")]
    # Runs where at least one setting changed = tweaks.
    tweaks = [r for r in recent if r.get("changed")]
    # For each run: its id, whether it can be packaged, and packages made from it.
    current = headline_numbers(results(st))
    made = [p for p in read_json(PACKAGE_INDEX, []) if p.get("strategy") == st["key"]]
    shown = []
    for r in reversed(runs):
        r = dict(r, id=run_id(r))
        r["canPackage"] = run_folder(st, r, current) is not None
        r["packages"] = [p for p in made if p.get("run") == r["id"]
                         and os.path.exists(os.path.join(PACKAGES_DIR, p["zip"]))]
        shown.append(r)
    return {"runs": shown, "runsThisWeek": len(recent),
            "tweaksThisWeek": len(tweaks), "warnAt": TWEAK_WARNING_RUNS}


def act_delete_run(body):
    """Deletes one run from History and its saved trades. Packages already
    made from it are kept. (The page asks you to confirm first.)"""
    st = get_strategy(body)
    rid = str(body.get("run", ""))
    kept, found = [], None
    for r in read_history():
        if found is None and r.get("strategy", "sd") == st["key"] and run_id(r) == rid:
            found = r
        else:
            kept.append(r)
    if found is None:
        raise ValueError("That run is not in History anymore.")
    # Write to a temporary file first, then swap it in, so a crash cannot
    # leave a half-written history file.
    tmp = HISTORY_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for r in kept:
            f.write(json.dumps(r) + "\n")
    os.replace(tmp, HISTORY_FILE)
    shutil.rmtree(os.path.join(ARCHIVE_DIR, st["key"], rid), ignore_errors=True)
    return {"message": f"Deleted the run from {found['when']}."}


# ==================== Compare runs ====================
#
# Puts 2 to 4 saved runs side by side, from one strategy or several.
# Uses each run's saved trade files in dashboard/run-archive/, so only
# runs started from the dashboard can be compared.

COMPARE_MAX = 6      # most runs you can compare at once


def window_label(entry):
    """A run's test dates in words. Runs from before dates could be picked
    used all the data."""
    w = entry.get("window") or {}
    if not w.get("start") and not w.get("end"):
        return "all data"
    return f"{w.get('start') or 'start of data'} to {w.get('end') or 'latest data'}"


def act_compare_list(body):
    """Every logged run from every strategy, newest first, for the
    Compare tab's checkboxes."""
    out = []
    for r in reversed(read_history()):
        key = r.get("strategy", "sd")
        if key not in STRATEGIES:
            continue
        saved = os.path.join(ARCHIVE_DIR, key, run_id(r))
        out.append({"strategy": key, "strategyName": strategy_name(key), "id": run_id(r),
                    "when": r["when"], "note": r.get("note", ""), "variation": r.get("variation", ""),
                    "window": window_label(r),
                    "canCompare": os.path.isdir(saved) and bool(os.listdir(saved))})
    return {"runs": out, "max": COMPARE_MAX}


def year_return_pct(trades, start):
    """Return % for each calendar year: that year's profit divided by the
    account balance at the start of that year. {"2021": 12.3, ...}"""
    out, bal = {}, float(start)
    years = trades["entry_time"].dt.year.astype(str)
    for y, part in trades.groupby(years, sort=True):
        p = float(part["profit"].sum())
        out[y] = round(p / bal * 100, 1) if bal > 0 else None
        bal += p
    return out


def compare_stats(trades, start):
    """The numbers the Compare table shows, for one symbol's trades."""
    wins = trades[trades["profit"] > 0]
    losses = trades[trades["profit"] < 0]
    gross_win, gross_loss = wins["profit"].sum(), -losses["profit"].sum()
    curve = start + trades["profit"].cumsum()
    peak = curve.cummax().clip(lower=start)
    avg_win = float(wins["profit"].mean()) if len(wins) else 0.0
    avg_loss = float(-losses["profit"].mean()) if len(losses) else 0.0
    has_costs = "commission" in trades and "slippage_cost" in trades
    return {
        "trades": int(len(trades)),
        # Before-costs profit and costs only exist in results that record them (EMA does).
        "gross": round(float(trades["gross_profit"].sum()), 2) if "gross_profit" in trades else None,
        "costs": round(float(trades["commission"].sum() + trades["slippage_cost"].sum()), 2) if has_costs else None,
        "net": round(float(trades["profit"].sum()), 2),
        # Net profit as a % of the starting balance.
        "returnPct": round(float(trades["profit"].sum()) / start * 100, 1) if start else None,
        "winRate": round(len(wins) / len(trades) * 100, 1),
        "profitFactor": round(float(gross_win / gross_loss), 2) if gross_loss > 0 else None,
        "avgWin": round(avg_win, 2),
        "avgLoss": round(avg_loss, 2),
        "winLossRatio": round(avg_win / avg_loss, 2) if avg_loss else None,
        "avgR": round(float(trades["r_multiple"].mean()), 2),
        "drawdown": round(float((peak - curve).max()), 2),                 # biggest drop, in dollars
        "drawdownPct": round(float(((peak - curve) / peak * 100).max()), 1),
        "first": trades["entry_time"].min().strftime("%Y-%m-%d"),
        "last": trades["entry_time"].max().strftime("%Y-%m-%d"),
        "endings": ({k: int(v) for k, v in trades["exit_reason"].value_counts().items()}
                    if "exit_reason" in trades else {}),
        "curve": profit_curve(trades),
        **extra_stats(trades),
        "byYearPct": year_return_pct(trades, start),
    }


def side_stats(part):
    """Net profit, trade count and profit factor for one side (longs or shorts)."""
    if part.empty:
        return None, 0, None
    loss = -part.loc[part["profit"] < 0, "profit"].sum()
    win = part.loc[part["profit"] > 0, "profit"].sum()
    return round(float(part["profit"].sum()), 2), int(len(part)), (round(float(win / loss), 2) if loss > 0 else None)


def extra_stats(trades):
    """The extra Compare numbers: longs vs shorts, year by year, largest
    loss, longest losing streak, typical stop and typical dollar risk."""
    out = {}
    side = trades["side"] if "side" in trades else pd.Series([""] * len(trades))
    out["longNet"], out["longTrades"], out["longPF"] = side_stats(trades[side == "long"])
    out["shortNet"], out["shortTrades"], out["shortPF"] = side_stats(trades[side == "short"])
    out["largestLoss"] = round(float(trades["profit"].min()), 2) if (trades["profit"] < 0).any() else 0.0
    # Longest run of losing trades in a row.
    streak = best = 0
    for p in trades["profit"]:
        streak = streak + 1 if p < 0 else 0
        best = max(best, streak)
    out["losingStreak"] = best
    # Typical (median) stop distance and dollar risk. EMA records them; for
    # supply and demand they are worked out from the entry and stop prices.
    if "stop_points" in trades:
        stop = trades["stop_points"]
    elif {"entry_price", "stop_price"} <= set(trades.columns):
        stop = (trades["entry_price"] - trades["stop_price"]).abs()
    else:
        stop = None
    out["typicalStop"] = round(float(stop.median()), 2) if stop is not None else None
    if "initial_risk" in trades:
        risk = trades["initial_risk"]
    elif stop is not None and "shares" in trades:
        risk = stop * trades["shares"]
    else:
        risk = None
    out["typicalRisk"] = round(float(risk.median()), 2) if risk is not None else None
    out["maxRisk"] = round(float(risk.max()), 2) if risk is not None else None
    # Net profit for each calendar year: {"2021": 123.45, ...}
    years = trades["entry_time"].dt.year.astype(str)
    out["byYear"] = {y: round(float(v), 2) for y, v in trades.groupby(years)["profit"].sum().items()}
    out.update(account_check(trades))
    out["costCheckNet"] = cost_check(trades)
    return out


SMALL_ACCOUNTS = (1000, 2500, 5000)   # starting balances for the small-account check
WIPED_OUT_BELOW = 100                 # below this balance the account is treated as wiped out
COST_CHECK_PER_SIDE = 0.95            # commission per side for the cost check (vs 0.62 now)


def account_check(trades):
    """Replays the same trades (same size) from small starting balances.
    Each gets one line of text: where it ended and its lowest point, or the
    day it was wiped out (balance under WIPED_OUT_BELOW; trading stops there)."""
    out = {}
    for start in SMALL_ACCOUNTS:
        bal, low, wiped = float(start), float(start), None
        for when, p in zip(trades["entry_time"], trades["profit"]):
            bal += p
            low = min(low, bal)
            if bal < WIPED_OUT_BELOW:
                wiped = when.strftime("%Y-%m-%d")
                break
        out[f"acct{start}"] = (f"WIPED OUT {wiped}" if wiped else
                               f"ends {money_text(bal)} (low {money_text(low)})")
        out[f"acct{start}Ok"] = wiped is None
    return out


def cost_check(trades):
    """Net profit if commission were COST_CHECK_PER_SIDE per side. Only for
    results that record commission and contracts (EMA); None otherwise."""
    if not {"commission", "contracts"} <= set(trades.columns):
        return None
    extra = (COST_CHECK_PER_SIDE * 2 * trades["contracts"] - trades["commission"]).clip(lower=0)
    return round(float((trades["profit"] - extra).sum()), 2)


def read_skipped(folder, symbol):
    """How many signals were skipped and why, for one symbol's saved run
    (only EMA runs from Dec 11, 2026 on record this). None = not recorded."""
    try:
        with open(os.path.join(folder, f"ema_skipped_{symbol}.json")) as f:
            why = json.load(f)
        return {"total": int(sum(why.values())), "why": why}
    except (OSError, ValueError):
        return None


def profit_curve(trades, points=300):
    """Total profit so far after each trade, thinned to about `points`
    points so the chart stays quick: [[date, profit so far], ...]."""
    total = trades["profit"].cumsum()
    step = max(1, len(trades) // points)
    keep = list(range(0, len(trades), step))
    if keep[-1] != len(trades) - 1:
        keep.append(len(trades) - 1)              # always end on the final total
    return [[trades["entry_time"].iloc[i].strftime("%Y-%m-%d"), round(float(total.iloc[i]), 2)] for i in keep]


def act_compare(body):
    """Side-by-side numbers for the picked runs (one column per run and
    symbol), plus the settings that differ between them."""
    picks = body.get("runs")
    if not isinstance(picks, list) or not 2 <= len(picks) <= COMPARE_MAX:
        raise ValueError(f"Pick 2 to {COMPARE_MAX} runs to compare.")
    history_by_id = {(r.get("strategy", "sd"), run_id(r)): r for r in read_history()}
    columns, settings_by_run = [], []
    for p in picks:
        key, rid = str(p.get("strategy", "")), str(p.get("id", ""))
        entry = history_by_id.get((key, rid))
        if entry is None or key not in STRATEGIES:
            raise ValueError("One of those runs is not in History anymore.")
        st = get_strategy({"strategy": key})
        folder = os.path.join(ARCHIVE_DIR, key, rid)
        if not (os.path.isdir(folder) and os.listdir(folder)):
            raise ValueError(f"The run from {entry['when']} has no saved trades, so it cannot be compared.")
        trades = load_trades(st, folder)
        if trades.empty:
            raise ValueError(f"The run from {entry['when']} took no trades.")
        # Use the starting balance that run used (today's setting if it was not logged).
        start = float((entry.get("settings") or {}).get("STARTING_CAPITAL") or starting_capital(st))
        name = entry.get("variation") or entry.get("note") or entry["when"]
        settings_by_run.append((name + " (" + entry["when"] + ")", key, entry.get("settings") or {}))
        for sym, part in trades.groupby("symbol", sort=True):
            columns.append({"strategy": key, "id": rid, "strategyName": st["name"], "when": entry["when"],
                            "window": window_label(entry),
                            "note": entry.get("note", ""), "variation": entry.get("variation", ""),
                            "symbol": sym, "stats": dict(compare_stats(part.reset_index(drop=True), start),
                                                         skipped=read_skipped(folder, sym))})

    # A short, unique name for each column: the variation (or note), then the
    # run time if two runs share it, then the symbol if one run has several.
    for c in columns:
        c["label"] = c["variation"] or c["note"] or c["when"]
    for extra in (lambda c: c["when"], lambda c: c["symbol"]):
        seen = [c["label"] for c in columns]
        for c in columns:
            if seen.count(c["label"]) > 1:
                c["label"] += " (" + extra(c) + ")"

    # Settings that are not the same in every picked run ("-" = that run did not have it).
    names = []
    for _, _, s in settings_by_run:
        names += [k for k in s if k not in names]
    differ = []
    for k in names:
        values = [s.get(k, "-") for _, _, s in settings_by_run]
        if any(v != values[0] for v in values):
            differ.append({"name": k, "values": values})
    return {"columns": columns, "runLabels": [n for n, _, _ in settings_by_run], "settingsDiffer": differ,
            "mixedStrategies": len({k for _, k, _ in settings_by_run}) > 1,
            # True when every run took trades in the same test dates (fair comparison).
            "sameWindow": len({c["window"] for c in columns}) == 1}


# ==================== Comparison package (for the mentor) ====================

# The numbers in a comparison: label, stats name, how to show it, and
# whether higher ("high") or lower ("low") is better. Matches the Compare tab.
COMPARE_ROWS = [
    ("Net profit after costs", "net", "money", "high"),
    ("Total return (% of start)", "returnPct", "pct", "high"),
    ("Profit before costs", "gross", "money", "high"),
    ("Commissions + slippage", "costs", "money", "low"),
    ("Win rate", "winRate", "pct", "high"),
    ("Profit factor", "profitFactor", "num", "high"),
    ("Max drawdown", "drawdown", "money", "low"),
    ("Max drawdown (% of start)", "drawdownPct", "pct", "low"),
    ("Average win", "avgWin", "money", "high"),
    ("Average loss", "avgLoss", "money", "low"),
    ("Avg win / avg loss", "winLossRatio", "num", "high"),
    ("Average R per trade", "avgR", "num", "high"),
    ("Trades", "trades", "int", None),
    # One-item rows are section headings.
    ("Longs vs shorts",),
    ("Longs: net profit", "longNet", "money", "high"),
    ("Longs: trades", "longTrades", "int", None),
    ("Longs: profit factor", "longPF", "num", "high"),
    ("Shorts: net profit", "shortNet", "money", "high"),
    ("Shorts: trades", "shortTrades", "int", None),
    ("Shorts: profit factor", "shortPF", "num", "high"),
    ("Risk",),
    ("Largest single loss", "largestLoss", "money", "high"),
    ("Longest losing streak (trades)", "losingStreak", "int", "low"),
    ("Typical stop distance (points)", "typicalStop", "num", None),
    ("Typical risk per trade", "typicalRisk", "money", None),
    ("Largest risk on one trade", "maxRisk", "money", "low"),
    ("Accounts and costs (same trades, same size, wiped out = under $100)",),
    ("Starting with $1,000", "acct1000", "text", None),
    ("Starting with $2,500", "acct2500", "text", None),
    ("Starting with $5,000", "acct5000", "text", None),
    ("Net at $0.95 commission per side", "costCheckNet", "money", "high"),
]

# Dollar rows: not marked "best" when the runs are from different strategies.
DOLLAR_KEYS = {"net", "gross", "costs", "drawdown", "drawdownPct", "avgWin", "avgLoss", "longNet", "shortNet",
               "largestLoss", "typicalRisk", "maxRisk", "costCheckNet"}


def compare_rows_for(cols):
    """COMPARE_ROWS for these columns, plus signals skipped (when recorded)
    and one net-profit row per year. Year values are added to each stats."""
    rows = list(COMPARE_ROWS)
    if any(c["stats"].get("skipped") for c in cols):
        at = [r[1] if len(r) > 1 else None for r in rows].index("trades") + 1
        rows.insert(at, ("Signals skipped", "skippedTotal", "int", None))
        for c in cols:
            c["stats"]["skippedTotal"] = c["stats"]["skipped"]["total"] if c["stats"].get("skipped") else None
    years = sorted({y for c in cols for y in (c["stats"].get("byYear") or {})})
    if years:
        rows.append(("Year by year (net profit after costs)",))
        for y in years:
            for c in cols:
                c["stats"]["year" + y] = (c["stats"].get("byYear") or {}).get(y)
            rows.append((y, "year" + y, "money", "high"))
    # Same years as return %: profit / balance at the start of that year.
    pyears = sorted({y for c in cols for y in (c["stats"].get("byYearPct") or {})})
    if pyears:
        rows.append(("Year by year (return % of balance at start of year)",))
        for y in pyears:
            for c in cols:
                c["stats"]["yearPct" + y] = (c["stats"].get("byYearPct") or {}).get(y)
            rows.append((y + " %", "yearPct" + y, "pct", "high"))
    return rows


COMPARE_CHART_TRADES = 6     # same-date trades charted in a comparison package


def spread_pick(pool, k):
    """k items evenly spaced through pool (already in date order), so the
    picks land across the whole test instead of bunching together."""
    if k <= 0 or not pool:
        return []
    if len(pool) <= k:
        return list(pool)
    return [pool[int((j + 0.5) * len(pool) / k)] for j in range(k)]


def outcome_text(row):
    """How one trade ended, in a few words: 'trailing hit, +0.80R, $45.10'."""
    how = row.get("exit_reason") if isinstance(row.get("exit_reason"), str) else ("won" if row["profit"] > 0 else "lost")
    return f"{how}, {row['r_multiple']:+.2f}R, {money_text(row['profit'])}"


def act_compare_trades(body):
    """Picks the trades to chart in a comparison package, ON THE SAME DATES
    in every run so the charts can be compared:
      - Same strategy: trades that EVERY run entered at the same time
        (same entry), preferring ones where the runs ended differently,
        spread across the test.
      - Different strategies (entries differ): the same DAYS, using each
        run's first trade that day.
    Returns {"kind", "groups": [{"title", "why", "trades": [...one per run]}]}."""
    d = act_compare(body)                 # also checks the picks
    picks = body["runs"]
    tables = []
    for p in picks:
        st = get_strategy({"strategy": p["strategy"]})
        tr = load_trades(st, os.path.join(ARCHIVE_DIR, st["key"], str(p["id"])))
        tr["key"] = [trade_key(s, e) for s, e in zip(tr["symbol"], tr["entry_time"])]
        tr["day"] = tr["entry_time"].dt.strftime("%Y-%m-%d")
        tables.append((p, tr))

    def item(i, row):
        """One run's trade in a group."""
        p = tables[i][0]
        return {"strategy": p["strategy"], "run": str(p["id"]), "key": row["key"],
                "label": f"{i + 1}. {d['runLabels'][i]}", "outcome": outcome_text(row),
                # Entry and exit clock times, so the page can give every chart the same time span.
                "entry": row["entry_time"].strftime("%H:%M"), "exit": row["exit_time"].strftime("%H:%M")}

    groups = []
    common = set.intersection(*[set(tr["key"]) for _, tr in tables]) if not d["mixedStrategies"] else set()
    if common:
        kind = "same entry"
        by_key = [tr.set_index("key") for _, tr in tables]
        differ, same = [], []
        for k in sorted(common, key=lambda k: k[-16:]):          # date order (key ends in date and time)
            rows = [bk.loc[k] for bk in by_key]
            ends = {r.get("exit_reason", "") for r in rows}
            rs = [float(r["r_multiple"]) for r in rows]
            (differ if len(ends) > 1 or max(rs) - min(rs) > 0.25 else same).append(k)
        chosen = spread_pick(differ, COMPARE_CHART_TRADES)
        chosen += spread_pick(same, COMPARE_CHART_TRADES - len(chosen))
        for k in sorted(chosen, key=lambda k: k[-16:]):
            rows = [bk.loc[k].to_dict() | {"key": k} for bk in by_key]
            ended_differently = k in differ
            groups.append({"title": f"Same entry: {k}",
                           "why": ("Every run took this exact trade, and they ended differently." if ended_differently
                                   else "Every run took this exact trade, and they ended the same way."),
                           "trades": [item(i, r) for i, r in enumerate(rows)]})
    else:
        kind = "same day"
        days = sorted(set.intersection(*[set(tr["day"]) for _, tr in tables]))
        for day in spread_pick(days, COMPARE_CHART_TRADES):
            rows = [tr[tr["day"] == day].iloc[0].to_dict() for _, tr in tables]
            groups.append({"title": f"Same day: {day}",
                           "why": "These runs do not take the same entries, so this shows each run's first trade on the same day.",
                           "trades": [item(i, r) for i, r in enumerate(rows)]})
    return {"kind": kind, "groups": groups}


def compare_value_text(v, how):
    """One number as text for the PDF and CSV."""
    if v is None:
        return "-"
    if how == "text":
        return str(v)
    if how == "money":
        return money_text(v)
    if how == "pct":
        return f"{v:.1f}%"
    if how == "int":
        return f"{int(v):,}"
    return f"{v:.2f}"


def compare_summary(d):
    """A few plain-English lines on who won what."""
    cols = d["columns"]
    lines = []
    if d["mixedStrategies"]:
        lines.append("These runs are from different strategies that trade different sizes (QQQ/SPY shares vs "
                     "MNQ contracts), so compare win rate, profit factor, avg win / avg loss and average R, not dollars.")
    picks = [("profitFactor", "high", "Best profit factor"), ("winRate", "high", "Highest win rate"),
             ("winLossRatio", "high", "Best avg win / avg loss")]
    if not d["mixedStrategies"]:
        picks = [("net", "high", "Best net result after costs"), ("drawdown", "low", "Smallest max drawdown")] + picks
    how = {r[1]: r[2] for r in COMPARE_ROWS if len(r) > 1}
    for key, better, words in picks:
        vals = [(c["stats"].get(key), c["label"]) for c in cols if c["stats"].get(key) is not None]
        if len(vals) < 2:
            continue
        best = max(vals) if better == "high" else min(vals)
        others = "; ".join(f"{label} {compare_value_text(v, how[key])}" for v, label in vals if label != best[1])
        lines.append(f"{words}: {best[1]} ({compare_value_text(best[0], how[key])}). Others: {others}.")
    if all(c["stats"]["net"] < 0 for c in cols):
        lines.append("None of these runs made money after costs.")
    return lines


def report_findings(d, picks, split):
    """The mentor-report summary for a comparison: one row of checks per
    column, plain-English findings, and a verdict.
    picks: the runs picked (to re-read their trades for pick-then-check).
    split: the pick-then-check date ("" = skip that check)."""
    cols = d["columns"]
    # Pick-then-check needs each run's trades, split at the date.
    for c in cols:
        c["split"] = None
    if split:
        by_run = {}
        for p in picks:
            st = get_strategy({"strategy": p["strategy"]})
            by_run[(p["strategy"], p["id"])] = load_trades(st, os.path.join(ARCHIVE_DIR, st["key"], str(p["id"])))
        for c in cols:
            t = by_run.get((c["strategy"], c["id"]))
            if t is not None and not t.empty:
                t = t[t["symbol"] == c["symbol"]]
                days = t["entry_time"].dt.strftime("%Y-%m-%d")
                if len(t) and days.min() <= split < days.max():       # the run covers both periods
                    c["split"] = split_stats(t.reset_index(drop=True), split)

    rows, notes = [], []
    for i, c in enumerate(cols, 1):
        st_ = c["stats"]
        years = st_.get("byYear") or {}
        up_years = sum(v > 0 for v in years.values())
        best_year = max(years, key=years.get) if years else None
        # "Relies on one year": take away its best year and it loses money.
        one_year = bool(best_year) and st_["net"] > 0 and st_["net"] - years[best_year] <= 0
        sp = c["split"]
        checks = {
            "Made money": st_["net"] > 0,
            "Held up": sp["heldUp"] if sp else None,
            "$5k start OK": st_.get("acct5000Ok"),
            "OK at $0.95": (st_["costCheckNet"] > 0) if st_.get("costCheckNet") is not None else None,
            "Not 1 year": (not one_year) if st_["net"] > 0 else None,
        }
        c["checks"] = checks
        word = lambda v: "-" if v is None else ("Yes" if v else "NO")
        rows.append([f"{i}. {c['label']}", money_text(st_["net"]),
                     (f"{money_text(sp['pick']['net'])} / {money_text(sp['check']['net'])}" if sp else "-"),
                     f"{up_years} of {len(years)}", *[word(v) for v in checks.values()]])
        # Findings worth saying out loud.
        # Only worth saying when the losing side lost a real amount ($500+).
        if st_.get("longNet") is not None and st_.get("shortNet") is not None and (st_["longNet"] > 0) != (st_["shortNet"] > 0) \
                and min(st_["longNet"], st_["shortNet"]) <= -500:
            good, bad = ("longs", "shorts") if st_["longNet"] > 0 else ("shorts", "longs")
            notes.append(f"{c['label']}: the {good} made {money_text(st_[good[:-1] + 'Net'])} but the {bad} lost "
                         f"{money_text(abs(st_[bad[:-1] + 'Net']))}.")
        if one_year:
            notes.append(f"{c['label']}: most of the profit came from {best_year} ({money_text(years[best_year])}); "
                         f"without that year it would be {money_text(st_['net'] - years[best_year])}.")
        if st_.get("acct1000Ok") is False and st_.get("acct5000Ok"):
            notes.append(f"{c['label']}: survives from $5,000 but a $1,000 account is wiped out ({st_['acct1000'][10:]}).")

    # Pick-then-check: was the pick-period winner still good afterwards?
    with_split = [c for c in cols if c["split"]]
    if len(with_split) >= 2:
        best = max(with_split, key=lambda c: c["split"]["pick"]["net"])
        notes.insert(0, f"Best before {split} was {best['label']} ({money_text(best['split']['pick']['net'])}). After "
                        f"{split} it made {money_text(best['split']['check']['net'])}, so it "
                        f"{'held up' if best['split']['heldUp'] else 'did NOT hold up'}.")

    # Verdict: a run passes when every check that applies is a yes.
    passed = [c for c in cols if all(v is not False for v in c["checks"].values()) and c["checks"]["Made money"]]
    if passed:
        verdict = ("Worth a closer look: " + ", ".join(c["label"] for c in passed) +
                   ". It passed every check below. Still a backtest on QQQ data standing in for MNQ, so confirm on more data before risking money.")
    else:
        verdict = "None of these passed every check below, so none is ready to trade. The table shows which checks each one failed."
    head = ["Run", "Net", f"Before / after {split}" if split else "Pick / check", "Years up",
            *list(cols[0]["checks"].keys())]
    return {"verdict": verdict, "passed": bool(passed), "head": head, "rows": rows, "notes": notes}


def report_page(pdf, f):
    """The mentor-report summary page: a verdict box, the checks table and findings."""
    pdf.add_page()
    heading(pdf, "Summary for review")
    # Verdict box: green when something passed every check, amber when not.
    fill = (234, 245, 236) if f["passed"] else (255, 244, 224)
    pdf.set_fill_color(*fill)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 6.5, pdf_text("Verdict: " + f["verdict"]), fill=True, padding=3, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    heading(pdf, "Checks", 13)
    body_text(pdf, "Made money = net after costs above $0. Held up = made money both before and after the split date "
                   "(pick-then-check). $5k start OK = the same trades replayed from $5,000 never fell under $100. "
                   "OK at $0.95 = net still above $0 at $0.95 commission per side. Not 1 year = the profit does not "
                   "vanish without the best year. \"-\" = does not apply.", 8.5, MUTED)
    pdf.ln(2)
    n = len(f["head"]) - 4
    simple_table(pdf, [f["head"], *f["rows"]], (70, 24, 44, 18, *[(251 - 156) / n] * n), 8.5)
    if f["notes"]:
        heading(pdf, "Worth knowing", 13)
        for line in f["notes"]:
            body_text(pdf, "- " + line, 10)
            pdf.ln(1)


def build_compare_pdf(path, d, chart_path, title, trade_groups=None, findings=None):
    """Writes the comparison report PDF (landscape, like the other packages)."""
    Report = make_report_class()
    pdf = Report(orientation="L", format="Letter")
    pdf.title_text = f"ZayaImari comparison  |  {title}  |  made {datetime.now():%b %d, %Y}"
    pdf.set_auto_page_break(True, margin=16)
    pdf.set_margins(14, 10, 14)
    cols = d["columns"]

    # ---- Page 1: what was compared and the summary ----
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 24)
    pdf.set_text_color(*INK)
    pdf.cell(0, 12, "Backtest comparison", new_x="LMARGIN", new_y="NEXT")
    body_text(pdf, title, 14, INK, bold=True)
    pdf.ln(3)

    heading(pdf, "Runs compared")
    rows = [["#", "Name", "Strategy", "Symbol", "Test dates", "Run on", "Why"]]
    for i, c in enumerate(cols, 1):
        why = c["note"] if c["note"] and c["note"] != c["label"] else "-"     # skip it when it is the name
        rows.append([str(i), c["label"], c["strategyName"], c["symbol"], c["window"], c["when"], why])
    simple_table(pdf, rows, (6, 56, 24, 12, 44, 26, 52), 9)
    if not d["sameWindow"]:
        body_text(pdf, "Warning: these runs did not use the same test dates, so the comparison is not exact.",
                  10, LOSS_RGB, bold=True)
        pdf.ln(2)

    if findings:
        report_page(pdf, findings)
        pdf.add_page()
    heading(pdf, "What the numbers say")
    for line in compare_summary(d):
        body_text(pdf, "- " + line, 10)
        pdf.ln(1)
    body_text(pdf, "Profit factor above 1.00 means it made money. R = the amount risked on a trade. "
                   "Dollar figures are after commissions and slippage unless marked before costs.", 9, MUTED)

    # ---- Page 2: the side-by-side table ----
    pdf.add_page()
    heading(pdf, "Side by side")
    body_text(pdf, "* = best value in that row." + (" Dollar rows are not marked because these runs are from "
                   "different strategies." if d["mixedStrategies"] else ""), 9, MUTED)
    pdf.ln(2)
    dollars = DOLLAR_KEYS | {k for k in cols[0]["stats"] if k.startswith("year")}
    header = ["", *[f"{i}. {c['label']}" for i, c in enumerate(cols, 1)]]
    widths = (46, *[200 / max(len(cols), 1)] * len(cols))
    font = 8.5 if len(cols) <= 4 else 7.5
    rows, more = [header], None
    main_rows = rows
    for row in compare_rows_for(cols):
        if len(row) == 1:                    # a section heading
            if more is None:
                # The main numbers end here: finish that table, then put the
                # extra sections (sides, risk, years) on their own page.
                rows.append(["Period", *[f"{c['stats']['first']} to {c['stats']['last']}" for c in cols]])
                rows.append(["How trades ended", *["\n".join(f"{k}: {v}" for k, v in c["stats"]["endings"].items())
                                                    or "-" for c in cols]])
                more = rows = [header]
            rows.append([row[0].split(" (")[0].upper(), *[""] * len(cols)])
            continue
        label, key, how, better = row
        vals = [c["stats"].get(key) for c in cols]
        real = [v for v in vals if v is not None]
        best = None
        # Mark the best only when there is a real winner (and not dollars across strategies).
        if better and len(real) >= 2 and not (d["mixedStrategies"] and key in dollars):
            best = max(real) if better == "high" else min(real)
            if all(v == best for v in real):
                best = None
        rows.append([label, *[compare_value_text(v, how) + (" *" if best is not None and v == best else "")
                              for v in vals]])
        if more is None:
            main_rows = rows
    simple_table(pdf, main_rows, widths, font)
    if more:
        pdf.add_page()
        heading(pdf, "Longs vs shorts, risk and year by year")
        body_text(pdf, "* = best value in that row. Accounts: the same trades at the same size replayed from a "
                       "smaller start; wiped out = the balance fell under $100. Year rows are net profit after "
                       "costs for trades in that year.", 9, MUTED)
        pdf.ln(2)
        simple_table(pdf, more, widths, font)

    # ---- Page 3: profit over time ----
    if chart_path:
        pdf.add_page()
        heading(pdf, "Profit over time (after costs)")
        body_text(pdf, "Each line is one run's total profit or loss, trade by trade. A steady line is easier "
                       "to trust than one that jumps around, even when both end in the same place.", 9.5, MUTED)
        pdf.ln(2)
        fit_image(pdf, chart_path, 150)

    # ---- Same-date trade charts: one page per trade (or day), each run side by side ----
    for g in trade_groups or []:
        pdf.add_page()
        heading(pdf, g["title"])
        body_text(pdf, g["why"], 9.5, MUTED)
        pdf.ln(2)
        n = len(g["trades"])
        per_row = 1 if n == 1 else 2 if n <= 4 else 3   # 5 or 6 runs fit 3 to a row
        gap = 6
        w = (pdf.w - pdf.l_margin - pdf.r_margin - gap * (per_row - 1)) / per_row
        y0 = pdf.get_y()
        row_h = 0
        for i, tr in enumerate(g["trades"]):
            col = i % per_row
            if col == 0 and i:
                y0 += row_h + 4                     # next row below the tallest chart in this row
                row_h = 0
            x = pdf.l_margin + col * (w + gap)
            pdf.set_xy(x, y0)
            pdf.set_font("Helvetica", "B", 9.5)
            pdf.set_text_color(*INK)
            label = pdf_text(tr["label"])
            # Shorten long names so they don't run into the next chart's title
            while len(label) > 4 and pdf.get_string_width(label) > w - 2:
                label = label[:-4] + "..."
            pdf.cell(w, 5, label, new_x="LEFT", new_y="NEXT")
            pdf.set_font("Helvetica", "", 8.5)
            pdf.set_text_color(*MUTED)
            pdf.cell(w, 4.5, pdf_text(tr["outcome"]), new_x="LEFT", new_y="NEXT")
            h = 9.5
            if tr.get("image"):
                from PIL import Image
                with Image.open(tr["image"]) as im:
                    w_px, h_px = im.size
                ih = w * h_px / w_px
                pdf.image(tr["image"], x=x, y=y0 + 10, w=w, h=ih)
                h += ih
            row_h = max(row_h, h)

    # ---- Last page: settings that differ ----
    pdf.add_page()
    heading(pdf, "What's different (settings)")
    if not d["settingsDiffer"]:
        body_text(pdf, "Every setting was the same, so any difference comes from the data or the code.", 10)
    else:
        body_text(pdf, "Only settings that are not the same in every run are listed. \"-\" = that run did not have the setting.", 9.5, MUTED)
        pdf.ln(2)
        rows = [["Setting", *[f"{i}. {lbl}" for i, lbl in enumerate(d["runLabels"], 1)]]]
        rows += [[s["name"], *[str(v) for v in s["values"]]] for s in d["settingsDiffer"]]
        simple_table(pdf, rows, (40, *[60 / max(len(d["runLabels"]), 1) * 3] * len(d["runLabels"])), 9)
    pdf.output(path)


def act_make_compare_package(body):
    """Builds a comparison package from the runs picked on the Compare tab:
    mentor-packages/Comparisons/<date> <name>/ with <date> <name>.pdf,
    images/, data/, and <date> <name>.zip (to send) in the same folder."""
    global last_package
    try:
        import fpdf  # noqa: F401  (only checking it is installed)
    except ImportError:
        raise ValueError("The PDF add-on is not installed on this Mac yet. In Terminal type: zaya  then  uv sync  "
                         "then quit and reopen Zaya.")
    d = act_compare(body)       # same numbers as the Compare tab (also checks the picks)

    # A fresh "<date> <name>" folder; " 2", " 3"... if the name is used today.
    title = package_name(body.get("name"))
    cmp_dir = os.path.join(PACKAGES_DIR, "Comparisons")
    os.makedirs(cmp_dir, exist_ok=True)
    base = f"{datetime.now():%Y-%m-%d} {title}"
    name, n = base, 2
    while os.path.exists(os.path.join(cmp_dir, name)):
        name, n = f"{base} {n}", n + 1
    folder = os.path.join(cmp_dir, name)
    img_dir, data_dir = os.path.join(folder, "images"), os.path.join(folder, "data")
    os.makedirs(img_dir)
    os.makedirs(data_dir)

    # 1. The profit-over-time chart drawn on the page.
    chart_path = None
    if body.get("chart"):
        chart_path = os.path.join(img_dir, "profit-over-time.png")
        save_png(body["chart"], chart_path)

    # 1b. Same-date trade charts drawn on the page. The groups are worked out
    #     again here, so only pictures for those exact trades are accepted.
    trade_groups = []
    images = body.get("tradeCharts") or []
    if images:
        picked = act_compare_trades(body)["groups"]
        for gi, g in enumerate(picked):
            for ri, tr in enumerate(g["trades"]):
                img = next((x.get("image") for x in images if x.get("group") == gi and x.get("run") == ri), None)
                if img:
                    path = os.path.join(img_dir, f"trade-{gi + 1:02d}-run-{ri + 1}.png")
                    save_png(img, path)
                    tr["image"] = path
        trade_groups = picked

    # 2. Data: the side-by-side table, the settings that differ, and every run's trades.
    cols = d["columns"]
    numbered = [r for r in compare_rows_for(cols) if len(r) > 1]       # skip section headings
    table = pd.DataFrame({f"{i}. {c['label']}": [compare_value_text(c["stats"].get(key), how)
                                                 for _, key, how, _ in numbered]
                          for i, c in enumerate(cols, 1)}, index=[label for label, _, _, _ in numbered])
    table.to_csv(os.path.join(data_dir, "comparison.csv"), index_label="Number")
    diff = pd.DataFrame([[s["name"], *s["values"]] for s in d["settingsDiffer"]],
                        columns=["Setting", *[f"{i}. {lbl}" for i, lbl in enumerate(d["runLabels"], 1)]])
    diff.to_csv(os.path.join(data_dir, "settings-differences.csv"), index=False)
    for i, p in enumerate(body["runs"], 1):
        st = get_strategy({"strategy": p["strategy"]})
        trades = load_trades(st, os.path.join(ARCHIVE_DIR, st["key"], str(p["id"])))
        safe = re.sub(r"[^A-Za-z0-9]+", "-", d["runLabels"][i - 1]).strip("-").lower()[:50]
        trades.to_csv(os.path.join(data_dir, f"run-{i}-{safe}-trades.csv"), index=False)

    # 3. The PDF, named like the package so it is easy to find on an iPad.
    pdf_path = os.path.join(folder, name + ".pdf")
    # Mentor report: a summary page with a verdict and checks, after the run list.
    findings = None
    if body.get("report"):
        findings = report_findings(d, body["runs"], check_split(body, {"start": "", "end": ""}) if body.get("split") else "")
    build_compare_pdf(pdf_path, d, chart_path, name, trade_groups, findings)

    # 4. Zip it (built next to the folder, then moved inside, like the other packages).
    built = shutil.make_archive(folder, "zip", cmp_dir, name)
    zip_path = os.path.join(folder, name + ".zip")
    shutil.move(built, zip_path)
    last_package = {"zip": zip_path, "pdf": pdf_path}
    index = read_json(PACKAGE_INDEX, [])
    index.append({"strategy": "compare", "run": None, "runs": body["runs"], "name": name,
                  "zip": os.path.relpath(zip_path, PACKAGES_DIR), "pdf": os.path.relpath(pdf_path, PACKAGES_DIR),
                  "made": datetime.now().strftime("%Y-%m-%d %H:%M")})
    write_json(PACKAGE_INDEX, index)
    size_mb = os.path.getsize(zip_path) / 1_000_000
    where = f"mentor-packages/Comparisons/{name}/{name}.zip"
    return {"message": f"Comparison package ready: {where} ({size_mb:.1f} MB).", "name": name, "where": where}


# ==================== Written analysis ("What the results say") ====================

# Plain words for the EMA test's exit reasons.
ENDING_WORDS = {
    "initial stop hit": "hit the starting stop",
    "breakeven hit": "were stopped at entry after reaching +1R",
    "locked +1R hit": "were stopped at the locked +1R",
    "trailing hit": "hit the trailing stop",            # when the trail starts depends on the run's settings
    "end of day (2:55 PM close)": "were closed at 2:55 PM",
    "end of day (market closed early)": "were closed early on a short market day",
}


def ending_words(reason):
    """Plain words for one exit reason. Profit-target reasons carry their
    own R level (for example "profit target (+2R) hit")."""
    if reason.startswith("profit target"):
        return "closed at the " + reason.replace(" hit", "")
    return ENDING_WORDS.get(reason, reason)


def hour_label(hour):
    """13 -> '1 PM'."""
    return f"{(hour - 1) % 12 + 1} {'AM' if hour < 12 else 'PM'}"


def headline_numbers(res):
    """The few numbers per symbol kept in the run history."""
    return {sym: {k: s[k] for k in ("trades", "winRate", "avgR", "profitFactor", "returnPct", "drawdown")}
            for sym, s in res["symbols"].items()}


def analyze(st, res, prev_run, changed):
    """Writes a short plain-English analysis of one strategy's results.
    Every finding is a fixed check worked out from the numbers (no guessing).
    prev_run = the run to compare with (or None), changed = settings changed
    since that run.
    Returns {"verdict": {tone, headline, sub}, "findings": [...]}, where each
    finding is {kind, tone, headline, title, text}:
      tone     - "bad" (a problem), "watch", "good" or "info"
      headline - a few punchy words for the top-3 cards
      title    - a plain label, text - the full sentence(s)
    The page shows the verdict as a banner and the 3 most important findings."""
    trades = load_trades(st)
    if trades.empty:
        return {"verdict": None, "findings": []}
    out = []

    def add(kind, tone, headline, title, text):
        out.append({"kind": kind, "tone": tone, "headline": headline, "title": title, "text": text})

    syms = res["symbols"]
    scope = "" if len(syms) == 1 else " (all symbols together)"
    n = len(trades)
    wins, losses = trades[trades["profit"] > 0], trades[trades["profit"] < 0]

    # ---- The verdict banner: all trades together ----
    total = trades["profit"].sum()
    gross_win, gross_loss = wins["profit"].sum(), -losses["profit"].sum()
    pf = gross_win / gross_loss if gross_loss > 0 else None
    if pf is None:
        tone, headline = "watch", "Never lost a trade: too good to be true"
    elif pf < 0.9:
        tone, headline = "bad", "Losing money: no edge"
    elif pf < 1.1:
        tone, headline = "watch", "Roughly break-even: no real edge yet"
    elif pf < 1.5:
        tone, headline = "good", "Small edge: worth a closer look"
    else:
        tone, headline = "watch", "Strong edge: double-check it before trusting it"
    if len(syms) == 1:
        s = next(iter(syms.values()))
        sub = (f"{money_text(s['profit'])} over {s['trades']:,} trades ({s['returnPct']:+.1f}%), "
               f"profit factor {'n/a' if pf is None else f'{pf:.2f}'}")
    else:
        def pf_text(v):
            """Profit factor as text ('n/a' if there were no losses)."""
            return "n/a" if v is None else f"{v:.2f}"
        sub = "  |  ".join(f"{sym} {money_text(s['profit'])} (profit factor {pf_text(s['profitFactor'])})"
                           for sym, s in syms.items())
    if n < 30:
        tone, sub = "watch", sub + f". Only {n} trades: too few to trust either way"
    verdict = {"tone": tone, "headline": headline, "sub": sub, "change": ""}

    # Results per symbol, only when there is more than one (else the banner says it).
    if len(syms) > 1:
        for sym, s in syms.items():
            spf = s["profitFactor"]
            add("money" if s["profit"] >= 0 else "loss", "info",
                f"{sym}: {money_text(s['profit'])}", f"{sym} results",
                f"{money_text(s['profit'])} over {s['trades']} trades ({s['returnPct']:+.1f}%), "
                f"profit factor {'n/a' if spf is None else f'{spf:.2f}'}.")

    # ---- Win rate compared with the win rate it needs to break even ----
    if len(wins) and len(losses):
        avg_win, avg_loss = wins["profit"].mean(), -losses["profit"].mean()
        need = avg_loss / (avg_win + avg_loss) * 100
        have = len(wins) / n * 100
        gap = have - need
        if gap > 5:
            tone, head = "good", "Wins often enough to profit"
        elif gap > 0:
            tone, head = "watch", "Barely wins often enough"
        elif gap > -5:
            tone, head = "watch", "Just short of the win rate it needs"
        else:
            tone, head = "bad", "Doesn't win often enough"
        add("winrate", tone, head, "Win rate vs what it needs",
            f"Wins {have:.0f}% of trades and needs about {need:.0f}% to break even "
            f"(average win {money_text(avg_win)}, average loss {money_text(avg_loss)}){scope}.")

    # ---- Trading costs (only results that record them) ----
    if {"commission", "slippage_cost", "gross_profit"} <= set(trades.columns):
        gross = trades["gross_profit"].sum()
        costs = trades["commission"].sum() + trades["slippage_cost"].sum()
        if gross > 0 and total < 0:
            tone, head = "bad", "Costs flipped it to a loss"
            text = (f"Made {money_text(gross)} before costs. {money_text(costs)} in commissions and slippage "
                    f"(about {money_text(costs / n)} a trade) turned it into {money_text(total)}.")
        elif gross > 0:
            share = costs / gross * 100
            tone, head = ("watch", "Costs eat most of the profit") if share > 50 else ("good", "Costs are manageable")
            text = f"Costs ({money_text(costs)}, about {money_text(costs / n)} a trade) took {share:.0f}% of the {money_text(gross)} made before costs."
        else:
            tone, head = "bad", "Losing even before costs"
            text = f"Lost {money_text(gross)} before costs. Costs ({money_text(costs)}) made it worse, but they are not the main problem."
        add("costs", tone, head, "Trading costs", text)

    # ---- How trades ended ----
    if "exit_reason" in trades:
        shares = trades["exit_reason"].value_counts(normalize=True)
        stop = shares.get("initial stop hit", 0)
        eod = shares.get("end of day (2:55 PM close)", 0)
        text = "; ".join(f"{v * 100:.0f}% {ending_words(k)}" for k, v in shares.head(3).items()) + "."
        if stop >= 0.5:
            tone, head = "bad", "Most trades hit the starting stop"
        elif eod >= 0.2:
            tone, head = "watch", "Many trades just run out of time"
            text += f" {eod * 100:.0f}% never reached their stop or a profit step before 2:55 PM."
        else:
            tone, head = "info", "How trades ended"
        add("exits", tone, head, "How trades ended", text)
    else:
        stopped = (trades["r_multiple"] <= -0.9).mean() * 100
        both = (trades["r_multiple"] >= 1.2).mean() * 100
        first = (trades["hit_target_1"] & (trades["r_multiple"] > 0.05) & (trades["r_multiple"] < 1.2)).mean() * 100
        tone, head = ("bad", "Most trades hit the full stop") if stopped >= 50 else ("info", "How trades ended")
        add("exits", tone, head, "How trades ended",
            f"{stopped:.0f}% hit the stop for a full loss, {first:.0f}% hit only the first target, "
            f"and {both:.0f}% hit both targets{scope}.")

    # ---- Buys vs sells ----
    sides = trades.groupby("side")["profit"].agg(["count", "sum"])
    if len(sides) == 2:
        lo, sh = sides.loc["long"], sides.loc["short"]
        if lo["sum"] > 0 and sh["sum"] > 0:
            tone, head = "good", "Both buys and sells made money"
        elif lo["sum"] <= 0 and sh["sum"] <= 0:
            tone, head = "bad", "Both buys and sells lost"
        else:
            tone, head = "watch", f"Only {'buys' if lo['sum'] > sh['sum'] else 'sells'} made money"
        add("sides", tone, head, "Buys vs sells",
            f"Buys {money_text(lo['sum'])} over {int(lo['count']):,} trades. "
            f"Sells {money_text(sh['sum'])} over {int(sh['count']):,} trades{scope}.")

    # ---- Time of day ----
    hours = trades.groupby(trades["entry_time"].dt.hour)["profit"].agg(["count", "sum"])
    busy = hours[hours["count"] >= max(10, n * 0.05)]
    empty = [h for h, v in res["byHour"].items() if v["trades"] == 0]
    if len(busy) >= 2:
        best, worst = busy["sum"].idxmax(), busy["sum"].idxmin()
        best_word = "Best" if busy.loc[best, "sum"] > 0 else "Least bad"
        text = (f"{best_word} hour to start a trade: {hour_label(best)} ({money_text(busy.loc[best, 'sum'])}). "
                f"Worst: {hour_label(worst)} ({money_text(busy.loc[worst, 'sum'])}).")
        if empty:
            text += f" No trades at {', '.join(empty)}, even though the trading window allows it."
            add("hours", "watch", f"No trades at {', '.join(empty)}", "Time of day", text)
        else:
            add("hours", "info", f"Best {hour_label(best)}, worst {hour_label(worst)}", "Time of day", text)

    # ---- Stop distance (only results that record it) ----
    if "stop_points" in trades:
        med, big = trades["stop_points"].median(), trades["stop_points"].max()
        wide = int((trades["stop_points"] > 3 * med).sum())
        cap = next((x["value"] for x in read_settings(st) if x["name"] == "MAX_STOP_POINTS"), 0) or 0
        if wide:
            advice = (f"MAX_STOP_POINTS is already {cap:g}, so nothing bigger than that was taken." if cap
                      else "A max stop distance (MAX_STOP_POINTS) would skip those.")
            add("stops", "watch" if cap else "bad", "Some stops are huge", "Stop distance",
                f"Typical stop {med:.1f} points, but {wide} trades were over {3 * med:.0f} points "
                f"(biggest {big:,.0f}). " + advice)
        else:
            add("stops", "good", "Stop sizes look steady", "Stop distance",
                f"Typical stop {med:.1f} points, biggest {big:,.1f}.")

    # ---- Rough patches ----
    dd = max(s["drawdown"] for s in syms.values())
    streak = max(s["longestLosing"] for s in syms.values())
    tone, head = (("bad", "Deep drop from the high point") if dd >= 30 else
                  ("watch", "Noticeable drop from the high point") if dd >= 15 else
                  ("good", "Drops stay small"))
    add("drawdown", tone, head, "Rough patches",
        f"Worst drop {dd}% of the account. Longest losing streak {streak} trades in a row. "
        "Could you sit through that live?")

    # ---- Year by year ----
    years = trades.groupby(trades["entry_time"].dt.year)["profit"].sum()
    if len(years) >= 2:
        good = int((years > 0).sum())
        share = good / len(years)
        tone, head = (("good", "Made money most years") if share >= 0.7 else
                      ("watch", "Up and down year to year") if share >= 0.4 else
                      ("bad", "Lost money most years"))
        add("years", tone, head, "Year by year",
            f"Made money in {good} of {len(years)} years. Best {years.idxmax()} ({money_text(years.max())}), "
            f"worst {years.idxmin()} ({money_text(years.min())}).")

    # ---- Compared with the run before (also a short line in the banner) ----
    if prev_run:
        before, now = prev_run.get("results", {}), headline_numbers(res)
        lines, short = [], []
        for sym in now:
            if sym not in before:
                continue
            a, b = before[sym], now[sym]
            fmt = lambda v: "n/a" if v is None else f"{v:.2f}"
            lines.append(f"{sym}: win rate {a['winRate']}% -> {b['winRate']}%, profit factor "
                         f"{fmt(a['profitFactor'])} -> {fmt(b['profitFactor'])}, return {a['returnPct']:+.1f}% -> "
                         f"{b['returnPct']:+.1f}%, trades {a['trades']} -> {b['trades']}.")
            short.append((f"{sym} " if len(now) > 1 else "") + f"profit factor {fmt(a['profitFactor'])} -> {fmt(b['profitFactor'])}")
        if lines:
            what = ("Settings changed: " + "; ".join(f"{k} {v[0]} -> {v[1]}" for k, v in changed.items()) + "."
                    if changed else "No settings changed.")
            add("compare", "info", "Since the last run", f"Compared with the run on {prev_run['when']}",
                " ".join(lines) + " " + what)
            same = all(before.get(sym) == now[sym] for sym in now)
            verdict["change"] = "Since last run: same results" if same else "Since last run: " + ", ".join(short)

    # ---- Always last: the overfitting reminder ----
    add("note", "info", "Before you change anything", "Before you change anything",
        "These are past results. Check what stands out with your mentor first, and change one setting at a "
        "time. Tuning settings until the past looks good is overfitting, and it rarely holds up live.")
    return {"verdict": verdict, "findings": out}


def current_analysis(st, res):
    """The analysis for the results on screen. If the newest logged run IS
    these results, compare with the run before it; otherwise compare with
    the newest logged run."""
    runs = [r for r in read_history() if r.get("strategy", "sd") == st["key"]]
    if runs and runs[-1].get("results") == headline_numbers(res):
        return analyze(st, res, runs[-2] if len(runs) > 1 else None, runs[-1].get("changed") or {})
    prev = runs[-1] if runs else None
    changed = {}
    if prev:
        snap = settings_snapshot(st)
        changed = {k: [prev["settings"].get(k), v] for k, v in snap.items() if prev["settings"].get(k) != v}
    return analyze(st, res, prev, changed)


# ==================== Background jobs ====================

def start_job(title, steps, after=None, keep_going=False, cleanup=None, info=None, stoppable=False):
    """Runs a list of steps one after another in the background.
    steps: list of (label, [program, args...], folder) or
           (label, [program, args...], folder, extras) where extras may have
           "env" (extra environment values), "before" and "after" (functions
           called around that step; "after" only if the step worked).
    after: a function to call if every step worked.
    keep_going: carry on with the next step when one fails (batch runs).
    cleanup: a function that ALWAYS runs at the end, even after a failure.
    info: extra values shown on the page with the job (the batch's run list).
    stoppable: show a Stop button (backtests and checks; never git saves).
    A stopped step calls its "stopped" extra instead of "failed"."""
    global job
    with job_lock:
        if job and job["status"] == "running":
            raise ValueError("Something is already running. Wait for it to finish.")
        job = dict({"title": title, "status": "running", "log": "", "started": time.time(),
                    "stoppable": stoppable}, **(info or {}))

    def worker():
        global job, job_proc
        failed = False
        try:
            for step in steps:
                label, args, cwd = step[:3]
                extras = step[3] if len(step) > 3 else {}
                if job.get("stopRequested"):
                    break                         # Stop was pressed: skip the rest
                job["log"] += f"--- {label} ---\n"
                try:
                    if extras.get("before"):
                        extras["before"]()
                    p = job_proc = subprocess.Popen(args, cwd=cwd, env=dict(ENV, **extras.get("env", {})),
                                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                    for line in p.stdout:
                        job["log"] += line
                    ok = p.wait() == 0 and not job.get("stopRequested")
                    job_proc = None
                    if ok and extras.get("after"):
                        extras["after"]()
                except Exception as e:  # a problem in this step only
                    job["log"] += f"\nError: {e}\n"
                    ok = False
                if not ok and job.get("stopRequested"):
                    job["log"] += f"\nStopped by you during '{label}'. Its results were not saved.\n"
                    if extras.get("stopped"):
                        extras["stopped"]()
                    break
                if not ok:
                    job["log"] += f"\nStopped: '{label}' did not finish.\n"
                    failed = True
                    if extras.get("failed"):
                        extras["failed"]()
                    if not keep_going:
                        break
            if not failed and after and not job.get("stopRequested"):
                after()
        except Exception as e:  # show any surprise on the page instead of crashing
            job["log"] += f"\nError: {e}\n"
            failed = True
        finally:
            if cleanup:
                try:
                    cleanup()
                except Exception as e:
                    job["log"] += f"\nError while tidying up: {e}\n"
                    failed = True
            job["status"] = "stopped" if job.get("stopRequested") else "failed" if failed else "done"
            job["ended"] = time.time()

    threading.Thread(target=worker, daemon=True).start()
    return {"message": title + " started."}


# ==================== GitHub ====================

def git_info():
    """What changed since the last save, the last save, and whether
    any saves are still waiting to go up to GitHub."""
    info = {"changes": [], "lastMessage": "", "lastWhen": "", "waiting": None, "branch": "main"}
    try:
        info["branch"] = run(["git", "rev-parse", "--abbrev-ref", "HEAD"])
        status = run(["git", "status", "--porcelain"])
        # Each line is a 1-2 letter code then the file name, e.g. "M backtest/settings.py".
        info["changes"] = [line.strip().split(None, 1)[1] for line in status.split("\n") if line.strip()]
        out = run(["git", "log", "-1", "--format=%s%n%cr"]).split("\n")
        info["lastMessage"], info["lastWhen"] = out[0], (out[1] if len(out) > 1 else "")
        info["waiting"] = int(run(["git", "rev-list", "--count", f"origin/{info['branch']}..HEAD"]))
    except (ValueError, OSError):
        pass
    return info


# ==================== Mentor package (PDF + images + data, zipped) ====================

PACKAGES_DIR = os.path.join(PROJECT_DIR, "mentor-packages")   # gitignored
MAX_PACKAGE_STARS = 20               # starred trade charts per package (each one takes a moment)
PACKAGE_BODY_LIMIT = 40_000_000      # chart images are big, so this one action may send up to 40 MB
PNG_RE = re.compile(r"data:image/png;base64,([A-Za-z0-9+/=]+)")
IMAGE_NAME_RE = re.compile(r"[a-z0-9-]{1,40}")
last_package = {}                    # paths of the newest package, for the Open buttons
PACKAGE_INDEX = os.path.join(DASH_DIR, "packages.json")   # gitignored: every package made, and its run

# Brand colors for the PDF (same as the dashboard), as (red, green, blue).
INK = (17, 17, 17)
GOLD = (201, 162, 39)
MUTED = (107, 107, 107)
SOFT = (250, 248, 245)
WIN_RGB = (30, 123, 69)
LOSS_RGB = (179, 38, 30)


def save_png(data_url, path):
    """Checks that a chart image from the page really is a PNG, then saves it."""
    m = PNG_RE.fullmatch(str(data_url or ""))
    if not m:
        raise ValueError("A chart image was not a PNG picture.")
    with open(path, "wb") as f:
        f.write(base64.b64decode(m.group(1)))


def pdf_text(value):
    """The PDF's built-in font only knows basic Western letters, so any other
    character (curly quotes, emoji) becomes a plain one or a ?."""
    text = str(value).replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return text.replace("\u2013", "-").replace("\u2014", "-").encode("latin-1", "replace").decode("latin-1")


def money_text(n):
    """-1234.5 -> '-$1,234.50'."""
    return ("-" if n < 0 else "") + f"${abs(n):,.2f}"


SAMPLE_COUNT = 10    # sample trades picked for the mentor in every package

# How many of each kind of trade to pick, best mix for checking the rules.
# Each entry: (how many, why it was picked, test on one trade row).
SAMPLE_PLAN = {
    "ema": [
        (3, "a trade that hit the starting stop (a loss)", lambda t: t["reason"] == "initial stop hit"),
        (2, "a trade that hit the trailing stop", lambda t: t["reason"] == "trailing hit"),
        (2, "a winner closed at the profit target", lambda t: t["reason"].startswith("profit target")),
        (1, "a trade stopped at entry after reaching +1R", lambda t: t["reason"] == "breakeven hit"),
        (2, "a trade closed at 2:55 PM", lambda t: t["reason"].startswith("end of day")),
    ],
    "sd": [
        (4, "a trade that hit the stop (a full loss)", lambda t: t["r"] <= -0.9),
        (3, "a trade that hit only the first target", lambda t: t["hitT1"] and 0.05 < t["r"] < 1.2),
        (3, "a winner that hit both targets", lambda t: t["r"] >= 1.2),
    ],
}


def best_move(t):
    """' (best move +1.4R)' from the trade's own record, so each sample says
    how far price really went in our favor. Empty if not recorded."""
    return f" (best move {t['mfeR']:+.1f}R)" if t.get("mfeR") is not None else ""


def sample_trades(st, res):
    """Picks SAMPLE_COUNT trades for the mentor to check against the chart:
    a fixed mix of winners, losers and each way a trade can end, spread
    evenly across the whole test (no randomness, so the same results always
    give the same picks). Returns [{key, why}] in date order."""
    rows = res["trades"]                     # already in date order
    picked, used = [], set()

    def spread(pool, k):
        """k trades evenly spaced through pool: the middle of each equal slice,
        so picks land across the whole test instead of bunching at the ends."""
        if k <= 0 or not pool:
            return []
        if len(pool) <= k:
            return pool
        return [pool[int((j + 0.5) * len(pool) / k)] for j in range(k)]

    for k, why, test in SAMPLE_PLAN.get(st["key"], []):
        pool = [t for t in rows if t["key"] not in used and test(t)]
        for t in spread(pool, k):
            picked.append({"key": t["key"], "why": why + best_move(t)})
            used.add(t["key"])
    # Not enough of some kind: fill up with trades spread across the test.
    rest = [t for t in rows if t["key"] not in used]
    for t in spread(rest, SAMPLE_COUNT - len(picked)):
        picked.append({"key": t["key"], "why": "a trade from another part of the test" + best_move(t)})
    order = {t["key"]: i for i, t in enumerate(rows)}
    return sorted(picked[:SAMPLE_COUNT], key=lambda p: order[p["key"]])


def make_report_class():
    """The PDF layout: a thin header line and page numbers on every page.
    Made inside a function so the dashboard still starts if fpdf2 is missing."""
    from fpdf import FPDF

    class Report(FPDF):
        title_text = ""

        def header(self):
            self.set_font("Helvetica", "", 8)
            self.set_text_color(*MUTED)
            self.cell(0, 6, pdf_text(self.title_text), new_x="LMARGIN", new_y="NEXT")
            self.ln(2)

        def footer(self):
            self.set_y(-12)
            self.set_font("Helvetica", "", 8)
            self.set_text_color(*MUTED)
            self.cell(0, 6, f"Page {self.page_no()}  |  Past results do not guarantee future results.", align="C")

    return Report


def heading(pdf, text, size=16):
    """A section title in the brand ink color with a gold rule under it."""
    pdf.set_font("Helvetica", "B", size)
    pdf.set_text_color(*INK)
    pdf.cell(0, size * 0.55, pdf_text(text), new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*GOLD)
    pdf.set_line_width(0.6)
    pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.l_margin + 40, pdf.get_y() + 1)
    pdf.ln(4)


def body_text(pdf, text, size=10, color=INK, bold=False):
    """A wrapped paragraph."""
    pdf.set_font("Helvetica", "B" if bold else "", size)
    pdf.set_text_color(*color)
    pdf.multi_cell(0, size * 0.5, pdf_text(text), new_x="LMARGIN", new_y="NEXT")


def fit_image(pdf, path, max_h):
    """Places an image at the current spot, as wide as the page allows but
    no taller than max_h (mm), keeping its shape. Moves below it."""
    from PIL import Image
    with Image.open(path) as im:
        w_px, h_px = im.size
    max_w = pdf.w - pdf.l_margin - pdf.r_margin
    w = min(max_w, max_h * w_px / h_px)
    h = w * h_px / w_px
    pdf.image(path, x=pdf.l_margin + (max_w - w) / 2, y=pdf.get_y(), w=w, h=h)
    pdf.set_y(pdf.get_y() + h + 4)


def simple_table(pdf, rows, widths, font_size=9):
    """A table with a dark heading row. rows[0] is the heading."""
    from fpdf.fonts import FontFace
    pdf.set_font("Helvetica", "", font_size)
    pdf.set_text_color(*INK)
    head = FontFace(emphasis="BOLD", color=GOLD, fill_color=INK)
    with pdf.table(col_widths=widths, headings_style=head, line_height=font_size * 0.6,
                   cell_fill_color=SOFT, cell_fill_mode="ROWS", borders_layout="HORIZONTAL_LINES") as table:
        for row in rows:
            r = table.row()
            for cell in row:
                r.cell(pdf_text(cell))
    pdf.ln(4)


def trade_page(pdf, label, t, trade_images, why):
    """One PDF page for one trade: what happened, Sol's note, why it was
    picked (sample trades), and its candle chart."""
    pdf.add_page()
    won = t["profit"] > 0
    heading(pdf, f"{label}: {t['symbol']} {'buy (long)' if t['side'] == 'long' else 'sell (short)'}, {t['entry']} CT")
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*(WIN_RGB if won else LOSS_RGB))
    pdf.cell(0, 7, pdf_text(f"{'Made' if won else 'Lost'} {money_text(abs(t['profit']))} ({t['r']:+.2f} R)"),
             new_x="LMARGIN", new_y="NEXT")
    facts = f"Entry {t['entryPrice']:.2f}  |  Stop {t['stopPrice']:.2f}  |  Exit {t['exitPrice']:.2f} at {t['exit']}"
    if t.get("reason"):
        facts += f"  |  Ended: {t['reason']}"
    if t.get("mfeR") is not None:
        facts += f"  |  Best move: {t['mfeR']:+.2f} R"
    body_text(pdf, facts, 10)
    if why:
        body_text(pdf, "Picked as an example of " + why + ".", 10, MUTED)
    if t.get("note"):
        pdf.set_fill_color(248, 232, 238)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*INK)
        pdf.multi_cell(0, 6, pdf_text("Sol's note: " + t["note"]), fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    if t["key"] in trade_images:
        fit_image(pdf, trade_images[t["key"]], 145)


def build_pdf(path, st, res, last_run, starred, trade_images, chart_images, settings_list, analysis=None, samples=None,
              package_title=""):
    """Writes the mentor report PDF."""
    Report = make_report_class()
    pdf = Report(orientation="L", format="Letter")
    pdf.title_text = (f"ZayaImari backtest report  |  {package_title or st['name']}  |  {st['name']} ({st['detail']})"
                      f"  |  made {datetime.now():%b %d, %Y}")
    pdf.set_auto_page_break(True, margin=16)
    pdf.set_margins(14, 10, 14)

    # ---- Page 1: summary ----
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 26)
    pdf.set_text_color(*INK)
    pdf.cell(0, 13, pdf_text(f"Backtest report: {st['name']}"), new_x="LMARGIN", new_y="NEXT")
    if package_title:
        body_text(pdf, package_title, 15, INK, bold=True)
    body_text(pdf, f"{st['detail']}. Results last updated {res['lastRun']}.", 11, MUTED)
    pdf.ln(4)

    heading(pdf, "Headline numbers")
    is_ema = st["key"] == "ema"
    names = ["Symbol", "Dates", "Trades", "Win rate", "Avg per trade", "Profit factor", "Net profit", "Return", "Worst drop"]
    if is_ema:
        names += ["Avg win", "Avg loss", "Costs"]
    rows = [names]
    # Relative column widths, so dates and trade counts fit on one line.
    widths = (12, 34, 22, 13, 15, 14, 19, 13, 15) + ((16, 16, 16) if is_ema else ())
    for sym, s in res["symbols"].items():
        row = [sym, f"{s['first']} to {s['last']}", f"{s['trades']} ({s['wins']} won)", f"{s['winRate']}%",
               f"{s['avgR']:+.2f} R", "n/a" if s["profitFactor"] is None else f"{s['profitFactor']:.2f}",
               money_text(s["profit"]), f"{s['returnPct']:+.1f}%", f"{s['drawdown']}%"]
        if is_ema:
            row += [money_text(s["avgWin"]), money_text(-s["avgLoss"]), money_text(s["costs"] or 0)]
        rows.append(row)
    simple_table(pdf, rows, widths, 8)
    body_text(pdf, "Profit factor above 1.00 means it made money. R = the amount risked on a trade "
                   "(for example +2.00 R = made twice what was risked).", 9, MUTED)
    pdf.ln(4)

    if analysis and analysis.get("verdict"):
        heading(pdf, "What the results say")
        v = analysis["verdict"]
        body_text(pdf, v["headline"], 13, LOSS_RGB if v["tone"] == "bad" else WIN_RGB if v["tone"] == "good" else INK, bold=True)
        body_text(pdf, v["sub"] + (".  " + v["change"] if v["change"] else ""), 9.5, MUTED)
        pdf.ln(2)
        for a in analysis["findings"]:
            body_text(pdf, a["headline"], 10, INK, bold=True)
            body_text(pdf, a["text"], 9.5)
            pdf.ln(1.5)
        pdf.ln(2)

    heading(pdf, "This run")
    if last_run:
        body_text(pdf, f"Run on {last_run['when']}. Variation: {last_run.get('variation') or '(none)'}. "
                       f"Why: {last_run.get('note') or '(no note)'}", 10)
        changed = last_run.get("changed") or {}
        if changed:
            body_text(pdf, "Settings changed since the run before: " +
                      "; ".join(f"{k}: {v[0]} -> {v[1]}" for k, v in changed.items()), 10)
        elif not last_run.get("first"):
            body_text(pdf, "No settings changed since the run before.", 10)
    else:
        body_text(pdf, "This run was started outside the dashboard, so there is no run note.", 10)
    pdf.ln(2)
    body_text(pdf, f"Starred for your review: {len(starred)} trade(s), plus {len(samples or [])} sample trades picked "
                   "by the dashboard, each with its own chart page below. "
                   "The full settings list is on the last page. The data/ folder in the package has every trade "
                   "as a spreadsheet (CSV).", 10)

    # ---- Results charts ----
    money = [p for n, p in chart_images if n.startswith("money")]
    others = [p for n, p in chart_images if not n.startswith("money")]
    if money:
        pdf.add_page()
        heading(pdf, "Did the money grow?")
        body_text(pdf, "Money made or lost since the start. Above the dashed line = making money, below = losing.", 9, MUTED)
        pdf.ln(2)
        for p in money:
            fit_image(pdf, p, 150 / max(len(money), 1))
    if others:
        pdf.add_page()
        heading(pdf, "When trades won and how they ended")
        for p in others:
            fit_image(pdf, p, 78)

    # ---- One page per starred trade, then one per sample trade ----
    for i, t in enumerate(starred, 1):
        trade_page(pdf, f"Starred trade {i} of {len(starred)}", t, trade_images, None)
    if samples:
        pdf.add_page()
        heading(pdf, f"{len(samples)} sample trades, picked by the dashboard")
        body_text(pdf, "A fixed mix of winners, losers and each way a trade can end, spread across the whole test. "
                       "For each one: would you have taken this trade? Did the bot read the chart the way you would?", 10)
        pdf.ln(2)
        by_key = {t["key"]: t for t in res["trades"]}
        rows = [["#", "Trade (CT)", "Side", "Result", "Why it was picked"]]
        for i, smp in enumerate(samples, 1):
            t = by_key[smp["key"]]
            rows.append([str(i), t["entry"], t["side"], f"{money_text(t['profit'])} ({t['r']:+.2f} R)", smp["why"]])
        simple_table(pdf, rows, (6, 30, 12, 26, 90), 9)
        for i, smp in enumerate(samples, 1):
            trade_page(pdf, f"Sample trade {i} of {len(samples)}", by_key[smp["key"]], trade_images, smp["why"])

    # ---- Settings appendix ----
    pdf.add_page()
    heading(pdf, f"Settings used ({os.path.basename(st['settings'])})")
    rows = [["Setting", "Value", "What it does"]]
    for s in settings_list:
        value = "empty" if s["value"] is None else (", ".join(s["value"]) if isinstance(s["value"], list) else s["value"])
        rows.append([s["name"], str(value), s["help"]])
    simple_table(pdf, rows, (55, 30, 165), 8)

    pdf.output(path)


def package_name(raw):
    """Cleans the name typed for a package so it is a safe file name:
    letters, numbers, spaces, - _ and . only, at most 60 characters."""
    name = str(raw or "").replace("&", " and ")          # "S&D" reads "S and D", not "S D"
    name = re.sub(r"[^A-Za-z0-9 ._-]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .-_")[:60].strip()
    return name or "Mentor package"


def run_settings(st, entry):
    """A past run's settings in the same shape as read_settings(), using
    the help text from today's settings file."""
    now = {item["name"]: item for item in read_settings(st)}
    out = []
    for name, value in (entry.get("settings") or {}).items():
        base = now.get(name, {"name": name, "section": "", "help": ""})
        out.append(dict(base, value=value))
    return out


def act_make_package(body):
    """Builds a mentor package for the strategy on screen:
    mentor-packages/<strategy>/<date> <name>/ with <date> <name>.pdf,
    images/ and data/, plus <date> <name>.zip (to send) in the same folder."""
    global last_package
    st, run_dir, run_entry = run_context(body)
    try:
        import fpdf  # noqa: F401  (only checking it is installed)
    except ImportError:
        raise ValueError("The PDF add-on is not installed on this Mac yet. In Terminal type: zaya  then  uv sync  "
                         "then quit and reopen Zaya.")
    res = results(st, run_dir)
    if not res["trades"]:
        raise ValueError("No results yet. Run the backtest first.")
    # Which logged run this package is from (the latest results count as the
    # newest run when its numbers match).
    if run_entry is None:
        runs = strategy_runs(st)
        if runs and runs[-1].get("results") == headline_numbers(res):
            run_entry = runs[-1]

    # A fresh folder in the strategy's own folder, named "<date> <your name>".
    # The date comes first so packages sort in date order. If that name is
    # already used today, " 2", " 3"... is added so nothing is overwritten.
    title = package_name(body.get("name"))
    strat_dir = os.path.join(PACKAGES_DIR, st["folder"])
    os.makedirs(strat_dir, exist_ok=True)
    base = f"{datetime.now():%Y-%m-%d} {title}"
    name, n = base, 2
    while os.path.exists(os.path.join(strat_dir, name)) or os.path.exists(os.path.join(strat_dir, name + ".zip")):
        name, n = f"{base} {n}", n + 1
    folder = os.path.join(strat_dir, name)
    img_dir, data_dir = os.path.join(folder, "images"), os.path.join(folder, "data")
    os.makedirs(img_dir, exist_ok=True)
    os.makedirs(data_dir, exist_ok=True)

    # 1. Results chart images from the page.
    chart_images = []
    for img_name, data_url in (body.get("charts") or {}).items():
        if not IMAGE_NAME_RE.fullmatch(img_name):
            raise ValueError("Unexpected chart name.")
        path = os.path.join(img_dir, img_name + ".png")
        save_png(data_url, path)
        chart_images.append((img_name, path))

    # 2. Starred trades (capped) and their chart images.
    stars = read_json(st["stars"], {})
    starred = [t for t in res["trades"] if t["key"] in stars][:MAX_PACKAGE_STARS]
    samples = sample_trades(st, res)
    sample_keys = {smp["key"] for smp in samples}
    wanted = {t["key"] for t in starred} | sample_keys
    trade_images = {}
    for n, item in enumerate((body.get("trades") or [])[:MAX_PACKAGE_STARS + SAMPLE_COUNT], 1):
        key = str(item.get("key", ""))
        if key not in wanted or key in trade_images:
            continue
        kind = "starred" if key in stars else "sample"
        path = os.path.join(img_dir, f"{kind}-{n:02d}-" + re.sub(r"[^A-Za-z0-9]+", "-", key).strip("-").lower() + ".png")
        save_png(item.get("image"), path)
        trade_images[key] = path

    # 3. Data: every trade, the starred ones with notes, daily results, settings.
    trades = load_trades(st, run_dir)
    trades.to_csv(os.path.join(data_dir, "all-trades.csv"), index=False)
    keys = trades.apply(lambda r: trade_key(r["symbol"], r["entry_time"]), axis=1)
    star_keys = {t["key"] for t in starred}
    picked = trades[keys.isin(star_keys)].copy()
    picked.insert(0, "sol_note", keys[keys.isin(star_keys)].map(lambda k: stars.get(k, {}).get("note", "")))
    picked.to_csv(os.path.join(data_dir, "starred-trades.csv"), index=False)
    why = {smp["key"]: smp["why"] for smp in samples}
    sampled = trades[keys.isin(sample_keys)].copy()
    sampled.insert(0, "why_picked", keys[keys.isin(sample_keys)].map(why))
    sampled.to_csv(os.path.join(data_dir, "sample-trades.csv"), index=False)
    src = run_dir or RESULTS_DIR
    for f in os.listdir(src):
        if st["key"] == "ema" and f.startswith("ema_daily_") and f.endswith(".csv"):
            shutil.copy(os.path.join(src, f), os.path.join(data_dir, "daily-results.csv"))
    # The settings that run used. Saved as .txt so it opens on any phone or iPad.
    settings_list = run_settings(st, run_entry) if body.get("run") else read_settings(st)
    if body.get("run"):
        with open(os.path.join(data_dir, "settings-used.txt"), "w", encoding="utf-8") as f:
            f.write(f"# Settings used by the run on {run_entry['when']}\n")
            f.write(f"# Variation: {run_entry.get('variation') or '(none)'}\n")
            for item in settings_list:
                f.write(f"{item['name']} = {item['value']!r}\n")
    else:
        shutil.copy(st["settings"], os.path.join(data_dir, "settings-used.txt"))

    # 4. The PDF report: a past run uses the analysis saved with it.
    analysis = run_entry.get("analysis") if body.get("run") else current_analysis(st, res)
    if isinstance(analysis, list):                     # runs saved before verdicts existed
        analysis = {"verdict": None, "findings": analysis}
    # The PDF has the package's name, so it is easy to tell apart on an iPad or in Mail.
    pdf_path = os.path.join(folder, name + ".pdf")
    build_pdf(pdf_path, st, res, run_entry, starred, trade_images, chart_images, settings_list,
              analysis, samples, name)

    # 5. Zip the folder so it is one file to send.
    # The zip is built next to the folder first (so it cannot end up inside
    # itself), then moved INTO the folder: everything for one package in one place.
    built = shutil.make_archive(folder, "zip", strat_dir, name)
    zip_path = os.path.join(folder, name + ".zip")
    shutil.move(built, zip_path)
    last_package = {"zip": zip_path, "pdf": pdf_path}
    # Remember it, so History can list it under its run.
    index = read_json(PACKAGE_INDEX, [])
    index.append({"strategy": st["key"], "run": run_id(run_entry) if run_entry else None, "name": name,
                  "zip": os.path.relpath(zip_path, PACKAGES_DIR), "pdf": os.path.relpath(pdf_path, PACKAGES_DIR),
                  "made": datetime.now().strftime("%Y-%m-%d %H:%M")})
    write_json(PACKAGE_INDEX, index)
    size_mb = os.path.getsize(zip_path) / 1_000_000
    note = f" Only the first {MAX_PACKAGE_STARS} starred trades fit in one package." if len(stars) > MAX_PACKAGE_STARS else ""
    where = f"mentor-packages/{st['folder']}/{name}/{name}.zip"
    return {"message": f"Package ready: {where} ({size_mb:.1f} MB).{note}",
            "name": name, "where": where, "sizeMb": round(size_mb, 1)}


def act_sample_trades(body):
    """The sample trades the next package will include, so the page can
    draw their charts. With "run" given, from that past run."""
    st, run_dir, _ = run_context(body)
    return {"samples": sample_trades(st, results(st, run_dir))}


def act_run_results(body):
    """A past run's results and saved analysis, so the page can draw that
    run's charts for its package."""
    st, run_dir, entry = run_context(body)
    analysis = entry.get("analysis")
    if isinstance(analysis, list):
        analysis = {"verdict": None, "findings": analysis}
    return {"results": results(st, run_dir), "analysis": analysis}


def act_open_package(body):
    """Shows a package's zip in Finder, or opens its PDF. With "zip" given
    (a package listed in History) it opens that one, otherwise the newest."""
    which = body.get("which")
    if which not in ("zip", "pdf"):
        raise ValueError("Unknown button.")
    if body.get("zip"):
        # Only packages the dashboard made (listed in packages.json) can be opened.
        pkg = next((p for p in read_json(PACKAGE_INDEX, []) if p["zip"] == body["zip"]), None)
        if pkg is None:
            raise ValueError("That package is not on this Mac anymore.")
        path = os.path.join(PACKAGES_DIR, pkg[which])
    elif last_package:
        path = last_package[which]
    else:
        raise ValueError("Make a package first.")
    if not os.path.exists(path):
        raise ValueError("That package is not on this Mac anymore.")
    run(["open", "-R", path] if which == "zip" else ["open", path])
    return {"message": "Opened."}


# ==================== Mentor reports ====================
#
# Every report folder in mentor-packages/ that has a PDF, newest first, with
# a one-line headline from dashboard/reports.json (folder name -> headline).
# Covers results that are not dashboard runs (sizing, pauses, ladder,
# breakdowns), so everything tested can be found in one place.

REPORTS_FILE = os.path.join(DASH_DIR, "reports.json")


def list_reports():
    """[{group, folder, date, title, headline, pdf}] newest first."""
    notes = read_json(REPORTS_FILE, {})
    out = []
    if not os.path.isdir(PACKAGES_DIR):
        return out
    for group in sorted(os.listdir(PACKAGES_DIR)):
        gdir = os.path.join(PACKAGES_DIR, group)
        if not os.path.isdir(gdir):
            continue
        for folder in os.listdir(gdir):
            fdir = os.path.join(gdir, folder)
            if not os.path.isdir(fdir):
                continue
            pdfs = sorted(f for f in os.listdir(fdir) if f.lower().endswith(".pdf"))
            if not pdfs:
                continue
            # Prefer the PDF named like the folder (the main report).
            pdf = folder + ".pdf" if folder + ".pdf" in pdfs else pdfs[0]
            m = re.match(r"(\d{4}-\d{2}-\d{2})\s+(.*)", folder)
            out.append({"group": group, "folder": folder, "date": m.group(1) if m else "",
                        "title": m.group(2) if m else folder, "headline": notes.get(folder, ""),
                        "pdf": group + "/" + folder + "/" + pdf})
    out.sort(key=lambda r: (r["date"], r["folder"]), reverse=True)
    return out


def act_reports(body):
    """The Reports tab list."""
    return {"reports": list_reports()}


def act_open_report(body):
    """Opens one report's PDF. Only PDFs in the list can be opened."""
    want = str(body.get("pdf", ""))
    if want not in {r["pdf"] for r in list_reports()}:
        raise ValueError("That report is not on this Mac anymore.")
    run(["open", os.path.join(PACKAGES_DIR, want)])
    return {"message": "Opened."}


# ==================== Button actions ====================

def read_pins(st):
    """This strategy's pinned settings (only ones that still exist), in pin order."""
    names = {s["name"] for s in read_settings(st)}
    saved = read_json(PINS_FILE, {}).get(st["key"])
    return [n for n in (saved if saved is not None else DEFAULT_PINS.get(st["key"], [])) if n in names]


def act_save_pins(body):
    """Saves the pinned settings for the strategy on screen (the star buttons)."""
    st = get_strategy(body)
    pins = body.get("pins")
    names = {s["name"] for s in read_settings(st)}
    if not isinstance(pins, list) or any(p not in names for p in pins):
        raise ValueError("Unknown setting in the pinned list.")
    data = read_json(PINS_FILE, {})
    data[st["key"]] = list(dict.fromkeys(pins))          # keep order, no duplicates
    write_json(PINS_FILE, data)
    return {"message": "Key settings updated."}


def act_load(body):
    """Everything the page shows for one strategy, in one go."""
    st = get_strategy(body)
    res = results(st)
    return {"strategy": st["key"],
            "strategies": [{"key": k, "name": strategy_name(k), "detail": v["detail"], "folder": v["folder"]}
                           for k, v in STRATEGIES.items()],
            "results": res, "analysis": current_analysis(st, res), "history": history(st), "git": git_info(),
            "settings": read_settings(st), "variations": variations_info(st), "pins": read_pins(st),
            "checks": last_checks()}


def act_star(body):
    """Stars or un-stars a trade for mentor review, with an optional note."""
    key = str(body.get("key", ""))
    if not re.fullmatch(r"[A-Z]{1,6} \d{4}-\d{2}-\d{2} \d{2}:\d{2}", key):
        raise ValueError("Unknown trade.")
    st = get_strategy(body)
    stars = read_json(st["stars"], {})
    if body.get("star"):
        stars[key] = {"note": str(body.get("note", ""))[:500]}
    else:
        stars.pop(key, None)
    write_json(st["stars"], stars)
    return {"message": "Saved."}


def act_export_review(body):
    """Writes the starred trades to the strategy's mentor review file
    (docs/mentor-review.md or docs/mentor-review-ema.md), a checklist
    to go through on TradingView with the mentor."""
    st = get_strategy(body)
    stars = read_json(st["stars"], {})
    rows = [t for t in results(st)["trades"] if t["key"] in stars]
    if not rows:
        raise ValueError("Star some trades first (click the star in the Trades tab).")
    lines = [
        f"# Mentor review - starred trades ({st['name']})",
        "",
        f"_Made by the Zaya dashboard on {datetime.now().strftime('%Y-%m-%d')}_",
        "",
        f"For each trade: open the {st['minutes']}-minute chart on TradingView at that time and ask,",
        "would you have taken this setup?" + (" Was the zone and break of structure right?" if st["key"] == "sd"
                                               else " Was the 9 EMA cross real, and was the swing stop sensible?"),
        "",
        "| Done | Symbol | Side | Entry (CT) | Entry | Stop | Exit | R | Note |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for t in rows:
        lines.append(f"| [ ] | {t['symbol']} | {t['side']} | {t['entry']} | {t['entryPrice']:.2f} | "
                     f"{t['stopPrice']:.2f} | {t['exitPrice']:.2f} | {t['r']:+.2f} | "
                     f"{t['note'].replace('|', '/')} |")
    with open(st["review"], "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return {"message": f"Wrote {len(rows)} trade(s) to docs/{os.path.basename(st['review'])}."}


def act_trade_chart(body):
    """One trade plus every candle of its day (market hours), for the
    candle chart pop-up. The EMA strategy also gets its EMA and VWAP lines.
    With "run" given, the trade comes from that past run."""
    st, run_dir, _ = run_context(body)
    key = str(body.get("key", ""))
    if not re.fullmatch(r"[A-Z]{1,6} \d{4}-\d{2}-\d{2} \d{2}:\d{2}", key):
        raise ValueError("Unknown trade.")
    trade = next((t for t in results(st, run_dir)["trades"] if t["key"] == key), None)
    if trade is None:
        raise ValueError("That trade is not in these results.")
    symbol = DATA_SYMBOL.get(trade["symbol"], trade["symbol"])
    date = trade["entry"][:10]
    # Candle size: the strategy's own, unless no saved file covers this day. 1-minute
    # data starts in 2021, so 2016-2020 trades use that day's 5-minute candles instead.
    minutes = st["minutes"]
    if not candle_file(symbol, minutes, date) and candle_file(symbol, 5, date):
        minutes = 5
    if st["key"] == "ema":
        table = load_ema_candles(symbol, st, minutes, date)
    else:
        table = load_candles(symbol, minutes, date)
    trade = dict(trade, barMinutes=minutes)    # the chart says how long each bar is
    day = table[table["day"] == date]
    candles = [[ts.strftime("%H:%M"), float(o), float(h), float(lo), float(c)]
               for ts, o, h, lo, c in zip(day["timestamp"], day["open"], day["high"], day["low"], day["close"])]
    lines = {}
    if st["key"] == "ema":
        # One value per candle for each line drawn over the candles.
        for col in ("ema_fast", "ema_mid", "ema_slow", "vwap"):
            lines[col] = [None if pd.isna(v) else round(float(v), 2) for v in day[col]]
    return {"trade": trade, "candles": candles, "lines": lines}


def act_save_settings(body):
    """Saves the edited settings, then copies them into the active variation."""
    no_changes_while_running()
    st = get_strategy(body)
    out = save_settings(body.get("changes"), st)
    name = sync_active_variation(st)
    out["message"] += f" Also saved to the variation \"{name}\"."
    return out


def check_window(body):
    """Reads and checks the test dates from the page. Returns
    {"start": "YYYY-MM-DD" or "", "end": ...}; empty = no limit."""
    out = {}
    for key in ("start", "end"):
        v = str(body.get(key) or "").strip()
        if v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            raise ValueError("Dates must look like 2023-01-31.")
        out[key] = v
    if out["start"] and out["end"] and out["start"] > out["end"]:
        raise ValueError("The start date is after the end date.")
    return out


def next_day(day):
    """'2024-12-31' -> '2025-01-01'."""
    return (datetime.strptime(day, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")


def check_split(body, window):
    """Reads the pick-then-check split date ("" = off). The pick period is
    the test start up to and including this date; the check period is the
    day after it up to the test end. It must fall inside the test dates."""
    v = str(body.get("split") or "").strip()
    if not v:
        return ""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        raise ValueError("The pick-then-check date must look like 2024-12-31.")
    if (window["start"] and v < window["start"]) or (window["end"] and v >= window["end"]):
        raise ValueError("The pick-then-check date must be inside the test dates, so both periods have trades.")
    return v


def split_stats(trades, split):
    """Pick and check period numbers for one run. Trades always close the
    same day, so splitting one run's trades by date gives exactly what two
    separate runs would. "Held up" = made money in both periods."""
    days = trades["entry_time"].dt.strftime("%Y-%m-%d") if not trades.empty else pd.Series([], dtype=str)
    out = {}
    for name, part in (("pick", trades[days <= split]), ("check", trades[days > split])):
        loss = -part.loc[part["profit"] < 0, "profit"].sum()
        win = part.loc[part["profit"] > 0, "profit"].sum()
        out[name] = {"trades": int(len(part)), "net": round(float(part["profit"].sum()), 2),
                     "pf": round(float(win / loss), 2) if loss > 0 else None}
    out["heldUp"] = out["pick"]["net"] > 0 and out["check"]["net"] > 0
    return out


def window_env(window):
    """The environment values test_window.py reads."""
    return {"ZAYA_TEST_START": window["start"], "ZAYA_TEST_END": window["end"]}


def act_run_backtest(body):
    """Runs the strategy's backtest script in the background, only taking
    trades between the picked dates, then logs it to the run history."""
    st = get_strategy(body)
    note = str(body.get("note", "")).strip()[:300]
    window = check_window(body)
    return start_job("Backtest (" + st["name"] + ")",
                     [("Running " + st["script"], [sys.executable, st["script"]], BACKTEST_DIR,
                       {"env": window_env(window)})],
                     after=lambda: add_history(note, st, window), stoppable=True)


CHECKS_FILE = os.path.join(RESULTS_DIR, "checks-last.json")   # written by backtest/checks.py


def last_checks():
    """The last automatic checks result, or None if they never ran."""
    try:
        with open(CHECKS_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


DATA_DIR = os.path.join(BACKTEST_DIR, "data")
_data_health_cache = {}      # file path -> (modified time, result), so big files are read once

# Days the market closed early: one list, kept in backtest/market_days.py
# (the backtests skip those days and drop their after-hours candles).
def early_closes():
    """The early-close days listed in backtest/market_days.py."""
    if BACKTEST_DIR not in sys.path:
        sys.path.insert(0, BACKTEST_DIR)
    import market_days
    return market_days.EARLY_CLOSES


def data_file_health(path, minutes):
    """Trading days in one saved candle file and the days with fewer
    regular-hours candles than normal (half days, outages, missing data)."""
    mtime = os.path.getmtime(path)
    hit = _data_health_cache.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    t = pd.read_csv(path, usecols=["timestamp"])
    ts = pd.to_datetime(t["timestamp"], utc=True, format="ISO8601").dt.tz_convert("America/Chicago")
    mins = ts.dt.hour * 60 + ts.dt.minute                       # (strftime is 30x slower on big files)
    ts = ts[(mins >= 8 * 60 + 30) & (mins < 15 * 60)]           # regular hours, like the backtests
    per_day = ts.dt.normalize().value_counts().sort_index()
    per_day.index = per_day.index.strftime("%Y-%m-%d")
    normal = 390 // minutes                                      # 78 five-minute candles in a full day
    # Short days, not counting early-close days (those are reported on their own).
    closes = early_closes()
    short = [d for d, n in per_day.items() if n < normal * 0.9 and d not in closes]
    early = [d for d in per_day.index if d in closes]
    out = {"days": int(len(per_day)), "first": per_day.index[0] if len(per_day) else "",
           "last": per_day.index[-1] if len(per_day) else "", "short": short, "earlyClose": early}
    _data_health_cache[path] = (mtime, out)
    return out


def data_health():
    """For each symbol and candle size, the newest saved data file: its last
    trading day, how many days it has, and the short days in it."""
    newest = {}
    if os.path.isdir(DATA_DIR):
        for name in os.listdir(DATA_DIR):
            m = re.fullmatch(r"([A-Z]+)_(\d+)min_(\d{4}-\d{2}-\d{2})_to_(\d{4}-\d{2}-\d{2})\.csv", name)
            if m:
                key = (m.group(1), int(m.group(2)))
                if key not in newest or m.group(4) > newest[key][1]:
                    newest[key] = (name, m.group(4))
    out = []
    for (sym, minutes), (name, _end) in sorted(newest.items()):
        try:
            h = data_file_health(os.path.join(DATA_DIR, name), minutes)
        except (OSError, ValueError, KeyError) as e:
            out.append({"symbol": sym, "minutes": minutes, "error": str(e)})
            continue
        out.append(dict(h, symbol=sym, minutes=minutes))
    return out


def act_data_health(body):
    """The data health line for the Run dialogs."""
    return {"data": data_health()}


def act_run_checks(body):
    """Runs backtest/checks.py in the background: re-runs backtests whose
    answers we already know and looks for extra trade files. It does not
    change any settings and never downloads data."""
    return start_job("Automatic checks", [("Running checks.py", [sys.executable, "checks.py"], BACKTEST_DIR)], stoppable=True)


BATCH_MAX = 8      # most runs in one batch


def act_all_variations(body):
    """Every strategy's variations with their groups, for the Run several box."""
    out = []
    for k in STRATEGIES:
        info = variations_info(get_strategy({"strategy": k}))
        out.append({"key": k, "name": strategy_name(k), "active": info["active"], "variations": info["names"],
                    "groups": info["groups"], "groupOrder": info["groupOrder"], "archived": info["archived"],
                    "groupTests": info["groupTests"]})
    return {"strategies": out}


def act_run_batch(body):
    """Runs several variations (from one or more strategies) one after
    another on the SAME test dates, logs each to History, and keeps a
    checklist the page shows so you can confirm every run worked.
    Each strategy's active variation is put back at the end."""
    picks = body.get("runs")
    if not isinstance(picks, list) or not 1 <= len(picks) <= BATCH_MAX:
        raise ValueError(f"Pick 1 to {BATCH_MAX} variations to run.")
    window = check_window(body)
    split = check_split(body, window)
    batch_name = str(body.get("note", "")).strip()[:120]

    # Check every pick, and that each strategy's settings file matches its
    # active variation (so switching back at the end loses nothing).
    original, runs = {}, []
    for p in picks:
        st = get_strategy({"strategy": p.get("strategy")})
        data = read_variations(st)
        if p.get("variation") not in data["list"]:
            raise ValueError(f"{st['name']} has no variation called \"{p.get('variation')}\".")
        if st["key"] not in original:
            if variation_differences(st, data):
                raise ValueError(f"{st['name']}: the settings file has changes that are not saved to the variation "
                                 f"\"{data['active']}\". Open its Settings tab and press Save settings first.")
            original[st["key"]] = data["active"]
        runs.append({"strategy": st["key"], "strategyName": st["name"], "variation": p["variation"],
                     "status": "waiting", "window": window_label({"window": window})})

    steps = []
    for i, p in enumerate(picks):
        st = get_strategy({"strategy": p["strategy"]})
        note = (batch_name + " - " if batch_name else "") + p["variation"]

        def before(i=i, st=st, p=p):
            runs[i]["status"] = "running"
            runs[i]["startedAt"] = time.time()        # for the time estimate on the page
            apply_variation(st, p["variation"])

        def after(i=i, st=st, note=note):
            entry = add_history(note, st, window)
            # Confirm from the saved trades: how many, first and last trade, all inside the dates.
            trades = load_trades(st, os.path.join(ARCHIVE_DIR, st["key"], entry["id"]))
            days = trades["entry_time"].dt.strftime("%Y-%m-%d") if not trades.empty else pd.Series([], dtype=str)
            inside = all((not window["start"] or d >= window["start"]) and (not window["end"] or d <= window["end"])
                         for d in days)
            runs[i].update(status="done", id=entry["id"], trades=int(len(trades)),
                           seconds=round(time.time() - runs[i]["startedAt"], 1),
                           first=days.min() if len(days) else "", last=days.max() if len(days) else "",
                           insideWindow=inside, net=round(float(trades["profit"].sum()), 2) if len(trades) else 0.0)
            if split:
                runs[i]["split"] = split_stats(trades, split)

        def failed(i=i):
            runs[i]["status"] = "failed"

        def stopped(i=i):
            runs[i]["status"] = "stopped"

        steps.append((f"{i + 1}/{len(picks)}: {st['name']} - {p['variation']}",
                      [sys.executable, st["script"]], BACKTEST_DIR,
                      {"env": window_env(window), "before": before, "after": after, "failed": failed,
                       "stopped": stopped}))

    def put_back():
        """Puts each strategy's original active variation back."""
        for key, name in original.items():
            apply_variation(get_strategy({"strategy": key}), name)

    return start_job(f"Batch run ({len(picks)} runs)", steps, keep_going=True, cleanup=put_back, stoppable=True,
                     info={"runs": runs, "window": window_label({"window": window}),
                           "split": ({"date": split, "pick": window_label({"window": {"start": window["start"], "end": split}}),
                                      "check": window_label({"window": {"start": next_day(split), "end": window["end"]}})}
                                     if split else None)})


def act_stop_job(body):
    """Stops the running backtest, batch or checks: ends the program that
    is running now and skips the rest. Runs that already finished stay in
    History, and a batch still puts your active variations back."""
    with job_lock:
        if not job or job["status"] != "running":
            raise ValueError("Nothing is running.")
        if not job.get("stoppable"):
            raise ValueError("This one can't be stopped safely. Wait for it to finish.")
        job["stopRequested"] = True
        proc = job_proc
    if proc and proc.poll() is None:
        proc.terminate()
    return {"message": "Stopping..."}


def act_job_status(body):
    """The current or last background job, for the progress box."""
    return {"job": job}


def act_git_save(body):
    """Saves every change to git with your message and description.
    Only pushes to GitHub if 'push' is true (a ticked box you confirmed)."""
    message = str(body.get("message", "")).strip()
    description = str(body.get("description", "")).strip()
    if not message:
        raise ValueError("Write a short message first.")
    if len(message) > 100:
        raise ValueError("Keep the short message under 100 characters.")
    branch = git_info()["branch"]
    args = ["git", "commit", "-m", message] + (["-m", description] if description else [])
    steps = [("Adding changes", ["git", "add", "-A"], PROJECT_DIR),
             ("Saving (commit)", args, PROJECT_DIR)]
    if body.get("push"):
        steps.append((f"Pushing to GitHub ({branch})", ["git", "push", "origin", branch], PROJECT_DIR))
    return start_job("Save to GitHub", steps)


def act_open_settings(body):
    """Opens the strategy's settings file in VS Code for edits the form cannot do."""
    st = get_strategy(body)
    run(["open", "-a", "Visual Studio Code", st["settings"]])
    return {"message": f"Opened {os.path.basename(st['settings'])} in VS Code. Click Refresh after saving."}


def act_quit(body):
    """Stops the server."""
    threading.Timer(0.3, lambda: os._exit(0)).start()
    return {"message": "Dashboard stopped. Open Zaya from Spotlight to start it again."}


ACTIONS = {
    "load": act_load,
    "star": act_star,
    "exportReview": act_export_review,
    "tradeChart": act_trade_chart,
    "saveSettings": act_save_settings,
    "runBacktest": act_run_backtest,
    "jobStatus": act_job_status,
    "gitSave": act_git_save,
    "openSettings": act_open_settings,
    "makePackage": act_make_package,
    "sampleTrades": act_sample_trades,
    "runResults": act_run_results,
    "deleteRun": act_delete_run,
    "chooseVariation": act_choose_variation,
    "saveVariationAs": act_save_variation_as,
    "deleteVariation": act_delete_variation,
    "renameVariation": act_rename_variation,
    "moveVariation": act_move_variation,
    "renameGroup": act_rename_group,
    "archiveVariation": act_archive_variation,
    "createGroup": act_create_group,
    "deleteGroup": act_delete_group,
    "variationStats": act_variation_stats,
    "savePins": act_save_pins,
    "renameStrategy": act_rename_strategy,
    "allVariations": act_all_variations,
    "runBatch": act_run_batch,
    "runChecks": act_run_checks,
    "stopJob": act_stop_job,
    "dataHealth": act_data_health,
    "compareList": act_compare_list,
    "compare": act_compare,
    "compareTrades": act_compare_trades,
    "makeComparePackage": act_make_compare_package,
    "openPackage": act_open_package,
    "reports": act_reports,
    "openReport": act_open_report,
    "quit": act_quit,
}


# ==================== Web server ====================

class Handler(BaseHTTPRequestHandler):
    """Answers the page and its button calls."""

    def send(self, code, kind, body):
        """Sends a reply. body can be text or bytes."""
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def host_ok(self):
        """Only answer requests addressed to this Mac's own address. Blocks
        a trick where another website pretends to be 127.0.0.1."""
        return self.headers.get("Host", "") in (f"{HOST}:{PORT}", f"localhost:{PORT}")

    def do_GET(self):
        if not self.host_ok():
            return self.send(403, "text/plain", "Not allowed")
        path = self.path.split("?")[0]
        # The page itself (holds no secrets; the code is in the address bar).
        if path == "/":
            with open(os.path.join(DASH_DIR, "index.html"), "rb") as f:
                return self.send(200, "text/html; charset=utf-8", f.read())
        # The saved copy of the chart tool.
        if path == "/chart.umd.js":
            with open(os.path.join(DASH_DIR, "vendor", "chart.umd.js"), "rb") as f:
                return self.send(200, "text/javascript; charset=utf-8", f.read())
        self.send(404, "text/plain", "Not found")

    def do_POST(self):
        global last_used
        if not self.host_ok():
            return self.send(403, "text/plain", "Not allowed")
        m = re.fullmatch(r"/api/([a-zA-Z]+)", self.path)
        if not m or m.group(1) not in ACTIONS:
            return self.send(404, "text/plain", "Not found")
        if self.headers.get("X-Token") != TOKEN:
            return self.send(403, "application/json",
                             json.dumps({"error": "Old or missing code. Open Zaya from Spotlight again."}))
        last_used = time.time()
        try:
            size = int(self.headers.get("Content-Length") or 0)
            # Normal button presses are small. Only the packages carry big chart images.
            if size > (PACKAGE_BODY_LIMIT if m.group(1) in ("makePackage", "makeComparePackage") else 100000):
                raise ValueError("Too much data.")
            body = json.loads(self.rfile.read(size) or b"{}")
            result = ACTIONS[m.group(1)](body)
            self.send(200, "application/json", json.dumps(result))
        except Exception as e:  # any problem goes back to the page as a red message
            self.send(400, "application/json", json.dumps({"error": str(e)}))

    def log_message(self, *args):
        """Keep the log quiet (no line for every click)."""
        pass


def open_browser(token):
    """Opens the dashboard in the default browser."""
    webbrowser.open(f"http://{HOST}:{PORT}/?t={token}")


def idle_watch():
    """Stops the server after IDLE_MINUTES with no button presses."""
    while True:
        time.sleep(60)
        if time.time() - last_used > IDLE_MINUTES * 60:
            os._exit(0)


def main():
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError:
        # Already running: open it again with the running server's code.
        print("ALREADY RUNNING", flush=True)
        try:
            with open(TOKEN_FILE, encoding="utf-8") as f:
                open_browser(f.read().strip())
        except OSError:
            pass
        return
    # Save the code so a second start can reopen this one. Only you can read it.
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(TOKEN)
    os.chmod(TOKEN_FILE, 0o600)
    print(f"READY http://{HOST}:{PORT}", flush=True)
    threading.Thread(target=idle_watch, daemon=True).start()
    if "--no-open" not in sys.argv:
        open_browser(TOKEN)
    server.serve_forever()


if __name__ == "__main__":
    main()
