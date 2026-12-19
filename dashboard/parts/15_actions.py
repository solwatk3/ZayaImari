# Part 15 of the dashboard server: Button actions.
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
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
    elif st["key"] == "nia":
        # Nia trades are MNQ-sized too: use the same MNQ candles (and EMA lines) as EMA Cross.
        table = load_ema_candles(symbol, get_strategy({"strategy": "ema"}), minutes, date)
    else:
        table = load_candles(symbol, minutes, date)
    trade = dict(trade, barMinutes=minutes)    # the chart says how long each bar is
    day = table[table["day"] == date]
    candles = [[ts.strftime("%H:%M"), float(o), float(h), float(lo), float(c)]
               for ts, o, h, lo, c in zip(day["timestamp"], day["open"], day["high"], day["low"], day["close"])]
    lines = {}
    if st["key"] in ("ema", "nia"):
        # One value per candle for each line drawn over the candles.
        # Nia shows only the 50 EMA (its slope filter uses it).
        for col in (("ema_fast", "ema_mid", "ema_slow", "vwap") if st["key"] == "ema" else ("ema_slow",)):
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


