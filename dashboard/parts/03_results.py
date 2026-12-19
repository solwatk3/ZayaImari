# Part 3 of the dashboard server: Results (from the trade CSV files).
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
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


