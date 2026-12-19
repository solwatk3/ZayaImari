# Part 7 of the dashboard server: Run history (overfitting guard).
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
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
                or (st["key"] == "ema" and f.startswith("ema_skipped_") and f.endswith(".json")) \
                or (st["key"] == "nia" and f.startswith("nia_skipped_") and f.endswith(".csv")):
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
                         and os.path.exists(os.path.join(PACKAGES_DIR, p["pdf"]))]   # found by its PDF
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


