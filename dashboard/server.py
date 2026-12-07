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
import json
import os
import re
import secrets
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
REVIEW_FILE = os.path.join(PROJECT_DIR, "docs", "mentor-review.md")

# Apps opened from Spotlight get a bare PATH, so add Homebrew's folders
# (git lives there).
ENV = dict(os.environ)
ENV["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
ENV["PYTHONUNBUFFERED"] = "1"    # backtest output shows up line by line

# Settings that only allow certain words, shown as drop-downs on the page.
CHOICES = {
    "ENTRY_TYPE": ["zone_edge", "conservative"],
    "DATA_FEED": ["sip", "iex"],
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

def load_trades():
    """Reads every backtest/results/trades_<SYMBOL>.csv into one table.
    Returns an empty table if there are no results yet."""
    tables = []
    if os.path.isdir(RESULTS_DIR):
        for name in sorted(os.listdir(RESULTS_DIR)):
            if name.startswith("trades_") and name.endswith(".csv"):
                try:
                    t = pd.read_csv(os.path.join(RESULTS_DIR, name))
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


def starting_capital():
    """Reads STARTING_CAPITAL from settings.py (100000 if not found)."""
    for s in read_settings():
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
    return {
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


def results():
    """Everything the Results and Trades tabs need."""
    trades = load_trades()
    if trades.empty:
        return {"symbols": {}, "trades": [], "byHour": {}, "lastRun": None}

    start = starting_capital()
    symbols = {sym: summarize(t.reset_index(drop=True), start)
               for sym, t in trades.groupby("symbol", sort=True)}

    # Wins and losses by the hour the trade started (helps with "first hour only?").
    # Every hour of the trading window is listed, even ones with no trades.
    sets = {s["name"]: s["value"] for s in read_settings()}
    first_hour = int(str(sets.get("TRADE_WINDOW_START", "08:30"))[:2])
    last_hour = int(str(sets.get("TRADE_WINDOW_END", "11:30"))[:2])
    hours = set(range(first_hour, last_hour + 1)) | set(trades["entry_time"].dt.hour)
    by_hour = {}
    for hour in sorted(hours):
        t = trades[trades["entry_time"].dt.hour == hour]
        label = f"{(hour - 1) % 12 + 1} {'AM' if hour < 12 else 'PM'}"   # 13 -> "1 PM"
        by_hour[label] = {"won": int((t["profit"] > 0).sum()),
                          "lost": int((t["profit"] < 0).sum()),
                          "trades": int(len(t))}

    stars = read_json(STARS_FILE, {})
    rows = []
    for r in trades.itertuples(index=False):
        key = trade_key(r.symbol, r.entry_time)
        rows.append({
            "key": key,
            "symbol": r.symbol,
            "side": r.side,
            "entry": r.entry_time.strftime("%Y-%m-%d %H:%M"),
            "exit": r.exit_time.strftime("%H:%M"),
            "shares": int(r.shares),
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
        })

    # When the results were last written (newest CSV file).
    newest = max(os.path.getmtime(os.path.join(RESULTS_DIR, n))
                 for n in os.listdir(RESULTS_DIR) if n.endswith(".csv"))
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


# ==================== Price candles (for the trade chart) ====================

DATA_DIR = os.path.join(BACKTEST_DIR, "data")
candle_cache = {}    # symbol -> (file name, table), so only the first chart is slow


def load_candles(symbol):
    """Reads the newest saved 5-minute candle file for a symbol (the one
    data_loader.py downloaded), in Central Time. Kept in memory after."""
    files = sorted(f for f in os.listdir(DATA_DIR)
                   if f.startswith(symbol + "_5min_") and f.endswith(".csv")) if os.path.isdir(DATA_DIR) else []
    if not files:
        raise ValueError(f"No saved price data for {symbol}. Run the backtest first.")
    newest = files[-1]   # names end in the last date, so the last one is newest
    if symbol not in candle_cache or candle_cache[symbol][0] != newest:
        t = pd.read_csv(os.path.join(DATA_DIR, newest))
        t["timestamp"] = pd.to_datetime(t["timestamp"], utc=True).dt.tz_convert("America/Chicago")
        t["day"] = t["timestamp"].dt.strftime("%Y-%m-%d")   # worked out once, for fast lookups
        candle_cache[symbol] = (newest, t)
    return candle_cache[symbol][1]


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


def read_settings():
    """Reads settings.py into a list of settings, each with its section,
    plain-English help (the comment lines above it), value and type."""
    with open(SETTINGS_FILE, encoding="utf-8") as f:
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


def save_settings(changes):
    """Changes only the value part of each edited line in settings.py.
    Comments, spacing and every other line stay exactly as they were."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("Nothing to save.")
    current = {s["name"]: s["value"] for s in read_settings()}
    new_text = {}
    for name, value in changes.items():
        if name not in current:
            raise ValueError(f"Unknown setting: {name}")
        new_text[name] = to_python(name, value, current[name])

    with open(SETTINGS_FILE, encoding="utf-8") as f:
        lines = f.read().split("\n")
    for i, line in enumerate(lines):
        m = ASSIGN_RE.match(line)
        if m and m.group(1) in new_text:
            value_text, _ = split_value(m.group(2))
            # Keep "NAME = " and everything after the value (spacing and any
            # note) exactly as written. Only the value itself is swapped.
            rest = m.group(2)[len(value_text):]
            lines[i] = line[: m.start(2)] + new_text[m.group(1)] + rest
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return {"message": f"Saved {len(new_text)} setting(s) to settings.py. Run the backtest to see the effect."}


def settings_snapshot():
    """Every setting's current value, for the run history."""
    return {s["name"]: s["value"] for s in read_settings()}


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


def add_history(note):
    """Logs a finished run: when, why, the settings used, what changed
    since the last run, and the headline numbers."""
    runs = read_history()
    snap = settings_snapshot()
    prev = runs[-1]["settings"] if runs else {}
    changed = {k: [prev.get(k), v] for k, v in snap.items() if prev and prev.get(k) != v}
    r = results()
    entry = {
        "when": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "note": note,
        "first": not runs,          # nothing to compare the first run to
        "changed": changed,
        "results": {sym: {k: s[k] for k in ("trades", "winRate", "avgR", "profitFactor", "returnPct", "drawdown")}
                    for sym, s in r["symbols"].items()},
        "settings": snap,
    }
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def history():
    """Past runs (newest first) plus how many happened in the last 7 days."""
    runs = read_history()
    week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M")
    recent = [r for r in runs if r["when"] >= week_ago]
    # Runs where at least one setting changed = tweaks.
    tweaks = [r for r in recent if r.get("changed")]
    return {"runs": list(reversed(runs)), "runsThisWeek": len(recent),
            "tweaksThisWeek": len(tweaks), "warnAt": TWEAK_WARNING_RUNS}


# ==================== Background jobs ====================

def start_job(title, steps, after=None):
    """Runs a list of steps one after another in the background.
    steps: list of (label, [program, args...], folder).
    after: a function to call if every step worked."""
    global job
    with job_lock:
        if job and job["status"] == "running":
            raise ValueError("Something is already running. Wait for it to finish.")
        job = {"title": title, "status": "running", "log": "", "started": time.time()}

    def worker():
        global job
        try:
            for label, args, cwd in steps:
                job["log"] += f"--- {label} ---\n"
                p = subprocess.Popen(args, cwd=cwd, env=ENV, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True)
                for line in p.stdout:
                    job["log"] += line
                if p.wait() != 0:
                    job["log"] += f"\nStopped: '{label}' did not finish.\n"
                    job["status"] = "failed"
                    return
            if after:
                after()
            job["status"] = "done"
        except Exception as e:  # show any surprise on the page instead of crashing
            job["log"] += f"\nError: {e}\n"
            job["status"] = "failed"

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


# ==================== Button actions ====================

def act_load(body):
    """Everything the page shows, in one go."""
    return {"results": results(), "history": history(), "git": git_info(),
            "settings": read_settings()}


def act_star(body):
    """Stars or un-stars a trade for mentor review, with an optional note."""
    key = str(body.get("key", ""))
    if not re.fullmatch(r"[A-Z]{1,6} \d{4}-\d{2}-\d{2} \d{2}:\d{2}", key):
        raise ValueError("Unknown trade.")
    stars = read_json(STARS_FILE, {})
    if body.get("star"):
        stars[key] = {"note": str(body.get("note", ""))[:500]}
    else:
        stars.pop(key, None)
    write_json(STARS_FILE, stars)
    return {"message": "Saved."}


def act_export_review(body):
    """Writes the starred trades to docs/mentor-review.md, a checklist
    to go through on TradingView with the mentor."""
    stars = read_json(STARS_FILE, {})
    rows = [t for t in results()["trades"] if t["key"] in stars]
    if not rows:
        raise ValueError("Star some trades first (click the star in the Trades tab).")
    lines = [
        "# Mentor review - starred trades",
        "",
        f"_Made by the Zaya dashboard on {datetime.now().strftime('%Y-%m-%d')}_",
        "",
        "For each trade: open the 5-minute chart on TradingView at that time and ask,",
        "would you have taken this setup? Was the zone and break of structure right?",
        "",
        "| Done | Symbol | Side | Entry (CT) | Entry | Stop | Exit | R | Note |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for t in rows:
        lines.append(f"| [ ] | {t['symbol']} | {t['side']} | {t['entry']} | {t['entryPrice']:.2f} | "
                     f"{t['stopPrice']:.2f} | {t['exitPrice']:.2f} | {t['r']:+.2f} | "
                     f"{t['note'].replace('|', '/')} |")
    with open(REVIEW_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return {"message": f"Wrote {len(rows)} trade(s) to docs/mentor-review.md."}


def act_trade_chart(body):
    """One trade plus every 5-minute candle of its day (market hours),
    for the candle chart pop-up."""
    key = str(body.get("key", ""))
    if not re.fullmatch(r"[A-Z]{1,6} \d{4}-\d{2}-\d{2} \d{2}:\d{2}", key):
        raise ValueError("Unknown trade.")
    trade = next((t for t in results()["trades"] if t["key"] == key), None)
    if trade is None:
        raise ValueError("That trade is not in the latest results.")
    table = load_candles(trade["symbol"])
    day = table[table["day"] == trade["entry"][:10]]
    clock = day["timestamp"].dt.strftime("%H:%M")
    day = day[(clock >= "08:30") & (clock < "15:00")]   # regular market hours
    candles = [[ts.strftime("%H:%M"), float(o), float(h), float(lo), float(c)]
               for ts, o, h, lo, c in zip(day["timestamp"], day["open"], day["high"], day["low"], day["close"])]
    return {"trade": trade, "candles": candles}


def act_save_settings(body):
    return save_settings(body.get("changes"))


def act_run_backtest(body):
    """Runs backtest.py in the background, then logs it to the run history."""
    note = str(body.get("note", "")).strip()[:300]
    return start_job("Backtest",
                     [("Running backtest.py", [sys.executable, "backtest.py"], BACKTEST_DIR)],
                     after=lambda: add_history(note))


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
    """Opens settings.py in VS Code for edits the form cannot do."""
    run(["open", "-a", "Visual Studio Code", SETTINGS_FILE])
    return {"message": "Opened settings.py in VS Code. Click Refresh after saving."}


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
            if size > 100000:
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
