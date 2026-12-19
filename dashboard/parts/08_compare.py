# Part 8 of the dashboard server: Compare runs.
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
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


